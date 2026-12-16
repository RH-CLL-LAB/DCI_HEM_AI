"""Re-pinned, invented guides must still tell the truth about their evidence."""
from copy import deepcopy
from pathlib import Path
import json
import tempfile
import unittest

from test_owners import build, build_sample, fictional_rows, package, percentage_rows


def step():
    return dict(heading="Select a record", body="Inspect the Rise field.",
                citations=["field-evidence.csv / Dawn / Rise"],
                links=[dict(label="Field", source="Dawn", field="Rise")])


def study(s):
    return dict(key="sky", title="Sunrise", question="Which source?", steps=[s])


class StudyBindings(unittest.TestCase):
    def test_pinned_legacy_citation_still_requires_exact_destination(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            build_sample(root, fictional_rows())
            config = json.loads((root / "settings.json").read_bytes())
            source = root / "example.zip"
            for idx, cite in enumerate(("Dawn / Rise", "Dusk / Set", "Mist / Tint", "Dawn / Epoch")):
                s = step()
                s["citations"] = ["field-evidence.csv / " + cite]
                config["guides"] = [dict(study(s), answer="Inspect Rise.", decision="Review first.")]
                cfg = root / ("guide-%d.json" % idx)
                package.write(cfg, package.encode(config))
                for review in (False, True):
                    dest = root / ("out-%d-%d" % (idx, review))
                    with self.subTest(case=idx, review=review):
                        args = dict(archive=source, settings=cfg, output=dest,
                                    input_sha256=package.digest(source), config_sha256=package.digest(cfg),
                                    review_only=review)
                        if idx:
                            with self.assertRaisesRegex(ValueError, "citation"):
                                build.build(**args)
                            self.assertFalse(dest.exists())
                        else:
                            pin = build.build(**args)
                            self.assertTrue(package.verify_tree(dest, pin=pin)["review_only"])

    def test_evidence_tokens_bind_same_size_replacements(self):
        data = fictional_rows()
        links = step()["links"]
        draft = dict(id="first", tab="Source", heading="Compare", kind="evidence",
                     template="Rows with a result: {count}.", links=links)
        specs = dict(count=dict(product="field-evidence", key=dict(source_name="Dawn", column_name="Rise"),
                                column="n_available"))
        derived = build.compile_step(data, draft, specs)
        self.assertEqual(derived["body"], "Rows with a result: 1,920.")
        config = dict(profile=dict(release="Demo", revision="test", threshold=12, title="Example"),
                      guides=[dict(study(derived), disease="Example")])
        build._editorial(data, config)
        for field, change in (
            ("denominator", "people"), ("column", "n_missing"), ("release", "withheld"),
            ("direction", "left"), ("owner", {"source": "Dusk", "field": "Set"}),
            ("key", dict(source_name="Dusk", column_name="Set")), ("slot", "other"),
        ):
            other = deepcopy(config)
            other["guides"][0]["steps"][0]["claims"][0][field] = change
            with self.subTest(field=field), self.assertRaises(ValueError):
                build._editorial(data, other)
        for name, value in (("body", "Rows with a result: 1,820."), ("citations", ["Another record"]),
                            ("claims", []), ("kind", "proposal")):
            other = deepcopy(config)
            other["guides"][0]["steps"][0][name] = value
            with self.subTest(name=name), self.assertRaises(ValueError):
                build._editorial(data, other)
        data["field-evidence"][0]["availability_privacy_status"] = "withheld_small_complementary_cells"
        with self.assertRaises(ValueError):
            build._editorial(data, config)

    def test_directional_denominator_and_measurement_owner(self):
        data = percentage_rows({"Dawn": 1920, "Dusk": 1920}, {"Dawn": 960, "Dusk": 480}, 240)
        draft = dict(id="second", tab="Pair", heading="Compare", kind="evidence",
                     template="In the morning {amount}.", links=[dict(pair="sky", label="Sky")])
        spec = dict(product="relationship-coverage", key=dict(pair="sky"), column="coverage_left")
        rendered = build.compile_step(data, draft, {"amount": spec})
        self.assertEqual(rendered["body"], "In the morning 25.00%.")
        self.assertEqual(rendered["claims"][0]["direction"], "left")
        self.assertIn("people_left", rendered["claims"][0]["denominator"])
        draft["links"] = [dict(descriptor="X01", label="Star"), dict(source="Dusk", field="Set", label="Field")]
        product = dict(product="aggregate-products", key=dict(id="Dawn", descriptor="X01", group_value="availability"),
                       column="person_count")
        with self.assertRaises(ValueError):
            build.compile_step(data, draft, {"amount": product})
        draft["links"][1] = step()["links"][0]
        rendered = build.compile_step(data, draft, {"amount": product})
        self.assertEqual(rendered["body"], "In the morning 40.")
        self.assertIn("Dawn", str(rendered["claims"][0]["owner"]))


if __name__ == "__main__":
    unittest.main()
