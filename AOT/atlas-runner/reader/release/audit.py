"""Read-only local source audit. Approval files come from a separate review."""
from __future__ import annotations

import argparse
from functools import lru_cache
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import sys


class Rejected(Exception):
    pass


def require(ok, reason):
    if not ok:
        raise Rejected(reason)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


LIMIT = 8 * 1024 * 1024
REGULAR = {"100644", "100755"}
TEXT = {".r", ".py", ".sql", ".js", ".cjs", ".mjs", ".html", ".css", ".svg", ".txt",
        ".json", ".toml", ".yml", ".yaml", ".sh", ".ps1", ".ts"}
SPECIAL = {"LICENSE", "DESCRIPTION", "NAMESPACE", ".gitattributes", ".gitignore"}


def safe_path(path):
    for part in path.split("/"):
        require(re.fullmatch(r"[a-zA-Z0-9._-]+", part) and not part.endswith(".")
                and part.lower() != ".git"
                and not re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", part),
                "Unsafe or non-portable source path")


def text_code(data):
    require(len(data) <= LIMIT and b"\x00" not in data and
            not data.startswith((b"PK\x03\x04", b"version https:" + b"//git-lfs.")),
            "Binary, oversized, archive or external object")
    try:
        data.decode("utf-8")
    except UnicodeError:
        raise Rejected("Invalid UTF-8 source") from None
    require(not re.search(rb"[\x01-\x08\x0b\x0c\x0e-\x1f\x7f]", data),
            "Unexpected control bytes")
    return sha256(data)


def check_path(path):
    info = path.lstat()
    require(not stat.S_ISLNK(info.st_mode) and not getattr(info, "st_file_attributes", 0)
            & stat.FILE_ATTRIBUTE_REPARSE_POINT, "Linked or redirected path")
    return info


def read(path):
    attrs = check_path(path)
    require(stat.S_ISREG(attrs.st_mode) and attrs.st_size <= LIMIT, "Expected bounded regular file")
    return path.read_bytes()


def approvals(file, prefix, *, history=False):
    rows = set()
    folded = {}
    for line in read(file).decode("utf-8").splitlines():
        parts = line.split("\t")
        require(len(parts) == 3, "Approval rows need a digest, mode and path")
        digest, mode, path = parts
        safe_path(path)
        require(path.startswith(prefix) and mode in REGULAR and re.fullmatch("[a-f0-9]{64}", digest),
                "Invalid scope, mode or SHA-256 approval")
        require(Path(path).suffix.lower() in TEXT or Path(path).name in SPECIAL,
                "File type outside the source policy")
        previous = folded.get(path.casefold())
        require(previous is None or (history and previous == path), "Duplicate or colliding path")
        folded[path.casefold()] = path
        row = path, mode, digest
        require(row not in rows, "Duplicate file approval")
        rows.add(row)
    require(rows, "Empty file approval list")
    return rows


def working_copy(root, scope, expected):
    directory = root
    for part in Path(scope).parts:
        directory /= part
        require(stat.S_ISDIR(check_path(directory).st_mode), "Expected directory")
    seen = set()
    todo = [directory]
    while todo:
        folder = todo.pop()
        for path in folder.iterdir():
            if folder == root and path.name == ".git":
                continue
            name = path.relative_to(root).as_posix()
            safe_path(name)
            info = check_path(path)
            if stat.S_ISDIR(info.st_mode):
                todo.append(path)
                continue
            mode = "100755" if info.st_mode & 0o111 else "100644"
            want = expected.get(name)
            require(want is not None, "Extra file in the software directory")
            # Windows projects Git executable bits through the index only.
            if os.name != "nt":
                require(mode == want[0], "Working file mode differs from approval")
            require(text_code(read(path)) == want[1], "Working file bytes differ from approval")
            seen.add(name)
    require(seen == expected.keys(), "Missing approved file")


