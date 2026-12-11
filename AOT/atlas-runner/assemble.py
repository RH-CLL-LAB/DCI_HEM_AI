"""Restore a configured build from the reusable implementation and its private profile.

The profile is trusted local deployment material. Assembly writes files only.
Use the restored project's entry point for collection or an offline rebuild.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tempfile


def member(root, name):
    parts = PurePosixPath(name)
    if not name or parts.is_absolute() or any(p in {"", ".", ".."} for p in name.split("/")) or ":" in name or "\\" in name:
        raise ValueError("Invalid relative member path")
    candidate = (root / parts).resolve()
    if not candidate.is_relative_to(root) or candidate == root:
        raise ValueError("Member outside build root")
    return candidate


def restore(engine, profile, destination):
    engine, profile, destination = (Path(p).resolve() for p in (engine, profile, destination))
    if destination.exists():
        raise ValueError("Select a new output directory")
    if not (profile / "layout.json").is_file():
        raise ValueError("Missing local configuration: provide a deployment profile with layout.json")
    layout = json.loads((profile / "layout.json").read_text(encoding="utf-8"))
    if layout["version"] != 1 or not layout["files"]:
        raise ValueError("Unsupported or empty deployment profile")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        stage = Path(tmp).resolve() / "project"
        stage.mkdir()
        for item in layout["files"]:
            output = member(stage, item["path"])
            output.parent.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256()
            with output.open("xb") as writer:
                for part in item["parts"]:
                    base = {"engine": engine, "profile": profile}[part["root"]]
                    source = member(base, part["file"])
                    start, length = part["offset"], part["length"]
                    if min(start, length) < 0 or start + length > source.stat().st_size:
                        raise ValueError("Incomplete source component")
                    with source.open("rb") as reader:
                        reader.seek(start)
                        block = reader.read(length)
                    if part.get("newlines") == "crlf":
                        block = block.replace(b"\n", b"\r\n")
                    writer.write(block)
                    digest.update(block)
            if digest.hexdigest() != item["sha256"]:
                raise ValueError("Source revisions disagree; restore the matching engine and profile")
        os.rename(stage, destination)
    return destination


def rebuild(engine, profile, destination, run, rscript):
    """Run the restored project's offline publisher on a local retained run."""
    project = restore(engine, profile, destination)
    layout = json.loads((profile / "layout.json").read_text(encoding="utf-8"))
    script = member(project, layout["offline_entry"])
    if script.suffix.lower() != ".r" or not script.is_file():
        raise ValueError("Offline R entry is missing from this profile")
    subprocess.run([rscript, str(script), str(run.resolve()), str(project)], cwd=project, check=True)
    return project


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("profile", type=Path)
    cli.add_argument("destination", type=Path)
    cli.add_argument("--rebuild", type=Path, help="optionally regenerate a website in a retained local run")
    cli.add_argument("--rscript", default=os.environ.get("RSCRIPT") or shutil.which("Rscript") or "Rscript")
    args = cli.parse_args()
    if args.rebuild is None:
        print(restore(Path(__file__).parent, args.profile, args.destination))
    else:
        print(rebuild(Path(__file__).parent, args.profile, args.destination, args.rebuild, args.rscript))
