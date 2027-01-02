"""Materialize one audited fictional I25 archive for offline inspection only."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import stat
import tempfile
import zipfile

if not __debug__:
    raise RuntimeError("Run with assertions enabled")
args = argparse.ArgumentParser()
args.add_argument("sources", choices=["6", "73"])
args.add_argument("--scope", default="final")
a = args.parse_args()
assert a.scope.isascii() and a.scope.replace("-", "").isalnum()
runner = Path(__file__).resolve().parents[1]
case = runner / ".artifact-temp" / (a.scope + ("-f" if a.sources == "73" else "-s"))
destination = runner.parent / ("atlas-" + a.sources)
assert not destination.exists() and not destination.is_symlink()
archive, = (case / "runs").glob("*/site.zip")
receipt = json.loads((case / "verified/audit.json").read_text(encoding="utf-8"))["rebuilt"]
digest = lambda data: hashlib.sha256(data).hexdigest()
assert digest(archive.read_bytes()) == receipt["archive_sha256"]
with zipfile.ZipFile(archive) as z:
    names = z.namelist()
    assert len(names) == len(set(n.casefold() for n in names))
    assert all(not n.startswith("/") and not any(c in n for c in (":","\\",".."))
               and str(PurePosixPath(n)) == n and not stat.S_ISLNK(z.getinfo(n).external_attr >> 16)
               and not any(p.rstrip(" .") != p for p in n.split("/")) for n in names)
    assert sum(i.file_size for i in z.infolist()) < 128 * 1024**2
    m = json.loads(z.read("public-manifest.json"))
    c = json.loads(z.read("metadata/catalog.json"))
    assert c["runner_release"] == "I25" and c["synthetic_validation"] is True
    assert receipt["build"] == m["build_id"] == c["build_id"]
    assert c["run_id"] == m["run_id"] and len(c["dictionary"]["sources"]) == int(a.sources)
    approved = {f["path"]: f["sha256"] for f in m["files"]}
    approved["public-manifest.json"] = digest(z.read("public-manifest.json"))
    assert set(approved) == set(names) and "DALYCARE_atlas.html" in names
    for name in names:
        assert not any(word in name.casefold() for word in
                       ("answer-key","reviewer/","pending.csv","decisions.csv","review-items.csv","frozen-batch"))
        assert digest(z.read(name)) == approved[name]
    with tempfile.TemporaryDirectory(prefix=".example-",dir=runner.parent) as tmp:
        stage = Path(tmp) / "site"
        stage.mkdir()
        for name in names:
            out = stage / name
            assert out.resolve().is_relative_to(stage.resolve())
            out.parent.mkdir(parents=True,exist_ok=True)
            out.write_bytes(z.read(name))
            assert digest(out.read_bytes()) == approved[name]
        assert not destination.exists()
        stage.rename(destination)
print("Verified",len(approved),"files in the offline",a.sources,"source example")