class Repository:
    def __init__(self, root):
        self.root = root
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_OPTIONAL_LOCKS="0", GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1",
                        GIT_ALLOW_PROTOCOL="", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_TERMINAL_PROMPT="0")
        top = Path(os.fsdecode(self.git("rev-parse", "--show-toplevel").strip()))
        require(top.resolve() == root.resolve(), "Use the exact checkout root")
        require(self.git("rev-parse", "--is-shallow-repository").strip() == b"false",
                "Shallow history is unverifiable")
        grafts = self.git("rev-parse", "--git-path", "info/grafts").strip()
        require(not (root / os.fsdecode(grafts)).exists(), "Grafted history is unverifiable")
        self.algo = self.git("rev-parse", "--show-object-format").strip().decode("ascii")
        require(self.algo in ("sha1", "sha256"), "Unsupported object format")
        self.oid_size = hashlib.new(self.algo).digest_size * 2

    def git(self, *args):
        cmd = ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", *args]
        result = subprocess.run(cmd, cwd=self.root, env=self.env, stdout=subprocess.PIPE,
                                stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=60)
        require(result.returncode == 0, "Local Git check failed for " + args[0])
        return result.stdout

    def oid(self, text):
        require(len(text) == self.oid_size and re.fullmatch("[0-9a-f]+", text),
                "Use full lowercase object IDs")
        return text

    def head(self):
        return self.oid(self.git("rev-parse", "--verify", "HEAD").strip().decode("ascii"))

    def read_object(self, kind, oid):
        require(int(self.git("cat-file", "-s", oid)) <= LIMIT, "Oversized Git object")
        data = self.git("cat-file", kind, oid)
        header = f"{kind} {len(data)}\0".encode("ascii")
        require(hashlib.new(self.algo, header + data).hexdigest() == oid, "Mismatched Git object")
        return data

    @lru_cache(maxsize=16384)
    def blob(self, oid):
        return text_code(self.read_object("blob", oid))

    @lru_cache(maxsize=128)
    def tree(self, commit):
        records = self.git("ls-tree", "-r", "-t", "--full-tree", "-z", commit)
        return self.entries(records, False)

    def index(self):
        return self.entries(self.git("ls-files", "--stage", "-z"), True)

    def entries(self, records, index):
        result = {}
        directories = set()
        parents = set()
        for entry in records.split(b"\0"):
            if not entry:
                continue
            meta, name = entry.split(b"\t", 1)
            path = name.decode("utf-8")
            require(path not in result and path not in directories, "Conflicting index or tree entries")
            if index:
                mode, oid, stage = meta.decode("ascii").split()
                require(stage == "0", "Resolve all conflicts first")
            else:
                mode, kind, oid = meta.decode("ascii").split()
                parents.add(path.rpartition("/")[0])
                if kind == "tree":
                    directories.add(path)
                    continue
            result[path] = mode, self.oid(oid)
        require(not directories - parents, "Unexpected empty tree")
        return result

    def approved_row(self, path, item):
        mode, oid = item
        safe_path(path)
        require(mode in REGULAR, "Link, submodule or nonregular mode")
        return path, mode, self.blob(oid)

    def verify_final(self, files, expected, prefix):
        actual = {self.approved_row(path, value) for path, value in files.items() if path.startswith(prefix)}
        require(actual == expected, "Git bytes, modes or paths differ from the final approval")

    @staticmethod
    def changes(before, after, prefix):
        for name in before.keys() | after.keys():
            if before.get(name) != after.get(name):
                require(name.startswith(prefix), "Changes outside the approved directory")
                safe_path(name)
                yield name

    def staged(self, base, expected, prefix):
        require(base == self.head(), "The staged base must match HEAD")
        files = self.index()
        changes = list(self.changes(self.tree(base), files, prefix))
        require(changes, "No staged changes")
        self.verify_final(files, expected, prefix)
        self.git("diff", "--cached", "--no-textconv", "--no-ext-diff", "--check", base, "--")
        require(self.index() == files and self.head() == base, "Index or HEAD changed during review")
        return f"{len(changes)} staged changes"

    def outgoing(self, base, review_base, approved, expected, history, prefix):
        head = self.head()
        commits = set()
        for start in {base, review_base}:
            self.git("merge-base", "--is-ancestor", start, head)
            listing = self.git("rev-list", start + ".." + head).decode("ascii").splitlines()
            commits.update(self.oid(line) for line in listing)
        require(commits and commits == set(approved) and len(approved) == len(commits),
                "Commit approvals must exactly cover both full ranges")
        self.verify_final(self.tree(head), expected, prefix)
        seen = set()
        edges = 0
        for commit in sorted(commits):
            raw = self.read_object("commit", commit)
            headers = raw.split(b"\n\n", 1)[0].split(b"\n")
            parents = [self.oid(h[7:].decode("ascii")) for h in headers if h.startswith(b"parent ")]
            current = self.tree(commit)
            # A merged side branch may include a new root. Treat it as all additions.
            for parent in parents or [None]:
                prior = self.tree(parent) if parent else {}
                edges += 1
                for name in self.changes(prior, current, prefix):
                    if name in current:
                        row = self.approved_row(name, current[name])
                        require(row in expected or row in history, "Unapproved historical blob or mode")
                        if row not in expected:
                            seen.add(row)
        require(seen == history, "Stale or redundant historical approvals")
        require(self.head() == head, "HEAD changed during review")
        return f"{len(commits)} commits, {edges} parent comparisons, {len(seen)} earlier versions, tip {head}"


