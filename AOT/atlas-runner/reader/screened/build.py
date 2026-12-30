"""Build the standalone, file-compatible reader from reviewed external inputs."""
from __future__ import annotations

import argparse
import html
from hashlib import sha256
import json
from pathlib import Path
import re
import stat
import tempfile
import unicodedata
import zipfile

from . import package
from .package import require, write
from .project import KEYS, project
from .contract import release_decision
from .facts import resolve_fact, render_fact
from .validate import SCHEMAS, _json, _validate_stage, disclosure_review_required


ROOT = Path(__file__).resolve().parents[1]
# Only local source components can define executable resources and page policy.
WEB = {
    "explore.html": ("layout.html",),
    "explore.css": ("base.css", "media.css", "landscape.css"),
    "explore.js": ("routes.js", "bootstrap.js", "reader.js"),
}
DOCUMENT_HEAD = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="referrer" content="no-referrer"><meta name="viewport" content="width=device-width, initial-scale=1">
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


def _read_inputs(archive, expected, config, stage, *, profile_sha256=None, settings_bytes=None):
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
    options = {}
    if "registry_missing_policy" in config:
        require(isinstance(config["registry_missing_policy"],dict), "Invalid registry policy")
        options["registry_missing_policy"] = config["registry_missing_policy"]
    # The builder verified the original settings bytes. Standalone callers
    # with a parsed object can bind only known serializations of that object.
    if settings_bytes is not None:
        require(type(settings_bytes) is bytes and sha256(settings_bytes).hexdigest() == profile_sha256
                and package.encode(_json(settings_bytes.decode("utf-8-sig"))) == package.encode(config),
                "Mismatched settings proof")
    profiles = (profile_sha256,) if settings_bytes is not None else tuple(
        sha256(raw.encode()).hexdigest() for raw in
        (package.encode(config), package.encode(config)+"\n", json.dumps(config, indent=2, ensure_ascii=False)))
    require(profile_sha256 is None or profile_sha256 in profiles, "Unbound profile")
    tables = _validate_stage(stage, vocabulary=vocabulary, _archive=expected, _profiles=profiles, **options)
    _record(tables["rebuild-contract"], {
        "version", "run_id", "build_id", "collection", "threshold", "numeric_people",
        "historical_operations", "additional_checks", "source_key", "field_key",
        "product_key", "inventory"}, {"counts", "scope", "interpretation", "abstain", "review"})
    return tables


def _search_key(value):
    clean = unicodedata.normalize("NFD", _text(value).lower()).replace("ø", "o").replace("æ", "ae")
    clean = "".join(c for c in clean if not unicodedata.category(c).startswith("M"))
    return re.sub("[^a-z0-9]+", " ", clean).strip()


