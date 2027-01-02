"""Assemble the I25 source test runner using only named, pinned I24 dependencies."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import sys

BASE = Path(__file__).absolute().parent
OUT = BASE / ".local" / "runner-r1"


def require(condition, reason):
    if not condition:
        raise SystemExit(reason)


def get(root, rel, pin):
    path = PurePosixPath(rel)
    require(not path.is_absolute() and ".." not in path.parts and "\\" not in rel
            and ":" not in rel, "Unexpected inventory path")
    src = root.joinpath(*path.parts)
    require(src.is_file() and not src.is_symlink() and src.resolve().is_relative_to(root.resolve()),
            "Missing or redirected source file " + rel)
    content = src.read_bytes()
    # Git on Windows can check source out as CRLF. Use only a variant that
    # matches the independently recorded bytes. Never change arbitrary binary inputs.
    variants = [content]
    if b"\x00" not in content:
        lf = content.replace(b"\r\n", b"\n")
        variants += [lf, lf.replace(b"\n", b"\r\n")]
    for data in variants:
        if hashlib.sha256(data).hexdigest() == pin:
            return data
    raise SystemExit("Unexpected source revision " + rel)


def main():
    require(len(sys.argv) == 1, "This program takes no input paths.")
    require(sys.version_info >= (3, 10), "Use Python 3.10 or later.")
    manifest = json.loads((BASE / "source-files.json").read_bytes())
    # Either the main repository or its lab mirror. No recursive file search.
    roots = [r for r in (BASE.parent, BASE.parent / "ngc-atlas-runner")
             if (r / "R" / "loader.R").is_file()]
    require(len(roots) == 1, "Expected exactly one adjacent I24 runner.")
    require(set(manifest) == {"base", "revision"}, "Unknown source inventory")
    files = {}
    for kind, root in (("base", roots[0]), ("revision", BASE / "runner-r1")):
        for rel, pin in manifest[kind].items():
            require(rel not in files, "Duplicate file in inventory")
            files[rel] = get(root, rel, pin)
    require(not OUT.parent.is_symlink() and OUT.parent.resolve().parent == BASE.resolve(),
            "Use an ordinary local output directory.")
    require(not OUT.exists(), "Use a fresh checkout. The existing runner has been left intact.")
    OUT.mkdir(parents=True, exist_ok=False)
    for rel, data in files.items():
        dest = OUT / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as f:
            f.write(data)
    print("Verified and assembled", len(files), "files in .local/runner-r1.")
    print("Fictional testing only. Real collection and release remain disabled.")


if __name__ == "__main__":
    main()
