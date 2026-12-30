"""Exercise qualified search using only an invented vocabulary and local fixtures."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from urllib.parse import urlencode

from test_build import build, package, sample
from test_owners import browser


def policy():
    def rule(names, terms, intent, title, links=None):
        return dict(queries=names, terms=terms, references=[], title=title, intent=intent,
                    body="Check the original definition.", links=links or [])
    return dict(version=2, qualifiers=[["wood", "timber"], ["oak"]], negations=["without", "not"],
                rules=[
                    rule(["grove"], [], "guide", "Two meanings", [["Plan", "studies", "plan"]]),
                    rule(["grove marker"], ["grove marker"], "explicit", "Specific marker"),
                    rule(["bud", "bloom"], ["illustrative marker"], "term", "A bud"),
                    rule(["budsize"], ["illustrative marker"], "related", "Size proxy"),
                    rule(["x001"], [], "guide", "Ambiguous", [["Plan", "studies", "plan"]]),
                ])


class QualifiedTests(unittest.TestCase):
    def test_reviewed_connectors_and_slash_units(self):
        obj = policy()
        obj["slashUnits"] = ["mL/min", "kg/m2"]
        obj["rules"][2]["connectors"] = [["in", "wood"], ["i", "timber"]]
        self.assertEqual(build._discovery(obj, {"plan"}, ""), obj)
        for invalid in (["anything"], ["a/"], ["ml / min"], ["ml/min", "ML/min"], ["x/y?"]):
            with self.subTest(units=invalid), self.assertRaises(ValueError):
                build._discovery(dict(obj, slashUnits=invalid), {"plan"}, "")
        for i, pairs in ((2, [["not", "wood"]]), (2, [["in", "other"]]), (0, [["in", "wood"]]),
                         (2, [["in"]]), (2, [["i", "oak"], ["i", "oak"]])):
            trial = deepcopy(obj)
            trial["rules"][i]["connectors"] = pairs
            with self.subTest(index=i, pairs=pairs), self.assertRaises(ValueError):
                build._discovery(trial, {"plan"}, "")

    def test_policy_contract(self):
        obj = policy()
        self.assertEqual(build._discovery(obj, {"plan"}, ""), obj)
        for key, value in (("qualifiers", [["wood"], ["wood"]]), ("negations", ["no way"]),
                           ("qualifiers", [["without"]]), ("negations", []), ("version", 3)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                build._discovery(dict(obj, **{key: value}), {"plan"}, "")
        for i, patch in [(0, dict(queries=["not grove"])), (1, dict(terms=["other"])),
                         (2, dict(intent="guide")), (2, dict(intent="unsafe")),
                         (2, dict(references=["<tag>"])), (3, dict(queries=["BUD"]))]:
            trial = deepcopy(obj)
            trial["rules"][i].update(patch)
            with self.subTest(rule=i), self.assertRaises(ValueError):
                build._discovery(trial, {"plan"}, "")

    @unittest.skipUnless(os.environ.get("READER_TEST_CHROME"), "Needs a local browser")
    def test_query_intent(self):
        with tempfile.TemporaryDirectory() as work:
            opts = sample(Path(work) / "mock")
            path = opts["settings"]
            config = json.loads(path.read_bytes())
            path.write_bytes(package.encode(dict(config, discovery=policy())).encode("utf-8"))
            build.build(**dict(opts, config_sha256=package.digest(path)))
            def results(q, view="find"):
                page = browser(opts["output"], view + "?" + urlencode({"q": q}))
                self.assertIn('data-ready="' + view + '"', page)
                return page.split('id="results">', 1)[1]
            for q in ["grove oak", "oak grove"]:
                r = results(q)
                self.assertIn("Two meanings", r)
                self.assertIn("0 matches", r)
            self.assertIn("Clarify", results("without bud"))
            for q in ["grove -marker", "grove ≠ marker", "grove != marker",
                      "grove −marker", "grove (non-marker)", "bud -timber"]:
                with self.subTest(q=q):
                    exclusion = results(q)
                    self.assertIn("Clarify", exclusion)
                    self.assertIn("0 matches", exclusion)
                    self.assertNotIn("direct-match", exclusion)
            self.assertIn("Two meanings", results("grove-oak"))
            self.assertIn("Clarify", results("grove -marker", "reference"))
            self.assertIn("Clarify", results("grove -marker", "tests"))
            self.assertIn("Clarify", results("grove marker bud"))
            self.assertIn("0 matches", results("bud timber", "tests"))
            related = results("budsize")
            self.assertIn("Size proxy", related)
            self.assertIn("related-match", related)
            self.assertNotIn("direct-match", related)
            self.assertIn("direct-match", results("X001", "tests"))
            self.assertIn("reference-match", results("X001", "reference"))


if __name__ == "__main__":
    unittest.main()