def _discovery(settings, studies, vital):
    """External search vocabulary only. Do not assign observation status."""
    _record(settings, {"version", "rules"}, {"negations", "qualifiers", "slashUnits"})
    version = settings["version"]
    require(type(version) is int and version in (1, 2), "Unsupported search policy")

    def labels(values, limit, *, tokens=False):
        items = _strings(values)
        keys = [_search_key(x) for x in items]
        require(len(items) <= limit and len(set(keys)) == len(keys) and
                all(x and (not tokens or " " not in x) for x in keys) and
                all(len(x) <= 160 for x in items), "Invalid or duplicate search term")
        return set(keys)

    blocked = set()
    if version == 2:
        _record(settings, {"version", "rules", "negations", "qualifiers"}, {"slashUnits"})
        units = _strings(settings.get("slashUnits", []))
        require(len(units) <= 32 and len({u.lower() for u in units}) == len(units) and
                all(re.fullmatch(r"[a-zA-Z0-9]{1,12}(?:/[a-zA-Z0-9.]{1,12}){1,2}", u) for u in units),
                "Invalid slash unit")
        blocked = labels(settings["negations"], 32, tokens=True)
        require(blocked, "Missing exclusion vocabulary")
        equivalents = _list(settings["qualifiers"])
        require(len(equivalents) <= 32, "Excessive search qualifiers")
        known = blocked.copy()
        for item in equivalents:
            keys = labels(item, 12, tokens=True)
            require(keys and not keys & known, "Conflicting qualifier")
            known |= keys
    else:
        _record(settings, {"version", "rules"})
    seen = {}
    rules = _list(settings["rules"])
    require(len(rules) <= 64, "Too many search hints")
    for rule in rules:
        required = {"queries", "terms", "title", "body", "links"}
        if version == 2:
            required |= {"intent", "references"}
        _record(rule, required, {"connectors"} if version == 2 else ())
        _text(rule["title"])
        _text(rule["body"])
        words = labels(rule["queries"], 30)
        require(words and not words.intersection(seen), "Ambiguous or missing search hint")
        for word in words:
            require(not blocked.intersection(word.split()), "Exclusion inside query alias")
            seen[word] = rule
        terms = labels(rule["terms"], 12)
        links = _list(rule["links"])
        require(len(links)<=6 and (links or terms), "Empty search hint")
        if version == 2:
            labels(rule["references"], 12)
            intent = rule["intent"]
            require(intent in ("guide", "term", "related", "explicit")
                    and (intent == "guide") == (not terms), "Invalid search intent")
            if "connectors" in rule:
                pairs = _list(rule["connectors"])
                require(intent == "term" and 0 < len(pairs) <= 32, "Invalid connector rule")
                used = set()
                for pair in pairs:
                    require(len(_list(pair)) == 2, "Invalid connector pair")
                    link, qualifier = _strings(pair)
                    require(link in {"in", "i"} and link not in known
                            and qualifier == _search_key(qualifier) and qualifier in known - blocked
                            and (link, qualifier) not in used, "Unreviewed connector or qualifier")
                    used.add((link, qualifier))
            if intent == "explicit":
                require(words == terms and not links, "Explicit search must preserve its identity")
        for link in links:
            require(len(_list(link))==3, "Malformed search link")
            label, route, target = link
            _text(label)
            if route == "vitals":
                require(vital and target == "", "Unbound inventory")
            elif route == "studies":
                require(_text(target) in studies, "Unbound study")
            else:
                require(route in {"tests","reference"} and _search_key(target) and len(target)<=160,
                        "Unsupported search destination")
    for rule in rules:
        for _, route, target in rule["links"]:
            if route in {"tests","reference"}:
                other = seen.get(_search_key(target))
                require(not other or (version == 2 and
                        (other["intent"] == "explicit" or
                         (other is rule and route == "reference" and
                          _search_key(target) in {_search_key(t) for t in rule["references"]}))),
                        "Recursive search link")
    return settings if version == 2 else rules


def _guide_record(tables, product, key):
    """Resolve one complete key, never a partial selector or a row position."""
    _record(key, KEYS[product].split())
    hits = [row for row in tables[product] if all(row[k] == _text(v) for k, v in key.items())]
    require(len(hits) == 1, "Missing or ambiguous study citation")
    return hits[0]


def _reference(product, key):
    return product + ".csv · " + " / ".join(key[k] for k in KEYS[product].split())


def _link_refs(tables, links):
    refs = []
    for link in links:
        if "descriptor" in link:
            matches = [r for r in tables["aggregate-products"]
                       if r["descriptor"] == link["descriptor"] and r["group_value"] == "availability"]
            require(matches, "Study descriptor without released evidence")
            refs.extend(_reference("aggregate-products", row) for row in matches)
            continue
        if "pair" in link:
            product, key = "relationship-coverage", {"pair": link["pair"]}
        elif "field" in link:
            product, key = "field-evidence", dict(source_name=link["source"], column_name=link["field"])
        else:
            product, key = "source-evidence", dict(source_name=link["source"])
        _guide_record(tables, product, key)
        refs.append(_reference(product, key))
    require(refs, "Study step without linked evidence")
    return refs


