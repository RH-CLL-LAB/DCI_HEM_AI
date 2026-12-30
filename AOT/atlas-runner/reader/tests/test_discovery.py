"""Fictional search guidance and detached output regression checks."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from test_build import build, sample, package
from test_owners import browser
from test_validate import _fixtures


def policy():
    return dict(version=1, rules=[
        dict(queries=["bud", "büd count"], terms=["Illustrative marker"],
             title="Bud counts", body="The term can have two meanings.", links=[]),
        dict(queries=["ring", "tree ring"], terms=[], title="Ring or marker?",
             body="A marker cannot establish ring count.",
             links=[["Study limitations", "studies", "plan"], ["Definitions only", "reference", "rings"]])
    ])


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)

    def inputs(self, rows=None):
        opts = sample(self.work / "input", rows)
        path = opts["settings"]
        config = json.loads(path.read_bytes())
        config["discovery"] = policy()
        path.write_bytes(package.encode(config).encode())
        opts["config_sha256"] = package.digest(path)
        return opts

    def test_external_rules(self):
        opts = self.inputs()
        site = opts["output"]
        build.build(**opts)
        raw = (site / "reader-index.js").read_text(encoding="utf-8")
        index = json.loads(raw.removeprefix("window.evidenceIndex=").removesuffix(";\n"))
        self.assertEqual(index["profile"]["discovery"],policy()["rules"])
        self.assertEqual(index["totals"]["tests"],1)
        self.assertNotIn("Bud counts", (site/"parts"/"tests-0.js").read_text(encoding="utf-8"))

    def test_invalid_guidance(self):
        for edit in (dict(queries=["büd"]),dict(queries=["..."]),dict(terms=["<script>"]),
                     dict(links=[["Wrong", "studies", "absent"]]),
                     dict(links=[["Unbound", "vitals", ""]]),
                     dict(links=[["Unsafe", "other", "location"]]),
                     dict(links=[["Cycle", "tests", "bud"]]),dict(links=[])):
            with self.subTest(edit=edit):
                obj = policy()
                obj["rules"][1].update(edit)
                with self.assertRaises(ValueError):
                    build._discovery(obj, {"plan"}, "")

    @unittest.skipUnless(os.environ.get("READER_TEST_CHROME"), "Needs a local browser")
    def test_guided_search_and_exact_identity(self):
        opts = self.inputs()
        site = opts["output"]
        build.build(**opts)
        for q in ["bud","b%C3%BCd+count","X001"]:
            dom = browser(site,"find?q="+q)
            self.assertIn('href="#test?code=X001',dom)
            self.assertEqual('aria-label="Search guidance"' in dom, q!="X001")
        dom = browser(site,"find?q=ring")
        self.assertIn("A marker cannot establish ring count.",dom)
        self.assertIn('href="#studies?study=plan"',dom)
        self.assertIn('href="#reference?q=rings"',dom)
        self.assertIn("0 matches", dom)

    @unittest.skipUnless(os.environ.get("READER_TEST_CHROME"), "Needs a local browser")
    def test_held_views_and_stale_index(self):
        rows = _fixtures()
        rows["source-populations"][0]["repeated"] = 41
        opts = self.inputs(rows)
        site = opts["output"]
        build.build(**opts,review_only=True)
        for route in ["studies?study=plan", "downloads", "field?source=Oak&field=Pr%C3%B8ve"]:
            dom = browser(site,route)
            self.assertIn("Disclosure hold",dom)
            self.assertNotIn('id="copy"',dom)
            self.assertNotIn('id="save"',dom)
            self.assertNotIn('href="downloads/',dom)
            self.assertNotIn('<a download',dom)
            self.assertNotIn('data-ready="error"',dom)
        path = site/"reader-index.js"
        original = path.read_text(encoding="utf-8")
        index = json.loads(original.removeprefix("window.evidenceIndex=").removesuffix(";\n"))
        for bad in (None, dict(index["decision"],profile_sha256="b"*64),
                    dict(index["decision"],state="approved",review_only=False,disclosure_hold=False)):
            path.write_bytes(("window.evidenceIndex="+package.encode(dict(index, decision=bad))+";\n").encode())
            self.assertIn('data-ready="error"',browser(site,"downloads"))


if __name__=="__main__":
    unittest.main()
