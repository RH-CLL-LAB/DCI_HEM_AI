"""Synthetic-only standalone build and package acceptance tests."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from screened import build, package
from test_validate import IDENTITY, make_site, _fixtures


def sample(directory, rows=None):
    """Create input files for a local fictional demonstration, never a deployment."""
    directory.mkdir()
    with tempfile.TemporaryDirectory(dir=directory) as work:
        source = Path(work)
        vocabulary = make_site(source, rows)
        # A valid manifest can cover an old executable reader. It must not be used.
        package.write(source / "ignored.js", 'throw new Error("ARCHIVE_SCRIPT_CANARY");')
        manifest = source / "public-manifest.json"
        previous = json.loads(manifest.read_bytes())
        previous["files"] = package.inventory(source, ("public-manifest.json",))
        manifest.write_text(package.encode(previous), encoding="utf-8")
        archive = directory / "demo.zip"
        with ZipFile(archive, "x", ZIP_DEFLATED) as z:
            for file in sorted(source.rglob("*")):
                if file.is_file():
                    z.write(file, file.relative_to(source).as_posix())
    settings = directory / "settings.json"
    cfg = dict(version=1, **IDENTITY,
               profile=dict(title="Fictional grove", release="Synthetic example", revision="demo-1",
                            threshold=12, home="explore.html", dictionary="", timeExamples=["Oak"],
                            featured=[["Oak marker", "test", {"code": "X001"}],
                                      ["Example study", "studies", {"study": "plan"}]],
                            keyCases=[["Registry", "oak"]], laboratories=["Oak"],
                            sourceNotes={"oak": "Only eligible records support person counts."},
                            labels={"X001": "Illustrative marker"}, aliases={"X001": "Grove marker"}),
               vocabulary={k: sorted(v) for k, v in vocabulary.items()},
               synonyms=[dict(source="Oak", field="Prøve", terms=["Sample"])],
               guides=[dict(key="plan", title="Example design", question="Which records have evidence?",
                            steps=[dict(heading="Select a field", body="Review the source and its limitations.",
                                        citations=["field-evidence.csv / Oak / Prøve"],
                                        links=[dict(label="Sample", source="Oak", field="Prøve"),
                                               dict(label="Descriptor", descriptor="X001"),
                                               dict(label="Related records", pair="comparison")])])])
    package.write(settings, json.dumps(cfg, indent=2, ensure_ascii=False))
    return dict(archive=archive, settings=settings, output=directory / "reader",
                config_sha256=package.digest(settings), input_sha256=package.digest(archive))


def invoke(inputs):
    return [sys.executable, "-B", "-m", "screened.build", str(inputs["archive"]), str(inputs["settings"]),
            str(inputs["output"]), "--config-sha256", inputs["config_sha256"], "--input-sha256", inputs["input_sha256"]]


class StandaloneTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name) / "Synthetic prøve"
        self.inputs = sample(self.directory)
        self.site = self.inputs["output"]

    def settings(self):
        return json.loads(self.inputs["settings"].read_bytes())

    def change(self, cfg):
        self.inputs["settings"].write_text(package.encode(cfg), encoding="utf-8")
        self.inputs["config_sha256"] = package.digest(self.inputs["settings"])

    def denied(self):
        with self.assertRaises(ValueError):
            build.build(**self.inputs)
        self.assertFalse(self.site.exists())
        self.assertEqual(sorted(p.name for p in self.directory.iterdir()), ["demo.zip", "settings.json"])

    def test_nested_review_hold_is_package_wide(self):
        rows = _fixtures()
        owner = rows["aggregate-products"][0]
        owner.update(record_count=90, share_of_eligible="0.5625")
        rows["source-populations"][0]["repeated"] = 60
        rows["test-coverage"] = []
        rows["aggregate-products"].extend([
            dict(owner,group_value="recorded",record_count=50,person_count=21,repeated=21,share_of_eligible="0.3125"),
            dict(owner,group_value="missing",record_count=40,person_count=20,repeated=20,share_of_eligible="0.25")
        ])
        inputs = sample(self.directory.parent/"held",rows)
        with self.assertRaisesRegex(ValueError, "^Disclosure review required before release$"):
            build.build(**inputs)
        self.assertFalse(inputs["output"].exists())
        pin = build.build(**inputs, review_only=True)
        manifest = package.verify_tree(inputs["output"],pin=pin)
        self.assertTrue(manifest["disclosure_hold"] and manifest["review_only"])
        self.assertIn("Private review only",(inputs["output"]/"explore.html").read_text(encoding="utf-8"))
        self.assert_restricted(inputs["output"], manifest, "held")
        with self.assertRaises(ValueError):
            build.build(**{**inputs, "output": self.directory/"invalid"}, approved_decision_sha256="b"*64)
        self.assertFalse((self.directory/"invalid").exists())

    def assert_restricted(self, site, manifest, state):
        self.assertNotEqual(state, "approved")
        self.assertTrue(manifest["review_only"])
        self.assertEqual(manifest["release_state"], state)
        self.assertEqual(manifest["disclosure_hold"], state=="held")
        catalog=json.loads((site/"catalogue.json").read_bytes())
        self.assertEqual(catalog["decision"], manifest["decision"])
        self.assertEqual(catalog["use"]["default_retrieval"], "abstain")
        self.assertEqual(catalog["disclosure_hold"], manifest["disclosure_hold"])
        script=(site/"reader-index.js").read_text(encoding="utf-8")
        index=json.loads(script.removeprefix("window.evidenceIndex=").removesuffix(";\n"))
        self.assertEqual(index["decision"], manifest["decision"])
        self.assertEqual(len(index["downloads"]), 6)
        self.assertFalse((site/"downloads").exists())
        self.assertFalse((site/"manual.txt").exists())
        self.assertFalse((site/"onboarding.txt").exists())
        self.assertIn("Private review only",(site/"OPERATING.txt").read_text(encoding="utf-8"))

    def test_explicit_review_context(self):
        pin=build.build(**self.inputs, review_only=True)
        self.assert_restricted(self.site,package.verify_tree(self.site,pin=pin),"review_only")

    def test_stale_approval_does_not_authorise_output(self):
        with self.assertRaises(ValueError):
            build.build(**self.inputs,approved_decision_sha256="f"*64)
        self.assertFalse(self.site.exists())

    def test_approved_fictional_downloads(self):
        cfg=self.settings()
        with tempfile.TemporaryDirectory() as work:
            data=build._read_inputs(self.inputs["archive"],self.inputs["input_sha256"],cfg,Path(work)/"input")
            decision=build.release_decision(data,revision=cfg["profile"]["revision"],
                        input_sha256=self.inputs["input_sha256"],profile_sha256=self.inputs["config_sha256"],
                        approved=True,review_only=False,disclosure_hold=False)
        pin=build.build(**self.inputs,approved_decision_sha256=decision["decision_sha256"])
        manifest=package.verify_tree(self.site,pin=pin)
        self.assertEqual(manifest["decision"],decision)
        self.assertFalse(manifest["review_only"] or manifest["disclosure_hold"])
        self.assertEqual(json.loads((self.site/"catalogue.json").read_bytes())["release_state"],"approved")
        with ZipFile(self.inputs["archive"]) as z:
            for name in build.MEMBERS:
                self.assertEqual(z.read(name), (self.site / name).read_bytes())
        self.assertTrue((self.site / "onboarding.txt").is_file())
        self.assertTrue((self.site / "manual.txt").is_file())
        self.assertNotIn("Private review only",(self.site/"explore.html").read_text(encoding="utf-8"))

    def test_command_build_and_verify(self):
        proc = subprocess.run(invoke(self.inputs), cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        pin = proc.stdout.strip().split()[-1]
        manifest = package.verify_tree(self.site, pin=pin)
        self.assertEqual(manifest["profile_sha256"], self.inputs["config_sha256"])
        self.assertEqual(manifest["input_sha256"], self.inputs["input_sha256"])
        self.assertLessEqual(manifest["opening_bytes"], 524288)
        web = ROOT / "web"
        for part in ("layout.html", "base.css", "media.css", "landscape.css", "routes.js", "bootstrap.js", "reader.js"):
            self.assertEqual(manifest["source_sha256"]["web/" + part], package.digest(web / part))
            self.assertFalse((self.site / part).exists())
        self.assertEqual((self.site / "explore.js").read_bytes(),
                         (web / "routes.js").read_bytes() + (web / "bootstrap.js").read_bytes() + (web / "reader.js").read_bytes())
        self.assertEqual((self.site / "explore.css").read_bytes(),
                         (web / "base.css").read_bytes() + (web / "media.css").read_bytes() + (web / "landscape.css").read_bytes())
        page = (self.site / "explore.html").read_text(encoding="utf-8")
        self.assertEqual(page, build.DOCUMENT_HEAD + build.body_start(manifest["decision"]).decode() +
                         (web / "layout.html").read_text(encoding="utf-8") + "</body></html>\n")
        self.assertIn("connect-src 'none'", page)
        self.assertLess(page.index("Content-Security-Policy"), page.index("<script"))
        self.assertEqual(page.count("<script"), 2)
        self.assertFalse((self.site / "public-manifest.json").exists())
        self.assertFalse((self.site / "ignored.js").exists())
        for file in self.site.rglob("*"):
            if file.is_file():
                self.assertNotIn(b"ARCHIVE_SCRIPT_CANARY", file.read_bytes())
        self.assert_restricted(self.site, manifest, "unresolved")
        self.assertIn("Sample", (self.site / "parts/terms-0.js").read_text(encoding="utf-8"))
        self.assertIn("Example design", (self.site / "parts/guides.js").read_text(encoding="utf-8"))
        self.assertEqual(build.build(**{**self.inputs, "output": self.directory / "another"}), pin)
        with self.assertRaises(ValueError):
            build.build(**self.inputs)
        package.verify_tree(self.site, pin=pin)

    def test_pins_and_redacted_errors(self):
        for key in ("config_sha256", "input_sha256"):
            previous = self.inputs[key]
            self.inputs[key] = "0"*64
            self.denied()
            proc = subprocess.run(invoke(self.inputs), cwd=ROOT, capture_output=True, text=True, timeout=30)
            self.assertNotEqual(proc.returncode, 0)
            self.assertNotIn(str(self.directory), proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.inputs[key] = previous

    def test_broken_bindings_and_external_content(self):
        cfg = self.settings()
        for key, value in (("home", "//external.invalid"), ("home", "javascript:void(0)"),
                           ("home", "../outside.html"), ("dictionary", "archive.html"),
                           ("title", "<script>bad()</script>"), ("labels", {"unobserved": "New"}),
                           ("threshold", 0), ("laboratories", ["oak"]), ("vitalSource", "oak"),
                           ("sourceNotes", {"unreviewed": "Hidden"}), ("featured", [["Open", "field",
                            {"source": "Oak", "field": "Flag"}]]), ("unrecognised", [])):
            with self.subTest(key=key):
                self.change({**cfg, "profile": {**cfg["profile"], key: value}})
                self.denied()
        for update in ({"build_id": "unrelated"}, {"synonyms": cfg["synonyms"] * 2},
                       {"vocabulary": {**cfg["vocabulary"], "encoding": []}}, {"private": "denied"}):
            self.change({**cfg, **update})
            self.denied()
        cfg["guides"][0]["steps"][0]["links"][0]["field"] = "Flag"
        self.change(cfg)
        self.denied()

    def test_manifest_digest_and_extra_path(self):
        original = self.inputs["archive"]
        for mode in ("extra", "modified", "missing"):
            with self.subTest(mode=mode):
                modified = self.directory / "rejected.zip"
                with ZipFile(original) as before, ZipFile(modified, "w") as after:
                    for name in before.namelist():
                        if mode == "missing" and name.endswith("source-populations.csv"):
                            continue
                        body = before.read(name)
                        if mode == "modified" and name.endswith("source-populations.csv"):
                            body += b" "
                        after.writestr(name, body)
                    if mode == "extra":
                        after.writestr("undeclared.csv", b"unlisted")
                with self.assertRaises(ValueError):
                    build.build(**{**self.inputs, "archive": modified, "input_sha256": package.digest(modified)})
                self.assertFalse(self.site.exists())

    @unittest.skipUnless(os.environ.get("READER_TEST_CHROME"), "Set READER_TEST_CHROME for synthetic browser checks")
    def test_synthetic_browser(self):
        build.build(**self.inputs)
        for route, expected in (("", "find"), ("#test?code=X001", "test"), ("#studies?study=plan", "studies"),
                                ("#downloads", "downloads"), ("#help", "help"), ("#time?source=Oak", "time")):
            with self.subTest(route=route), tempfile.TemporaryDirectory(dir=self.directory) as profile:
                command = [
                    os.environ["READER_TEST_CHROME"], "--headless=new", "--no-first-run",
                    "--no-default-browser-check", "--disable-sync", "--disable-background-networking",
                    "--disable-component-update", "--host-resolver-rules=MAP * ~NOTFOUND", "--no-proxy-server",
                    "--disable-gpu", "--user-data-dir=" + profile, "--virtual-time-budget=3000", "--dump-dom",
                    (self.site / "explore.html").as_uri() + route,
                ]
                kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
                result = subprocess.run(command, capture_output=True, timeout=40, **kwargs)
                self.assertEqual(result.returncode, 0)
                dom = result.stdout.decode("utf-8")
                self.assertIn('data-ready="' + expected + '"', dom)
                self.assertNotIn("ARCHIVE_SCRIPT_CANARY", dom)
                self.assertIn("Private review only", dom)
                self.assertNotIn('id="copy"',dom)
                self.assertNotIn('id="save"',dom)
                self.assertNotIn('href="downloads/',dom)
                self.assertNotIn("<a download",dom)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--example":
        example = sample(Path(sys.argv[2]))
        print("Fictional example created. From the software directory run")
        print(subprocess.list2cmdline(["python", *invoke(example)[1:]]))
    else:
        unittest.main()