def compile_step(tables, draft, selectors):
    """Compile ordered observations separately from any proposed interpretation."""
    require(isinstance(draft, dict) and "template" not in draft, "Unsupported study templates")
    _record(draft, {"id", "tab", "heading", "kind", "slots", "links", "editorial"})
    require(re.fullmatch("[a-z0-9-]+", _text(draft["id"])) and
            draft["kind"] in ("evidence", "proposal"), "Invalid study navigation")
    for item in ("tab", "heading", "editorial"):
        prose = _text(draft[item], paragraphs=item == "editorial")
        require(not re.search(r"[{}%]|(?<!\w)\d", prose), "Unbound study quantity or placeholder")
    _link_refs(tables, _list(draft["links"]))
    slots = _strings(draft["slots"])
    require(isinstance(selectors, dict) and len(slots) == len(set(slots)) and set(slots) == selectors.keys()
            and all(re.fullmatch(r"[a-z][a-z0-9_]*", slot) for slot in slots)
            and bool(slots) == (draft["kind"] == "evidence"), "Invalid or missing study facts")
    claims, sentences, citations = [], [], []
    for slot in slots:
        fact = resolve_fact(tables, draft["links"], selectors[slot])
        sentence, citation = render_fact(fact)
        claims.append(dict(fact, slot=slot))
        sentences.append(_text(sentence))
        citations.append(_text(citation))
    return dict(draft, body="\n".join(sentences), claims=claims, citations=citations)


def _check_step(tables, step, typed):
    if typed:
        draft = {k: v for k, v in step.items() if k not in ("body", "claims", "citations")}
        selectors = {}
        for claim in _list(step["claims"]):
            _record(claim, {"slot", "product", "key", "column", "owner", "denominator", "direction", "release",
                            "grain", "population", "time_scope", "value", "eligible"}, {"category"})
            selectors[_text(claim["slot"])] = {k: claim[k] for k in ("product", "key", "column", "category")
                                                if k in claim}
        require(compile_step(tables, draft, selectors) == step, "Stale study claim or citation")
    else:
        # Older steps have no typed facts. Accept exact link references only.
        # Discard old prose footnotes and regenerate citations for those links.
        refs = _link_refs(tables, step["links"])
        old = {ref.replace(".csv · ", ".csv / ") for ref in refs}
        for ref in step["citations"]:
            if ".csv" in ref.casefold() or "/" in ref or "·" in ref:
                require(ref in refs or ref in old, "Unbound study citation")
        step["citations"] = list(dict.fromkeys(refs))


