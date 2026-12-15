"""Build the standalone, file-compatible reader from reviewed external inputs."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import stat
import tempfile
import zipfile

from . import package
from .package import require, write
from .project import project
from .validate import SCHEMAS, _json, validate, disclosure_review_required


ROOT = Path(__file__).resolve().parents[1]
# Only local source components can define executable resources and page policy.
WEB = {
    "explore.html": ("layout.html",),
    "explore.css": ("base.css", "media.css"),
    "explore.js": ("bootstrap.js", "reader.js"),
}
DOCUMENT_HEAD = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self' file:; style-src 'self' file:; img-src 'self' file: data:; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'">
<title>Explore evidence</title><link rel="icon" href="data:,"><link rel="stylesheet" href="explore.css">
<script defer src="reader-index.js"></script><script defer src="explore.js"></script></head>
"""
MEMBERS = {"downloads/" + s + ".csv" for s in SCHEMAS} | {
    "downloads/evidence-contract.json", "downloads/rebuild-contract.json"}
VOCABULARY = {"descriptor", "specimen", "test_name", "result_type", "observed_unit", "category", "encoding"}
SECTIONS = {"find", "sources", "resources", "checks", "review", "tests", "time", "links",
            "studies", "help", "reference", "downloads"}
DEFAULT_HELP = {
    "manual": (
        "Search by exact field, source or descriptor. Use only clinical terms.\n\n"
        "Check the population, scope and release decision beside each count. "
        "Do not add people across tests, years or sources. A blank is unavailable.\n\n"
        "Reference units do not confirm stored units. A parsed result does not "
        "establish a usable clinical measurement. No study join is authorised.\n\n"
        "Use Evidence to see the file and row key. Keep all downloads and notes local."),
    "onboarding": (
        "Open Sources and choose a source. What does one record represent?\n\n"
        "Open All fields and choose an exact field. Distinguish records from people.\n\n"
        "Look for exclusions, missing results, timing and unit caveats. Use Checks "
        "to distinguish withheld evidence from a released zero.\n\n"
        "Note the file, row key and version. Seek independent review before analysis.")
}


def _local(path):
    path = Path(path)
    require(not path.anchor.startswith(("\\\\", "//")), "Use a local path")
    for item in (path, *path.parents):
        if item.is_symlink():
            raise ValueError("Linked paths are not supported")
        if item.exists():
            attrs = getattr(item.lstat(), "st_file_attributes", 0)
            require(not (attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT), "Reparse points are not supported")
    return path


def _text(value, *, paragraphs=False):
    require(isinstance(value, str) and value.strip() and len(value) <= (60000 if paragraphs else 1000)
            and not re.search(r"[\x00-\x09\x0b-\x1f<>]|\b(?:javascript|file|https?|data):|^\s*[=+@]",
                              value, flags=re.I)
            and (paragraphs or "\n" not in value), "Expected plain local text")
    return value


def _record(obj, required, optional=()):
    require(isinstance(obj, dict) and set(required) <= obj.keys() <= set(required) | set(optional),
            "Unexpected or missing configuration keys")


def _list(items):
    require(isinstance(items, list), "Expected an array")
    return items


def _strings(items):
    return [_text(v) for v in _list(items)]


def _read_inputs(archive, expected, config, stage):
    # No extractall, HTML templates, scripts or executable wrappers from the ZIP.
    package.verify_zip(archive, expected)
    with zipfile.ZipFile(archive) as z:
        names = set(z.namelist())
        require(MEMBERS <= names and "public-manifest.json" in names
                and "downloads/measurement-bands.csv" not in names, "Incomplete or incompatible archive")
        original = z.read("public-manifest.json")
        manifest = _json(original.decode("utf-8-sig"))
        require(manifest["run_id"] == config["run_id"] and manifest["build_id"] == config["build_id"],
                "Input identity mismatch")
        outcomes = manifest["outcomes"]
        _record(outcomes, {"collection", "interpretation", "website"}, {"packaging"})
        require(set(outcomes.values()) <= {"complete", "partial", "failed", "unavailable", "see_final_report"},
                "Invalid release outcomes")
        files = {f["path"]: f for f in manifest["files"]}
        require(len(files) == len(manifest["files"]) and files.keys() == names - {"public-manifest.json"},
                "Manifest file list mismatch")
        write(stage / "public-manifest.json", original)
        for name in sorted(MEMBERS):
            member = z.read(name)
            item = files[name]
            require(len(member) == item["bytes"] and sha256(member).hexdigest() == item["sha256"],
                    "Input member digest mismatch")
            write(stage / name, member)
    require(package.digest(archive) == expected, "Input changed during verification")
    _record(config["vocabulary"], VOCABULARY)
    vocabulary = {k: set(_strings(v)) for k, v in config["vocabulary"].items()}
    tables = validate(stage, vocabulary=vocabulary)
    _record(tables["rebuild-contract"], {
        "version", "run_id", "build_id", "collection", "threshold", "numeric_people",
        "historical_operations", "additional_checks", "source_key", "field_key",
        "product_key", "inventory"}, {"counts", "scope", "interpretation", "abstain", "review"})
    return tables


