"""Create the air-gap source ZIP. Run on a development workstation only."""
from hashlib import sha256
from pathlib import Path, PurePosixPath
import json
import sys
import zipfile

from assemble_collection import field_collection

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent.parent
ROOT = PROJECT if (PROJECT / "R/loader.R").is_file() else PROJECT / "ngc-atlas-runner"
OVERLAY = HERE.parent / "runner-r1"
ENTRY = "RUN_DALYCARE_ATLAS_73_SOURCE.R"
EXTRA = ("I25_evidence.html", "i25-evidence.js", "i25-evidence.css")


def read(folder, rel):
    path = folder / rel
    if not path.resolve().is_relative_to(folder.resolve()) or path.is_symlink():
        raise ValueError("Unexpected input path")
    return path.read_bytes()


def pinned(folder, rel, pin):
    raw = read(folder, rel)
    lf = raw.replace(b"\r\n", b"\n")
    for candidate in (raw, lf, lf.replace(b"\n", b"\r\n")):
        if sha256(candidate).hexdigest() == pin:
            return candidate
    raise ValueError("Unexpected baseline revision for " + rel)


def replace(data, before, after):
    if data.count(before) != 1:
        raise ValueError("Template hook changed")
    return data.replace(before, after)


def field(rel):
    data = read(HERE, rel).replace(b"\r\n", b"\n")
    data.decode("utf-8")
    if not data or b"\0" in data:
        raise ValueError("Expected text input")
    return data


def assemble():
    # Static manifest only. No walk of the checkout, outputs or local settings.
    inventory = json.loads(field("inputs.json"))
    sources = {"base": ROOT, "r1": OVERLAY}
    files = {path: pinned(sources[where], path, pin)
             for path, (where, pin) in inventory.items()}
    files["R/run_atlas.R"] = field_collection(files["R/run_atlas.R"])
    for f in ("engine.R", "feedback.R", "origin.R"):
        files["i25/field/" + f] = field(f)
    rebuild = "scripts/rebuild_atlas_from_outputs.R"
    text = files[rebuild].replace(b"\r\n", b"\n")
    begin = text.index(b"parent_build_id <- tryCatch({")
    end = text.index(b"paths <- write_static_atlas", begin)
    files[rebuild] = (text[:begin] +
        b'source(file.path(project_root,"i25/field/origin.R"),encoding="UTF-8")\n'
        b'parent_build_id <- i25_rebuild_origin(run_dir,project_root,rebuilt$payload$run_id)\n'
        + text[end:])
    for f in (ENTRY, "RUN_I25_PREFLIGHT.R", "START-HERE.txt"):
        files[f] = field(f)
    for suffix in ("css", "js"):
        files["inst/templates/atlas-workspace." + suffix] += b"\n" + field("reader/field." + suffix)
    for f in EXTRA:
        files["inst/templates/" + f] = field("evidence/" + f)
    hook = b"  resources<-c(resources,setNames(lazy_resources,lazy_resources))"
    files["R/site_bundle.R"] = replace(files["R/site_bundle.R"], hook,
        b"  lazy_resources<-c(lazy_resources,'I25_evidence.html','i25-evidence.js','i25-evidence.css')\n" + hook)
    hook = b"  descriptors<-list()"
    files["R/publication.R"] = replace(files["R/publication.R"], hook,
        b"  desk<-c('I25_evidence.html','i25-evidence.js','i25-evidence.css','atlas-reader.js','DALYCARE_entry.js','DALYCARE_directory.js')\n"
        b"  routes[[length(routes)+1L]]<-list(route='codes and distributions',bytes=size(desk))\n" + hook)
    # The source CLI is a loader for the rebuild script only. The new RStudio
    # entry is the sole supported way to start collection in this package.
    for name in files:
        p = PurePosixPath(name)
        if p.is_absolute() or ".." in p.parts or "\\" in name or ":" in name or not name.isascii():
            raise ValueError("Unsafe member path")
    files["I25-SHA256.txt"] = "".join(
        f"{sha256(files[k]).hexdigest()}  {k}\n" for k in sorted(files)
    ).encode("ascii")
    return files


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -B build.py NEW_OUTPUT_DIRECTORY")
    dest = Path(sys.argv[1]).absolute()
    files = assemble()
    dest.mkdir(parents=True, exist_ok=False)
    archive = dest / "DALY-CARE-I25-field-1.zip"
    with zipfile.ZipFile(archive, "x") as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, files[name], compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(archive) as z:
        if z.namelist() != sorted(files) or any(z.read(k) != v for k, v in files.items()):
            raise ValueError("Archive verification failed")
    digest = sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".sha256.txt").write_bytes(f"{digest}  {archive.name}\n".encode())
    print(len(files), "files verified", digest)


if __name__ == "__main__":
    main()
