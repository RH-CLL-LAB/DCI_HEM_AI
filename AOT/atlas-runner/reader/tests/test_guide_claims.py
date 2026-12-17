"""Re-pinned, invented guides must still tell the truth about their evidence."""
from copy import deepcopy
from pathlib import Path
import json
import tempfile
import unittest

from test_owners import build, build_sample, fictional_rows, package, percentage_rows
from test_validate import _fixtures


def step():
    return dict(heading="Select a record", body="Inspect the Rise field.",
                citations=["field-evidence.csv / Dawn / Rise"],
                links=[dict(label="Field", source="Dawn", field="Rise")])


def study(s):
    return dict(key="sky", title="Sunrise", question="Which source?", steps=[s])


def draft(*slots):
    return dict(id="first", tab="Source", heading="Compare", kind="evidence",
                slots=list(slots), editorial="Review the source.", links=step()["links"])


def available():
    return dict(product="field-evidence", key=dict(source_name="Dawn", column_name="Rise"),
                column="n_available")


class StudyBindings(unittest.TestCase):
    def test_inserting_a_record_count_into_a_people_claim_is_forbidden(self):
        data = fictional_rows()
        self.assertEqual(data["source-populations"][0]["people"], 960)
        self.assertEqual(data["field-evidence"][0]["n_available"], 1920)
        old = dict(id="first", tab="Source", heading="Availability", kind="evidence",
                   template="Dawn.Rise has {count} distinct people.", links=step()["links"])
        with self.assertRaisesRegex(ValueError, "study templates"):
            build.compile_step(data, old, {"count": available()})

    def test_literal_alone_cannot_receive_an_evidence_badge(self):
        old = dict(id="first", tab="Source", heading="Availability", kind="evidence",
                   template="Dawn.Rise has 1,920 distinct people.", links=step()["links"])
        with self.assertRaisesRegex(ValueError, "study templates"):
            build.compile_step(fictional_rows(), old, {})
        with self.assertRaisesRegex(ValueError, "study facts"):
            build.compile_step(fictional_rows(), draft(), {})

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
        derived = build.compile_step(data, draft("count"), dict(count=available()))
        self.assertEqual(derived["body"], "Dawn.Rise is available in 1,920 of 1,920 stored records, including repeats.")
        config = dict(profile=dict(release="Demo", revision="test", threshold=12, title="Example"),
                      guides=[dict(study(derived), schema=2, disease="Example")])
        build._editorial(data, config)
        for field, change in (
            ("denominator", "people"), ("column", "n_missing"), ("release", "withheld"),
            ("direction", "left"), ("owner", {"source": "Dusk", "field": "Set"}),
            ("key", dict(source_name="Dusk", column_name="Set")), ("slot", "other"),
            ("eligible", "960"), ("value", "1820"), ("grain", "people"),
            ("population", "linked_only"), ("time_scope", "baseline"),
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
        item = dict(draft("amount"), links=[dict(pair="sky", label="Sky")])
        spec = dict(product="relationship-coverage", key=dict(pair="sky"), column="coverage_left")
        rendered = build.compile_step(data, item, {"amount": spec})
        self.assertEqual(rendered["body"], "Across all time, 25.00% of 960 distinct people in Dawn-sky also appear in Dusk-sky.")
        self.assertEqual(rendered["claims"][0]["direction"], "left")
        self.assertIn("people_left", rendered["claims"][0]["denominator"])
        reverse = build.compile_step(data, item, {"amount":dict(spec, column="coverage_right")})
        self.assertEqual(reverse["body"], "Across all time, 50.00% of 480 distinct people in Dusk-sky also appear in Dawn-sky.")
        for field in ("direction", "denominator", "eligible", "column"):
            altered = deepcopy(rendered)
            altered["claims"][0][field] = reverse["claims"][0][field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                build._check_step(data, altered, True)
        item["links"] = [dict(descriptor="X01", label="Star"), dict(source="Dusk", field="Set", label="Field")]
        product = dict(product="aggregate-products", key=dict(id="Dawn", descriptor="X01", group_value="availability"),
                       column="person_count")
        with self.assertRaises(ValueError):
            build.compile_step(data, item, {"amount": product})
        item["links"][1] = step()["links"][0]
        rendered = build.compile_step(data, item, {"amount": product})
        self.assertEqual(rendered["body"], "Dawn.Rise · X01 · whole source. Descriptor present for 40 of 960 distinct people.")
        self.assertIn("Dawn", str(rendered["claims"][0]["owner"]))
        item["links"][0]["descriptor"] = "X02"
        with self.assertRaises(ValueError):
            build.compile_step(data, item, {"amount": product})

    def test_schema_is_independent_of_disease_and_cannot_downgrade(self):
        data = fictional_rows()
        guide = study(build.compile_step(data, draft("total"), dict(total=available())))
        profile = dict(release="Demo", revision="test", threshold=12, title="Example")
        for disease in ({}, {"disease": "Example"}):
            build._editorial(data, dict(profile=profile, guides=[dict(guide, schema=2, **disease)]))
            for schema in ({}, {"schema": 1}, {"schema": 2.0}, {"schema": True}):
                with self.subTest(schema=schema, disease=disease), self.assertRaises(ValueError):
                    build._editorial(data, dict(profile=profile, guides=[dict(guide, **schema, **disease)]))
        with self.assertRaises(ValueError):
            build._editorial(data, dict(profile=profile, guides=[dict(study(step()), schema=2)]))

    def test_category_denominator_counts_only_recognised_people(self):
        data = _fixtures()
        row = data["registry_field_summaries"][0]
        row.update(n_valid=60, n_missing=20, n_unrecognised=0, publication_status="published",
                   summary_status="published", data_status="usable_values",
                   category_counts_json='[{"code":"amber","n":15},{"code":"green","n":45}]')
        item = dict(draft("shade"), links=[dict(source="oak", field="Flag", label="Mark")])
        spec = dict(product="registry_field_summaries", key=dict(table_name="oak", source_column="Flag"),
                    column="category_counts_json", category="amber")
        displayed = build.compile_step(data, item, {"shade": spec})
        self.assertEqual(displayed["body"], "oak.Flag · category amber. 15 of 60 distinct people with a recognised value.")
        self.assertIn("n_valid", displayed["citations"][0])
        for wrong in (dict(spec, category="other"), dict(spec, column="denominator_n"), dict(spec, grain="records")):
            with self.subTest(selector=wrong), self.assertRaises(ValueError):
                build.compile_step(data, item, {"shade": wrong})
        row["publication_status"] = "withheld_privacy"
        with self.assertRaises(ValueError):
            build.compile_step(data, item, {"shade": spec})

    def test_evidence_requires_unique_ordered_facts_and_separate_interpretation(self):
        data = fictional_rows()
        selectors = dict(count=available())
        item = draft("count")
        for invalid in (dict(item, slots=["count", "count"]), dict(item, slots=["other"]),
                        dict(item, heading="1,920 people"), dict(item, editorial="1,920 people"),
                        dict(item, kind="proposal"), dict(item, body="Counted people")):
            with self.subTest(step=invalid), self.assertRaises(ValueError):
                build.compile_step(data, invalid, selectors)
        proposal = build.compile_step(data, dict(draft(), kind="proposal"), {})
        self.assertFalse(proposal["claims"] or proposal["body"] or proposal["citations"])
        self.assertEqual(proposal["editorial"], "Review the source.")
        with self.assertRaises(ValueError):
            build._check_step(data, dict(proposal, kind="evidence"), True)

    def test_measurement_distinguishes_people_records_and_linked_subsets(self):
        data = fictional_rows()
        data["source-populations"][0].update(denominator="linked_only", eligible=1800, excluded=120, people=900)
        data["collection-outcomes"][0]["denominator"] = "linked_only"
        row = next(r for r in data["aggregate-products"] if r["id"] == "Dawn")
        row["scope"] = "linked_only"
        item = draft("records", "people")
        item["links"].append(dict(descriptor="X01", label="Star"))
        spec = dict(product="aggregate-products", key=dict(id="Dawn", descriptor="X01", group_value="availability"))
        selectors = dict(people=dict(spec, column="person_count"), records=dict(spec, column="record_count"))
        compiled = build.compile_step(data, item, selectors)
        self.assertEqual(compiled["body"].splitlines(), [
            "Dawn.Rise · X01 · linked subset only. Descriptor present for 80 of 1,800 eligible records.",
            "Dawn.Rise · X01 · linked subset only. Descriptor present for 40 of 900 distinct people."])
        self.assertIn("record_count", compiled["citations"][0])
        self.assertIn("person_count", compiled["citations"][1])
        data["source-populations"][0]["denominator"] = "whole_source"
        with self.assertRaises(ValueError):
            build.compile_step(data, item, selectors)


if __name__ == "__main__":
    unittest.main()
