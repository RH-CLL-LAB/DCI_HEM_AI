"""Fictional registry proof and decision propagation, including independent pins."""
from copy import deepcopy
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from test_registry_capacity import configure, registry, reviewed, REGISTRY, KEY
from test_build import build, package, sample
from test_contract import Lookup, ReviewContext, VERSION, decision_for
from screened.validate import disclosure_review_required


class RegistryDecision(unittest.TestCase):
    def fixture(self, n=61, pinned=True):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        rows = registry(n, "integer", records=110, repeats=10)
        policy = reviewed(rows)
        args = sample(root/"demo", rows)
        configure(args, rows, policy if pinned else None)
        config = json.loads(args["settings"].read_bytes())
        tables = build._read_inputs(args["archive"], args["input_sha256"], config, root/"decoded")
        return tables, args

    def test_policy_survives_decision_recheck(self):
        tables, args = self.fixture()
        self.assertTrue(disclosure_review_required(tables))
        with self.assertRaises(ValueError):
            decision_for(tables, approved=True, profile_sha256=args["config_sha256"],
                         input_sha256=args["input_sha256"])
        with patch.object(build, "project", side_effect=AssertionError("premature projection")):
            with self.assertRaisesRegex(ValueError, "Disclosure review required"):
                build.build(**args)
        self.assertFalse(args["output"].exists())

    def test_stale_or_stripped_policy_cannot_weaken_hold(self):
        tables, args = self.fixture()
        other, _ = self.fixture(pinned=False)
        self.assertFalse(disclosure_review_required(other))
        self.assertTrue(disclosure_review_required(dict(tables)))
        with self.assertRaises(ValueError):
            disclosure_review_required(tables, registry_review=other.registry_review)
        current = deepcopy(tables)
        current["field-evidence"][-1].update(n_available="65", n_missing="45")
        with self.assertRaises(ValueError):
            decision_for(current, approved=True, input_sha256=args["input_sha256"],
                         profile_sha256=args["config_sha256"])
        # Using a clean unpinned policy with the pinned profile is not a new approval.
        with self.assertRaises(ValueError):
            decision_for(other, approved=True, profile_sha256=args["config_sha256"],
                         input_sha256=args["input_sha256"])

    def test_held_outputs_agree(self):
        tables, args = self.fixture()
        pin = build.build(**args, review_only=True)
        site = args["output"]
        manifest = package.verify_tree(site, pin=pin)
        decision = manifest["decision"]
        self.assertEqual(decision["state"], "held")
        index = json.loads((site/"reader-index.js").read_text(encoding="utf-8")
                           .removeprefix("window.evidenceIndex=").removesuffix(";\n"))
        catalog = json.loads((site/"catalogue.json").read_bytes())
        self.assertEqual(index["decision"], decision)
        for obj in (catalog, manifest):
            self.assertEqual(obj["decision"], decision)
            self.assertIs(obj["review_only"], True)
            self.assertIs(obj["disclosure_hold"], True)
            self.assertEqual(obj["release_state"], "held")
        self.assertIn("Decision held", (site/"OPERATING.txt").read_text(encoding="utf-8"))
        self.assertFalse((site/"downloads").exists())
        context = ReviewContext.for_private_review(decision, purpose="verification")
        for t, ctx in [(tables, None), (dict(tables), context)]:
            answer = Lookup(t, decision=decision, review_context=ctx).resolve(REGISTRY, KEY, "n_valid", **VERSION)
            self.assertEqual(answer["decision"], "abstain")
            self.assertNotIn("value", answer)
        answer = Lookup(tables, decision=decision, review_context=context).resolve(REGISTRY, KEY, "n_valid", **VERSION)
        self.assertEqual(str(answer["value"]), "60")

    def test_unbound_profile_digest_cannot_assert_policy_absence(self):
        _, args = self.fixture()
        config = json.loads(args["settings"].read_bytes())
        del config["registry_missing_policy"]
        with self.assertRaises(ValueError):
            build._read_inputs(args["archive"], args["input_sha256"], config, args["output"],
                               profile_sha256=args["config_sha256"])

    def test_removed_independent_hold_cannot_mint_new_decision(self):
        rows = registry(60, "integer", records=110, repeats=10)
        policy = reviewed(rows)
        rows["aggregate-products"][0].update(record_count=90, share_of_eligible="0.5625")
        rows["source-populations"][0]["repeated"] = 60
        rows["test-coverage"] = []
        for label, count, people in (("recorded", 50, 21), ("missing", 40, 20)):
            rows["aggregate-products"].append(dict(rows["aggregate-products"][0],
                group_value=label, record_count=count, person_count=people,
                repeated=people, share_of_eligible=str(count/160)))
        with tempfile.TemporaryDirectory() as work:
            args = sample(Path(work)/"demo", rows)
            configure(args, rows, policy)
            config = json.loads(args["settings"].read_bytes())
            tables = build._read_inputs(args["archive"], args["input_sha256"], config, Path(work)/"input")
            self.assertTrue(disclosure_review_required(tables))
            tables["aggregate-products"] = tables["aggregate-products"][:1]
            with self.assertRaises(ValueError):
                decision_for(tables, approved=True, input_sha256=args["input_sha256"],
                             profile_sha256=args["config_sha256"])

    def test_unbound_policy_eligible_stage_cannot_be_approved(self):
        from screened.validate import validate
        _, args = self.fixture()
        raw = validate(args["output"].parents[1]/"decoded")
        with self.assertRaises(ValueError):
            decision_for(raw, review_only=True, input_sha256=args["input_sha256"],
                         profile_sha256=args["config_sha256"])
        with self.assertRaises(ValueError):
            decision_for(raw, approved=True, input_sha256=args["input_sha256"],
                         profile_sha256=args["config_sha256"])

    def test_contradictory_instructions_rejected(self):
        _, args = self.fixture()
        site = args["output"]
        build.build(**args, review_only=True)
        meta = json.loads((site/"reader-manifest.json").read_bytes())
        (site/"OPERATING.txt").write_text("Decision approved", encoding="utf-8")
        meta["files"] = package.inventory(site, ("reader-manifest.json",))
        (site/"reader-manifest.json").write_text(package.encode(meta), encoding="utf-8")
        with self.assertRaises(ValueError):
            package.verify_tree(site)

    def test_stripped_manifest_or_relaxed_default_rejected(self):
        _, args = self.fixture()
        site = args["output"]
        build.build(**args, review_only=True)
        meta = json.loads((site/"reader-manifest.json").read_bytes())
        for key in ("decision", "profile_sha256", "release_state"):
            with self.subTest(key=key):
                removed = {k:v for k,v in meta.items() if k != key}
                (site/"reader-manifest.json").write_text(package.encode(removed), encoding="utf-8")
                with self.assertRaises(ValueError):
                    package.verify_tree(site)
        catalog = json.loads((site/"catalogue.json").read_bytes())
        catalog["use"]["default_retrieval"] = "metadata"
        (site/"catalogue.json").write_text(package.encode(catalog), encoding="utf-8")
        meta["files"] = package.inventory(site, ("reader-manifest.json",))
        (site/"reader-manifest.json").write_text(package.encode(meta), encoding="utf-8")
        with self.assertRaises(ValueError):
            package.verify_tree(site)

    def test_contradictory_catalogue_even_after_new_inventory(self):
        _, args = self.fixture()
        site = args["output"]
        build.build(**args, review_only=True)
        meta = json.loads((site/"reader-manifest.json").read_bytes())
        catalog = json.loads((site/"catalogue.json").read_bytes())
        catalog["release_state"] = "approved"
        (site/"catalogue.json").write_text(package.encode(catalog), encoding="utf-8")
        meta["files"] = package.inventory(site, ("reader-manifest.json",))
        (site/"reader-manifest.json").write_text(package.encode(meta), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "decision"):
            package.verify_tree(site)


if __name__ == "__main__":
    unittest.main()