def _editorial(tables, config):
    """Check all display names, links and references against the approved return."""
    sources = {r["source_name"] for r in tables["source-evidence"]}
    fields = {(r["source_name"], r["column_name"]) for r in tables["field-evidence"]}
    pairs = {r["pair"] for r in tables["relationship-coverage"]}
    descriptors = {r["descriptor"] for r in tables["aggregate-products"] if r["group_value"] == "availability"}
    ids = {r["id"] for r in tables["collection-outcomes"]}
    labs, vital = ({r["table_name"] for r in tables["measurement-operations"] if r["dimension"] == dim}
                   for dim in ("laboratory", "vital"))
    require(len(vital) <= 1 and not labs & vital, "Unsupported measurement source classification")
    guides = _list(config.get("guides", []))
    studies = set()
    for guide in guides:
        _record(guide, {"key", "title", "question", "steps"})
        key = _text(guide["key"])
        require(re.fullmatch(r"[a-z0-9-]+", key) and key not in studies, "Invalid study identity")
        studies.add(key)
        _text(guide["title"])
        _text(guide["question"])
        require(_list(guide["steps"]), "Study must have a step")
        for step in guide["steps"]:
            _record(step, {"heading", "body", "links", "citations"})
            _text(step["heading"])
            _text(step["body"], paragraphs=True)
            _strings(step["citations"])
            for link in _list(step["links"]):
                _text(link["label"])
                require((link.keys() == {"label", "pair"} and link["pair"] in pairs)
                        or (link.keys() == {"label", "descriptor"} and link["descriptor"] in descriptors)
                        or (link.keys() == {"label", "source"} and link["source"] in sources)
                        or (link.keys() == {"label", "source", "field"}
                            and (link["source"], link["field"]) in fields), "Unbound study link")

    defaults = dict(home="explore.html", dictionary="", labels={}, aliases={}, sourceNotes={},
                    laboratories=sorted(labs), vitalSource=next(iter(vital), ""), timeExamples=[],
                    keyCases=[], featured=[])
    _record(config["profile"], {"title", "release", "revision", "threshold"}, defaults)
    profile = {**defaults, **config["profile"]}
    for key in ("title", "release", "revision"):
        _text(profile[key])
    require(type(profile["threshold"]) is int and 0 < profile["threshold"] < 2**53, "Invalid review threshold")
    require(profile["home"] in {"explore.html", *("explore.html#" + x for x in SECTIONS)}
            and profile["dictionary"] == "", "Standalone links must stay inside the reader")
    require(sorted(_strings(profile["laboratories"])) == sorted(labs)
            and profile["vitalSource"] == defaults["vitalSource"], "Incorrect measurement source map")
    require(set(_strings(profile["timeExamples"])) <= sources, "Unbound date example")
    for item in _list(profile["keyCases"]):
        label, src = _strings(item)
        require(src in sources, "Unbound check example")
    for key in ("labels", "aliases", "sourceNotes"):
        labels = profile[key]
        _record(labels, set(), sources if key == "sourceNotes" else descriptors)
        for value in labels.values():
            _text(value)
    for entry in _list(profile["featured"]):
        label, route, args = _list(entry)
        _text(label)
        require(isinstance(args, dict) and (
            (route in SECTIONS and not args)
            or (route in {"source", "time", "checks"} and args.keys() == {"source"} and args["source"] in sources)
            or (route == "field" and args.keys() == {"source", "field"} and (args["source"], args["field"]) in fields)
            or (route == "test" and args.keys() == {"code"} and args["code"] in descriptors)
            or (route == "check" and args.keys() == {"id"} and args["id"] in ids)
            or (route == "links" and args.keys() == {"pair"} and args["pair"] in pairs)
            or (route == "studies" and args.keys() == {"study"} and args["study"] in studies)
        ), "Unbound featured route")

    synonyms = {}
    for entry in _list(config.get("synonyms", [])):
        _record(entry, {"source", "field", "terms"})
        key = (entry["source"], entry["field"])
        require(key in fields and key not in synonyms, "Unknown or duplicate synonym target")
        synonyms[key] = _strings(entry["terms"])
    help_text = config.get("help", DEFAULT_HELP)
    _record(help_text, DEFAULT_HELP)
    for text in help_text.values():
        _text(text, paragraphs=True)
    return profile, guides, help_text, synonyms


