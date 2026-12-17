"""Verify an explicitly pinned input and write a reproducible offline release."""
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import stat
import zipfile


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    value = sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False,
                      separators=(",", ":")).replace("<", "\\u003c").replace(
        "\u2028", "\\u2028").replace("\u2029", "\\u2029")


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as file:
        file.write(data.encode("utf-8") if isinstance(data, str) else data)


def safe_name(name):
    parts = name.split("/")
    return (re.fullmatch(r"[a-zA-Z0-9_./-]+", name) and all(
        p not in {"", ".", ".."} and not p.endswith(".") and
        not re.fullmatch(r"(?i)(con|aux|nul|prn|com[0-9]|lpt[0-9])(\..*)?", p)
        for p in parts) and PurePosixPath(name).as_posix() == name)


def verify_zip(path, expected):
    require(digest(path) == expected, "Input differs from approved ZIP")
    with zipfile.ZipFile(path) as archive:
        members = archive.infolist()
        require(len(members) <= 50000 and sum(m.file_size for m in members) < 2**31,
                "Archive limits exceeded")
        seen = set()
        for f in members:
            require(f.orig_filename == f.filename and safe_name(f.filename) and f.filename.casefold() not in seen and
                    0 < f.file_size <= 2**26 and not f.flag_bits & 1 and
                    not stat.S_ISLNK(f.external_attr >> 16), "Unsafe archive member")
            seen.add(f.filename.casefold())


def inventory(root, omit=()):
    rows = []
    for path in sorted(root.rglob("*")):
        require(not path.is_symlink() and not getattr(path, "is_junction", lambda: False)(),
                "Linked path is not a release asset")
        name = path.relative_to(root).as_posix()
        if path.is_file() and name not in omit:
            require(safe_name(name), "Unsafe asset name")
            rows.append(dict(path=name, bytes=path.stat().st_size, sha256=digest(path)))
    return sorted(rows, key=lambda row: row["path"])


def verify_tree(site, name="reader-manifest.json", pin=None):
    if pin:
        require(digest(site/name) == pin, "Wrong manifest digest")
    manifest = json.loads((site/name).read_bytes())
    files = sorted(manifest["files"], key=lambda row: row["path"])
    require(len({x["path"].casefold() for x in files}) == len(files), "Duplicate paths")
    require(files == inventory(site, (name,)), "Site inventory or digest mismatch")
    if name == "reader-manifest.json" and (
            set(manifest) & {"decision", "release_state", "disclosure_hold", "review_only", "schema_version",
                             "reader_revision"} or (site/"explore.html").is_file()):
        decision = manifest.get("decision")
        require(type(decision) is dict and "decision_sha256" in decision, "Missing reader decision")
        core = {k:v for k,v in decision.items() if k != "decision_sha256"}
        require(sha256(encode(core).encode()).hexdigest() == decision["decision_sha256"]
                and manifest.get("revision", manifest.get("reader_revision")) == decision.get("revision")
                and all(manifest.get(k) and manifest[k] == decision.get(col)
                        for k,col in (("run_id","run"), ("build_id","build"), ("input_sha256","input_sha256"),
                                      ("profile_sha256","profile_sha256"))), "Unbound reader decision")
        catalog = json.loads((site/"catalogue.json").read_bytes())
        raw = (site/"reader-index.js").read_text(encoding="utf-8")
        index = json.loads(raw.removeprefix("window.evidenceIndex=").removesuffix(";\n"))
        require(encode(catalog.get("decision")) == encode(index.get("decision")) == encode(decision)
                and isinstance(decision, dict) and decision.get("state") in
                ("approved", "unresolved", "review_only", "held"), "Conflicting package decision")
        state = decision["state"]
        require(catalog.get("use", {}).get("default_retrieval") ==
                ("metadata" if state == "approved" else "abstain"), "Inconsistent lookup decision")
        if state != "approved" and "schema_version" in manifest:
            instructions = site/"OPERATING.txt"
            require(instructions.is_file() and instructions.read_text(encoding="utf-8").splitlines() ==
                    ["Private review only. Do not copy, print, host or distribute.",
                     "The original files stay under separate review. Check reader-manifest.json before use.",
                     "Decision " + state + "  " + decision["decision_sha256"]],
                    "Inconsistent instructions and decision")
        for item in (manifest, catalog, decision):
            require(item.get("review_only") is (state != "approved") and
                    item.get("disclosure_hold") is (state == "held") and
                    (item is decision or item.get("release_state") == state), "Inconsistent release decision")
    return manifest


def seal(site, metadata):
    rows = inventory(site)
    write(site/"reader-manifest.json", encode(dict(metadata, files=rows)) + "\n")
    return digest(site/"reader-manifest.json")


def compare(before, after):
    """Report changed asset identities, never difference aggregate values."""
    first, last = (verify_tree(Path(d)) for d in (before, after))
    a, b = [{r["path"]: r["sha256"] for r in m["files"]} for m in (first, last)]
    return dict(removed=sorted(a.keys() - b.keys()), added=sorted(b.keys() - a.keys()),
                changed=sorted(k for k in a.keys() & b.keys() if a[k] != b[k]),
                same_input=first["input_sha256"] == last["input_sha256"])


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("--against", type=Path)
    parser.add_argument("--pin")
    args = parser.parse_args()
    verified = verify_tree(args.site, pin=args.pin)
    print("Verified", len(verified["files"]), "assets")
    if args.against:
        print(encode(compare(args.against, args.site)))
