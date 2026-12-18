"""Required synthetic checks. Run from a clean software-only checkout."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
REQUIRED = {
    "reader/tests/test_workspace.py": 6,
    "reader/tests/test_landscape.py": 8,
    "reader/tests/test_guide_claims.py": 9,
    "reader/tests/test_recording_limits.py": 11,
    "reader/tests/test_registry_capacity.py": 7,
    "reader/tests/test_registry_authentication.py": 5,
    "reader/tests/test_registry_disclosure.py": 12,
    "reader/tests/test_registry_oracle.py": 15,
    "reader/tests/test_registry_decision.py": 9,
    "reader/tests/test_registry_products.py": 13,
    "reader/tests/test_synopsis_integrity.py": 4,
    "reader/tests/test_stable_navigation.py": 17,
    "reader/tests/test_navigation.py": 3,
    "reader/tests/test_consistency.py": 8,
    "reader/tests/test_discovery.py": 4,
    "reader/tests/test_discovery_journey.py": 4,
    "reader/tests/test_build.py": 9,
    "reader/tests/test_validate.py": 33,
    "reader/tests/test_joint.py": 10,
    "reader/tests/test_interop.py": 6,
    "reader/tests/test_frequency_support.py": 4,
    "reader/tests/test_coverage_integrity.py": 10,
    "reader/tests/test_pair_support.py": 9,
    "reader/tests/test_directory_keys.py": 1,
    "reader/tests/test_pipeline_contract.py": 2,
    "reader/tests/test_qualified.py": 3,
    "reader/tests/test_open_band.py": 4,
    "reader/tests/test_coverage_available.py": 9,
    "reader/tests/test_coverage_receipts.py": 5,
    "reader/tests/test_failed_coverage.py": 4,
    "reader/tests/test_owners.py": 5,
    "reader/tests/test_contract.py": 15,
    "reader/evaluation/test_evaluation.py": 8,
    "reader/release/test_audit.py": 7,
}
BROWSER = "test_build.StandaloneTests.test_synthetic_browser"


class Checks(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.passed = set()

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed.add(test.id())


def executable(setting, names):
    configured = os.environ.get(setting)
    for candidate in ([configured] if configured else names):
        found = shutil.which(candidate)
        if found and Path(found).is_file():
            return str(Path(found).resolve())
    raise SystemExit(f"FAIL missing executable. Set {setting} to a trusted installation.")


def command(label, args, expected):
    proc = subprocess.run(args, cwd=ROOT, capture_output=True, timeout=180)
    # Never paste a browser DOM, process environment or test payload into CI logs.
    lines = proc.stdout.decode("utf-8", errors="replace").splitlines()
    complete = all(any(line.startswith(tag) for line in lines) for tag in expected)
    if proc.returncode or not complete:
        raise SystemExit(f"FAIL {label} failed or incomplete. Run the individual check locally.")
    print("PASS", label, flush=True)


def unit_checks():
    files = sorted(path for folder in ("reader/tests", "reader/evaluation", "reader/release", "tests")
                   for path in (ROOT / folder).rglob("test_*.py"))
    if not REQUIRED.keys() <= {p.relative_to(ROOT).as_posix() for p in files}:
        raise SystemExit("FAIL required test module missing")
    total = 0
    browser_ran = False
    for path in files:
        name = path.relative_to(ROOT).as_posix()
        suite = unittest.TestLoader().discover(str(path.parent), pattern=path.name)
        cases = suite.countTestCases()
        if cases < REQUIRED.get(name, 1):
            raise SystemExit(f"FAIL empty or incomplete suite {name}")
        result = Checks()
        suite.run(result)
        if (result.testsRun != cases or len(result.passed) != cases or not result.wasSuccessful()
                or result.skipped or result.expectedFailures):
            for kind in ("failures", "errors", "skipped", "expectedFailures"):
                for case, _ in getattr(result, kind):
                    print(kind, case.id().split(" ", 1)[0])
            raise SystemExit(f"FAIL {name} did not pass all {cases} tests")
        if name == "reader/tests/test_build.py":
            browser_ran = BROWSER in result.passed
        total += cases
        print(f"PASS {name} ({cases} tests)", flush=True)
    if not browser_ran:
        raise SystemExit("FAIL isolated browser check did not run")
    print(f"PASS {total} unit tests including isolated Chrome, no skips")


def main():
    if len(sys.argv) != 1:
        raise SystemExit("No arguments accepted. Use only bundled fictional fixtures.")
    os.chdir(ROOT)
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    rscript = executable("RSCRIPT", ["Rscript"])
    browsers = ["google-chrome", "google-chrome-stable"]
    if os.name == "nt":
        browsers.extend(str(Path(os.environ[key]) / "Google/Chrome/Application/chrome.exe")
                        for key in ("ProgramFiles", "ProgramFiles(x86)") if key in os.environ)
    os.environ["READER_TEST_CHROME"] = executable("READER_TEST_CHROME", browsers)
    os.environ["RSCRIPT"] = rscript
    command("15 reference exercises", [sys.executable, "-B", "reader/evaluation/exercises.py",
            "--reference", "--rscript", rscript], ["Bundled reference check 15/15"])
    command("portable R engine", [rscript, "--vanilla", "tests/test-portable-evidence.R"],
            ["PASS explicit review", "PASS same-side denominators", "PASS exact key handling",
             "PASS clean build"])
    # The wrapper executes test-portable-probes.R, then checks the SQL it produced.
    command("R probes and grouped SQL", [sys.executable, "-B", "tests/check_portable_sql.py"],
            ["PASS explicit snapshot", "PASS matching database", "PASS quoted diagnostic",
             "PASS grouped SQL"])
    unit_checks()


if __name__ == "__main__":
    main()