def build(archive, settings, output, *, input_sha256, config_sha256, review_only=False):
    """Validate two external pins, build in isolation and promote to a fresh directory."""
    archive, settings, output = map(_local, (archive, settings, output))
    require(output.parent.is_dir() and not output.exists(), "Use a new directory under an existing local folder")
    require(archive.is_file() and settings.is_file() and settings.stat().st_size <= 2**20, "Invalid input files")
    raw = settings.read_bytes()
    require(sha256(raw).hexdigest() == config_sha256, "Input differs from approved configuration")
    config = _json(raw.decode("utf-8-sig"))
    _record(config, {"version", "run_id", "build_id", "profile", "vocabulary"}, {"guides", "synonyms", "help"})
    require(type(config["version"]) is int and config["version"] == 1, "Unsupported config version")
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".reader-") as work:
        source, site = Path(work) / "screened", Path(work) / "site"
        tables = _read_inputs(archive, input_sha256, config, source)
        held = disclosure_review_required(tables)
        require(not held or review_only is True, "Disclosure review required before release")
        require(type(review_only) is bool, "Invalid review mode")
        profile, guides, help_text, synonyms = _editorial(tables, config)
        for name in sorted(MEMBERS):
            write(site / name, (source / name).read_bytes())
        component_hashes = {}
        for name, parts in WEB.items():
            chunks = []
            for part in parts:
                raw = (ROOT / "web" / part).read_bytes()
                component_hashes["web/" + part] = sha256(raw).hexdigest()
                chunks.append(raw)
            asset = b"".join(chunks)
            if name == "explore.html":
                notice = (b'<aside role="note">Private review only. Disclosure review pending. '
                          b'Do not distribute or use for clinical decisions.</aside>') if review_only else b""
                asset = DOCUMENT_HEAD.encode("utf-8") + b"<body>" + notice + asset + b"</body></html>\n"
            write(site / name, asset)
        for name, value in help_text.items():
            write(site / (name + ".txt"), value + "\n")
        sizes, _, _ = project(tables, site, profile, guides, help_text, synonyms)
        index = json.loads((site / "reader-index.js").read_text(
            encoding="utf-8").removeprefix("window.evidenceIndex=").removesuffix(";\n"))
        # File-mode search loads the source and job lists, field terms and test indexes.
        opening = sum((site / name).stat().st_size for name in (*WEB, "reader-index.js"))
        opening += sum(sizes[key] for key in ("source-list", "job-list", *index["fields"], *index["tests"]))
        require(opening <= 524288, "Opening byte budget exceeded")
        code = {name: package.digest(ROOT / "screened" / name)
                for name in ("build.py", "validate.py", "package.py", "project.py", "contract.py", "__init__.py")}
        code.update(component_hashes)
        pin = package.seal(site, dict(schema_version=1, revision=profile["revision"], run_id=config["run_id"],
                           review_only=review_only, disclosure_hold=held,
                           build_id=config["build_id"], source_sha256=code, opening_bytes=opening,
                           input_sha256=input_sha256, profile_sha256=config_sha256,
                           original_manifest_sha256=package.digest(source / "public-manifest.json")))
        package.verify_tree(site, pin=pin)
        require(not output.exists() and not output.is_symlink(), "Destination changed during build")
        site.rename(output)
        return pin


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Approved screened ZIP")
    parser.add_argument("settings", type=Path, help="Approved external JSON configuration")
    parser.add_argument("output", type=Path, help="New local directory")
    parser.add_argument("--input-sha256", required=True, help="Approved input ZIP digest")
    parser.add_argument("--config-sha256", required=True, help="Approved configuration digest")
    args = parser.parse_args()
    try:
        pin = build(**vars(args))
    except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile, RecursionError, RuntimeError):
        parser.exit(1, "Build rejected. Check pins, identities, file contracts, profile and destination.\n")
    print("Verified offline reader. Open explore.html in the new directory.")
    print("Reader manifest SHA-256", pin)


if __name__ == "__main__":
    main()
