"""Use only ephemeral, fictional Git repositories. No network or user configuration."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit


class AuditTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.home = Path(scratch.name)
        self.repo = self.home / "sample"
        self.scope = "products/tools"
        self.code = self.repo / self.scope / "colour.py"
        self.code.parent.mkdir(parents=True)
        self.code.write_bytes(b"shade = 'green'\n")
        self.other = self.repo / "LICENSE"
        self.other.write_bytes(b"example\n")
        self.approved = self.home / "approvals.tsv"
        self.versions = self.home / "versions.tsv"
        self.commits = self.home / "commits.txt"

    def git(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="",
                   GIT_TERMINAL_PROMPT="0", GIT_AUTHOR_NAME="Fixture", GIT_COMMITTER_NAME="Fixture",
                   GIT_AUTHOR_EMAIL="unit@example.invalid", GIT_COMMITTER_EMAIL="unit@example.invalid")
        return subprocess.check_output(
            ["git", "-c", "core.autocrlf=false", "-c", "core.hooksPath=" + str(self.home / "empty"),
             *args], env=env, cwd=self.repo, stderr=subprocess.PIPE, text=True,
        ).strip()

    def row(self, mode="100644", path=None):
        src = path or self.code
        sha = hashlib.sha256(src.read_bytes()).hexdigest()
        return f"{sha}\t{mode}\t{src.relative_to(self.repo).as_posix()}\n"

    def init(self):
        self.git("init", "-q", "-b", "trunk")
        self.base = self.commit("First sample")

    def commit(self, title):
        self.git("add", "--", ".")
        self.git("commit", "-q", "-m", title)
        return self.git("rev-parse", "HEAD")

    def check(self, mode="directory", *args):
        opts = [mode, str(self.repo), "--scope", self.scope, "--allowlist", str(self.approved)]
        if mode != "directory":
            opts.extend(["--base", self.base])
        if mode == "outgoing":
            opts.extend(["--commits", str(self.commits)])
        return audit.run(opts + list(args))

    def test_exact_files(self):
        self.approved.write_text(self.row())
        self.check()
        self.code.write_bytes(self.code.read_bytes().replace(b"\n", b"\r\n"))
        with self.assertRaises(audit.Rejected):
            self.check()
        self.approved.write_text(self.row())
        (self.code.parent / ".untracked").write_text("extra")
        with self.assertRaises(audit.Rejected):
            self.check()

    def test_path_mode_bytes(self):
        for bad in ["120000", "160000", "100600"]:
            self.approved.write_text(self.row(bad))
            with self.assertRaises(audit.Rejected):
                self.check()
        for suffix in ["../other.py", "other/../colour.py", ".git/config", "C:/fake", "a\\b", "CON.txt"]:
            self.approved.write_text(self.row().replace("colour.py", suffix))
            with self.assertRaises(audit.Rejected):
                self.check()
        self.approved.write_text(self.row()*2)
        with self.assertRaises(audit.Rejected):
            self.check()
        for sample in [b"\x00archive", b"version https" + b"://git-lfs.github.com/spec/v1\n"]:
            self.code.write_bytes(sample)
            self.approved.write_text(self.row())
            with self.assertRaises(audit.Rejected):
                self.check()

    def test_index_bytes_and_mode(self):
        self.init()
        self.code.write_bytes(b"shade = 'red'\n")
        self.approved.write_text(self.row())
        self.git("add", "--", self.scope)
        self.check("staged")
        self.git("update-index", "--chmod=+x", self.code.relative_to(self.repo).as_posix())
        with self.assertRaises(audit.Rejected):
            self.check("staged")
        self.git("update-index", "--chmod=-x", self.code.relative_to(self.repo).as_posix())
        self.code.write_bytes(b"shade = 'yellow'\n")
        self.approved.write_text(self.row())
        with self.assertRaises(audit.Rejected):
            self.check("staged")

    def test_outside_index(self):
        self.init()
        self.approved.write_text(self.row())
        self.other.write_bytes(b"changed by another contributor\n")
        self.git("add", "--", "LICENSE")
        with self.assertRaises(audit.Rejected):
            self.check("staged")

    def test_deleted_intermediate_blob(self):
        self.init()
        unwanted = self.code.with_name("temporary.py")
        unwanted.write_bytes(b"temporary = True\n")
        self.versions.write_text(self.row(path=unwanted))
        intermediate = self.commit("Intermediate version")
        unwanted.unlink()
        self.code.write_bytes(b"shade = 'blue'\n")
        tip = self.commit("Clean final tree")
        self.approved.write_text(self.row())
        self.commits.write_text(f"{intermediate}\n{tip}\n")
        with self.assertRaises(audit.Rejected):
            self.check("outgoing")
        self.check("outgoing", "--history", str(self.versions))
        self.commits.write_text(f"{tip}\n")
        with self.assertRaises(audit.Rejected):
            self.check("outgoing", "--history", str(self.versions))

    def test_merge_and_review_base(self):
        self.init()
        self.git("switch","-q","-c","side")
        self.other.write_bytes(b"outside change\n")
        side = self.commit("Unrelated file")
        self.other.write_bytes(b"example\n")
        restored = self.commit("Undo outside change")
        self.git("switch","-q","trunk")
        self.code.write_bytes(b"shade = 'blue'\n")
        self.approved.write_text(self.row())
        main = self.commit("Approved change")
        self.git("merge","--no-ff","-q","-m","Merge example","side")
        tip = self.git("rev-parse","HEAD")
        self.commits.write_text("\n".join([main, side, restored, tip]))
        original, self.base = self.base, main
        with self.assertRaises(audit.Rejected):
            self.check("outgoing", "--review-base", original)

    def test_allowed_merge(self):
        self.init()
        self.git("switch","-q","-c","side")
        extra = self.code.with_name("swatch.py")
        extra.write_bytes(b"palette = []\n")
        side = self.commit("Sample palette")
        self.git("switch","-q","trunk")
        self.code.write_bytes(b"shade = 'orange'\n")
        main = self.commit("Sample colour")
        self.git("merge","--no-ff","-q","-m","Merge examples","side")
        tip = self.git("rev-parse","HEAD")
        self.approved.write_text(self.row() + self.row(path=extra))
        self.commits.write_text("\n".join([main, side, tip]))
        original, self.base = self.base, main
        result = self.check("outgoing", "--review-base", original)
        self.assertIn("3 commits, 4 parent comparisons", result)


if __name__ == "__main__":
    unittest.main()