def _workspaces(items, guides, revision):
    by_key = {g["key"]: g for g in guides if g.get("schema")==2}
    editorial = {"purpose","evidenceNeeded","reviewerQuestion"}
    quantity = re.compile(r'[%‰]|\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|'
                          r'\w+teen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|'
                          r'million|percent|half|quarter)\b',re.I)
    seen = set()
    for w in _list(items):
        _record(w, {"key","revision","status","withdrawn","expiry","population","topics"})
        key = _text(w["key"])
        require(key in by_key and key not in seen and w["revision"]==revision
                and w["status"]=="private-review" and not w["expiry"] and w["withdrawn"] is False,
                "Invalid disease workspace")
        seen.add(key)
        steps = {s["id"] for s in by_key[key]["steps"]}
        require(len(steps)==len(by_key[key]["steps"]) and w["population"] in steps and _list(w["topics"]),
                "Missing population or ambiguous guide step")
        # Older reusable guides may omit the entire editorial group.
        extended = any(editorial.intersection(topic) for topic in w["topics"] if isinstance(topic,dict))
        structured = any(isinstance(t,dict) and "clinical" in t for t in w["topics"])
        ids = set()
        for topic in w["topics"]:
            fields = {"label","question","limit","reviewer"} | (editorial if extended else set())
            _record(topic, {"id","step","state","related"} | fields | ({"clinical"} if structured else set()))
            if structured:
                clinical = topic["clinical"]
                prose = ("population", "observation", "timing", "domain")
                _record(clinical, set(prose) | {"route","en","da"})
                require(clinical["route"] in ("screened","documents","future"), "Unknown evidence gap")
                values = [clinical[name] for name in prose]
                for lang in ("en","da"):
                    terms = _strings(clinical[lang])
                    require(0 < len(terms) <= 12 and len(set(t.casefold() for t in terms)) == len(terms),
                            "Missing or ambiguous topic terms")
                    values.extend(terms)
                for value in values:
                    require(_text(value) == value.strip() and value and value.isprintable()
                            and not any(c.isnumeric() for c in value) and not quantity.search(value),
                            "Unbound clinical quantity or empty text")
            for field in fields:
                text = _text(topic[field])
                if extended:
                    require(text.strip() and text.isprintable() and not any(c.isnumeric() for c in text)
                            and not quantity.search(text), "Unbound topic quantity or empty text")
            if extended:
                require(topic["reviewerQuestion"].endswith("?") and topic["reviewerQuestion"]!=topic["question"],
                        "Missing reviewer question")
            slug = _text(topic["id"])
            require(re.fullmatch("[a-z][a-z0-9-]*",slug) and slug not in ids, "Invalid topic")
            ids.add(slug)
            require((topic["state"]=="guide" and topic["step"] in steps) or
                    (topic["state"]=="unverified" and topic["step"]==""),
                    "Unverified evidence destination")
            _strings(topic["related"])
        require(w["topics"][0]["id"]=="overview" and
                all(set(t["related"]) <= ids-{t["id"]} for t in w["topics"]), "Unknown topic destination")
    return items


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
        _record(guide, {"key", "title", "question", "steps"}, {"answer", "decision", "disease", "schema"})
        typed = "schema" in guide
        require((type(guide.get("schema")) is int and guide["schema"] == 2) if typed else "disease" not in guide,
                "Unsupported or missing study schema")
        if "disease" in guide:
            _text(guide["disease"])
        steps = set()
        if {"answer","decision"} & guide.keys():
            require({"answer","decision"} <= guide.keys(), "Incomplete study decision")
            for item in ("answer","decision"):
                _text(guide[item])
        key = _text(guide["key"])
        require(re.fullmatch(r"[a-z0-9-]+", key) and key not in studies, "Invalid study identity")
        studies.add(key)
        _text(guide["title"])
        _text(guide["question"])
        require(_list(guide["steps"]), "Study must have a step")
        for step in guide["steps"]:
            keys = {"heading", "body", "links", "citations"}
            if typed:
                keys.update({"id", "tab", "kind", "slots", "editorial", "claims"})
            _record(step, keys)
            _text(step["heading"])
            if not typed:
                _text(step["body"], paragraphs=True)
            _strings(step["citations"])
            for link in _list(step["links"]):
                _text(link["label"])
                require((link.keys() == {"label", "pair"} and link["pair"] in pairs)
                        or (link.keys() == {"label", "descriptor"} and link["descriptor"] in descriptors)
                        or (link.keys() == {"label", "source"} and link["source"] in sources)
                        or (link.keys() == {"label", "source", "field"}
                            and (link["source"], link["field"]) in fields), "Unbound study link")
            _check_step(tables, step, typed)
            if typed:
                require(step["id"] not in steps, "Duplicate study step")
                steps.add(step["id"])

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

    profile["discovery"] = _discovery(config.get("discovery",{"version":1,"rules":[]}), studies, profile["vitalSource"])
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


def body_start(decision):
    state = decision["state"]
    encoded = html.escape(package.encode(decision), quote=True)
    marker = f'<body data-state="{state}" data-decision="{encoded}">'
    if state != "approved":
        reason = "Disclosure hold" if state == "held" else "Release unconfirmed"
        marker += ('<aside id="review-hold" role="note">Private review only · ' + reason +
                   ' · Do not distribute or use for clinical decisions.</aside>')
    return marker.encode("utf-8")