def run(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("directory", "staged", "outgoing"))
    parser.add_argument("root", type=Path)
    parser.add_argument("--scope", required=True, help="directory relative to the root, or .")
    parser.add_argument("--allowlist", required=True, type=Path)
    parser.add_argument("--base")
    parser.add_argument("--review-base")
    parser.add_argument("--history", type=Path)
    parser.add_argument("--commits", type=Path)
    args = parser.parse_args(argv)
    root = args.root.absolute()
    require(stat.S_ISDIR(check_path(root).st_mode), "Expected directory")
    if args.scope != ".":
        safe_path(args.scope)
    prefix = "" if args.scope == "." else args.scope + "/"
    expected = approvals(args.allowlist, prefix)
    working_copy(root, args.scope, {name: (mode, sha) for name, mode, sha in expected})
    if args.mode != "outgoing":
        require(not (args.commits or args.review_base or args.history), "History options require outgoing mode")
    result = "working directory only (Git modes pending)"
    if args.mode == "directory":
        require(not args.base, "No base is used for directory mode")
    else:
        require(args.base, "A reviewed base is required")
        repo = Repository(root)
        base = repo.oid(args.base)
        require(repo.git("cat-file", "-t", base).strip() == b"commit", "The base must be a commit")
        if args.mode == "staged":
            result = repo.staged(base, expected, prefix)
        else:
            require(args.commits, "An independent reviewed commit list is required")
            ids = [repo.oid(line) for line in read(args.commits).decode("ascii").splitlines()]
            history = approvals(args.history, prefix, history=True) if args.history else set()
            review_base = repo.oid(args.review_base or base)
            require(repo.git("cat-file", "-t", review_base).strip() == b"commit", "The review base must be a commit")
            result = repo.outgoing(base, review_base, ids, expected, history, prefix)
    canonical = "".join(f"{sha}\t{mode}\t{name}\n" for name, mode, sha in sorted(expected))
    return f"PASS {len(expected)} approved source files, {result}\nInventory SHA-256 {sha256(canonical.encode())}"


if __name__ == "__main__":
    try:
        print(run(sys.argv[1:]))
    except Rejected as error:
        sys.exit("STOP " + str(error))
    except (OSError, UnicodeError, ValueError, subprocess.SubprocessError):
        sys.exit("STOP Unable to verify local source or Git objects")