def build(archive, settings, output, *, input_sha256, config_sha256, review_only=False, approved_decision_sha256=None):
    """Validate two external pins, build in isolation and promote to a fresh directory."""
    archive, settings, output = map(_local, (archive, settings, output))
    require(output.parent.is_dir() and not output.exists(), "Use a new directory under an existing local folder")
    require(archive.is_file() and settings.is_file() and settings.stat().st_size <= 2**20, "Invalid input files")
    raw = settings.read_bytes()
    require(sha256(raw).hexdigest() == config_sha256, "Input differs from approved configuration")
    config = _json(raw.decode("utf-8-sig"))
    _record(config, {"version", "run_id", "build_id", "profile", "vocabulary"}, {"guides", "synonyms", "help", "discovery", "workspaces", "registry_missing_policy"})
    require(type(config["version"]) is int and config["version"] == 1, "Unsupported config version")
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".reader-") as work:
        source, site = Path(work) / "screened", Path(work) / "site"
        tables = _read_inputs(archive, input_sha256, config, source, profile_sha256=config_sha256, settings_bytes=raw)
        held = disclosure_review_required(tables, registry_review=tables.registry_review)
        require(not held or review_only is True, "Disclosure review required before release")
        require(type(review_only) is bool, "Invalid review mode")
        profile, guides, help_text, synonyms = _editorial(tables, config)
        decision = release_decision(tables, revision=profile["revision"], input_sha256=input_sha256,
                                    profile_sha256=config_sha256, review_only=review_only, registry_review=tables.registry_review,
                                    disclosure_hold=held, approved=approved_decision_sha256 is not None)
        if approved_decision_sha256 is not None:
            require(decision["state"] == "approved" and decision["decision_sha256"] == approved_decision_sha256,
                    "Unverified release decision")
        restricted = decision["state"] != "approved"
        if not restricted:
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
                asset = DOCUMENT_HEAD.encode("utf-8") + body_start(decision) + asset + b"</body></html>\n"
            write(site / name, asset)
        if not restricted:
            for name, value in help_text.items():
                write(site / (name + ".txt"), value + "\n")
        else:
            write(site / "OPERATING.txt", "Private review only. Do not copy, print, host or distribute.\n"
                  "The original files stay under separate review. Check reader-manifest.json before use.\n"
                  "Decision " + decision["state"] + "  " + decision["decision_sha256"] + "\n")
        sizes, _, _ = project(tables, site, profile, guides, help_text, synonyms, decision=decision,
                              workspaces=_workspaces(config.get("workspaces",[]),guides,profile["revision"]),
                              expected_decision_sha256=approved_decision_sha256)
        index = json.loads((site / "reader-index.js").read_text(
            encoding="utf-8").removeprefix("window.evidenceIndex=").removesuffix(";\n"))
        # File-mode search loads the source and job lists, field terms and test indexes.
        opening = sum((site / name).stat().st_size for name in (*WEB, "reader-index.js"))
        opening += sum(sizes[key] for key in ("source-list", "job-list", "owner-sets", *index["fields"], *index["tests"]))
        opening += sizes.get("topic-index",0)
        require(opening <= 524288, "Opening byte budget exceeded")
        code = {name: package.digest(ROOT / "screened" / name)
                for name in ("build.py", "facts.py", "validate.py", "registry_bounds.py", "joint.py", "package.py", "project.py",
                             "contract.py", "__init__.py")}
        code.update(component_hashes)
        pin = package.seal(site, dict(schema_version=1, revision=profile["revision"], run_id=config["run_id"],
                           review_only=restricted, disclosure_hold=held, release_state=decision["state"],
                           decision=decision,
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
    print("Verified local review reader. No release authority. Open explore.html in the new directory.")
    print("Reader manifest SHA-256", pin)


if __name__ == "__main__":
    main()
