"""One fictional descriptor may have different breakdowns in different sources."""
import html
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import parse_qsl, urlencode
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from screened import build, package
from screened.validate import SCHEMAS
from test_validate import IDENTITY, make_site


FIELDS = {"Dawn": "Rise", "Dusk": "Set"}
CLASSES = {"Dawn": "matched", "Dusk": "outside_local_group"}
# Independent expectations by exact source and code, including absent breakdowns.
BREAKDOWNS = {
    "Dawn": {"X01": "frequency", "X02": "scope", "X03": "",
             **{f"X{i:02}": "year" for i in range(4, 25)}},
    "Dusk": {"X01": "year", "X02": "", "X03": "scope",
             **{f"X{i:02}": "frequency" for i in range(4, 25)}},
}


def fictional_rows():
    rows = {stem: [] for stem in SCHEMAS}

    def add(stem, **row):
        names = SCHEMAS[stem].split()
        if "contract" in names:
            row["contract"] = "atlas-return-v1"
        if "run_id" in names:
            row.update(IDENTITY)
        rows[stem].append(row)

    for code in BREAKDOWNS["Dawn"]:
        add("npu_display_dictionary", code=code, label="Star " + code, system="Fiction")
    add("npu_dictionary_summary", metric="dictionary_codes", label="Definitions", value=24)
    for src, field in FIELDS.items():
        rid, local = src + "-sky", CLASSES[src]
        date = "Epoch" if src == "Dawn" else ""
        common = dict(source_name=src, source_id=src, resource_id=rid, assigned_resource_id=rid,
                      dictionary_version="evidence-dictionary-v1", n_rows=1920, table=src, schema="sky",
                      date_column=date,
                      key_status="direct_whole_source_aggregate_counts_only", load_status="ok",
                      source_status="profiled", resource_label=src, domain="Fiction")
        add("source-evidence", **common, n_cols=3 if date else 2, counted_rows=1920,
            year_evidence="no_usable_bins" if date else "inapplicable",
            count_rule="stored_rows_once_per_inventory")
        add("resource-guide", id=rid, label=src, sources=src, domain="Fiction")
        add("field-evidence", **common, column_name=field, display_name=field,
            measurement_basis="source_records", denominator="stored_source_rows_including_repeats",
            permitted_join="none_from_metadata_alone", stored_unit_status="unverified",
            availability_privacy_status="screened_counts", value_privacy_status="no_release_in_dictionary",
            n_available=1920, n_missing=0, pct_available=100, pct_missing=0)
        add("source-populations", table_name=src, route="direct", denominator="whole_source",
            records=1920, eligible=1920, excluded=0, people=960, repeated=960)
        add("atlas_temporal_coverage", table_name=src, n_rows=1920, date_column=date,
            date_privacy_status="withheld_exact_clinical_bounds")
        add("measurement-operations", table_name=src, dimension="laboratory", value_column=field,
            priority="standard", key_route="direct", status="published", denominator="whole_source",
            eligible_records=1920, excluded_records=0, distinct_people=960, coverage_pct=100)
        add("collection-outcomes", id=src, source=src, field=field, module="availability",
            previous="existing", comparison="additional", review="units_unverified", state="complete",
            denominator="whole_source", unit_decision="unverified", basis="syntactic_result_check",
            screen="screened" if src == "Dawn" else "partial")
        sibling = field + "Alternate"
        rows["field-evidence"].append(dict(rows["field-evidence"][-1], column_name=sibling, display_name=sibling))
        rows["measurement-operations"].append(dict(rows["measurement-operations"][-1],
            value_column=sibling, status="withheld_privacy" if date else "unavailable"))
        rows["collection-outcomes"].append(dict(rows["collection-outcomes"][-1], id=sibling, field=sibling,
            state="complete" if date else "unavailable", screen="withheld_sibling" if date else "unavailable"))
        if date:
            rows["field-evidence"].append(dict(rows["field-evidence"][-1], column_name=date, display_name=date))
            for module in ("annual", "candidate_year"):
                add("collection-outcomes", id=module, source=src, field=date, module=module, previous="additional",
                    comparison="additional", review="diagnostic_only" if module=="candidate_year" else "timing_unconfirmed",
                    state="complete", denominator="whole_source", unit_decision="not_applicable",
                    basis="descriptive_date_only", screen="screened" if module=="candidate_year" else "withheld")
            add("aggregate-products", id="candidate_year", descriptor="all", group_value="2041", person_count=960,
                record_count=1920, repeated=960, scope="whole_source", share_of_eligible="1",
                basis="candidate_year_only", terminology="not_applicable", local_group="not_applicable",
                unit_status="no_unit_inference")
        for code, metric in BREAKDOWNS[src].items():
            add("aggregate-products", id=src, descriptor=code, group_value="availability",
                person_count=40, record_count=80, repeated=40, scope="whole_source",
                share_of_eligible="0.041667", basis="source_records_and_distinct_people",
                terminology="matched", local_group=local, unit_status="no_unit_inference")
            if metric:
                add("test-coverage", table_name=src, value_column=field, descriptor=code,
                    specimen="unavailable", result_type="unrecognised", test_name="missing",
                    observed_unit="unavailable", metric=metric, record_count=80, person_count=40,
                    group_value={"frequency":"2_to_4", "year":"2040", "scope":"observed_category"}[metric],
                    terminology_status="matched", local_group_status=local, unit_status="unresolved")
    return rows


def percentage_rows(records, people, shared):
    """Scale the fictional totals only. Never expand them to individual rows."""
    rows = fictional_rows()
    for r in rows["source-evidence"]:
        r["n_rows"] = r["counted_rows"] = records[r["source_name"]]
    for r in rows["field-evidence"]:
        r["n_rows"] = r["n_available"] = records[r["source_name"]]
    for r in rows["atlas_temporal_coverage"]:
        r["n_rows"] = records[r["table_name"]]
    for r in rows["source-populations"]:
        src = r["table_name"]
        r.update(records=records[src], eligible=records[src], people=people[src], repeated=people[src])
    for r in rows["measurement-operations"]:
        src = r["table_name"]
        r.update(eligible_records=records[src], distinct_people=people[src])
    for r in rows["aggregate-products"]:
        if r["id"] == "candidate_year":
            r.update(record_count=records["Dawn"], person_count=people["Dawn"], repeated=people["Dawn"])
        else:
            if r["descriptor"] == "X03" and r["id"] == "Dawn":
                r.update(record_count=5, person_count=5, repeated=0)
            r["share_of_eligible"] = format(r["record_count"] / records[r["id"]], ".12f")
    link = dict(id="sky", left="Dawn-sky", right="Dusk-sky", route_status="reviewed_same_database")
    rows["resource-pairs"].append(link)
    rows["relationship-evidence"].append(dict(**link, **IDENTITY, permitted_use="reviewed_aggregate_check_only",
                                              person_join_authorized="FALSE"))
    left, right = people["Dawn"], people["Dusk"]
    rows["relationship-coverage"].append(dict(**IDENTITY, contract="atlas-return-v1", pair="sky",
        left=link["left"], right=link["right"], status="published", cardinality="many_to_many",
        people_left=left, people_right=right, shared=shared, only_left=left-shared, only_right=right-shared,
        coverage_left=shared/left, coverage_right=shared/right, time_scope="all_time_no_clinical_window",
        study_join_authorised="FALSE"))
    return rows


def build_sample(base, rows):
    source, archive, settings, site = (base / x for x in ("sample", "example.zip", "settings.json", "reader"))
    vocabulary = make_site(source, rows)
    with ZipFile(archive, "x") as z:
        for path in sorted(source.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(source).as_posix())
    config = dict(version=1, **IDENTITY,
                  profile=dict(title="Fictional sky", release="Synthetic", revision="demo", threshold=12),
                  guides=[dict(key="sky", title="Example", question="When?",
                               steps=[dict(heading="Check time", body="Review the time evidence.",
                                           citations=["Fictional calendar"], links=[
                                               dict(label="Morning", source="Dawn", field="Epoch"),
                                               dict(label="Evening", source="Dusk")])])],
                  vocabulary={k: sorted(v) for k,v in vocabulary.items()})
    package.write(settings, package.encode(config))
    build.build(archive, settings, site, input_sha256=package.digest(archive), config_sha256=package.digest(settings))
    return site


def browser(site, route, *, query=""):
    with tempfile.TemporaryDirectory(dir=site.parent) as profile:
        command = [os.environ["READER_TEST_CHROME"], "--headless=new", "--no-first-run",
                   "--no-default-browser-check", "--disable-sync", "--disable-background-networking",
                   "--disable-component-update", "--host-resolver-rules=MAP * ~NOTFOUND", "--no-proxy-server",
                   "--disable-gpu", "--user-data-dir=" + profile, "--virtual-time-budget=3000", "--dump-dom",
                   (site / "explore.html").as_uri() + ("?" + query if query else "") + "#" + route]
        result = subprocess.run(command, capture_output=True, timeout=40, check=True,
                                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    return result.stdout.decode("utf-8")


def result_links(site, **query):
    results = browser(site, "tests?" + urlencode(query)).split('id="results">', 1)[1]
    return [html.unescape(s) for s in re.findall(r'href="#(test\?[^"]+)"', results)]


def decision(site):
    script = (site / "reader-index.js").read_text(encoding="utf-8")
    return json.loads(script.removeprefix("window.evidenceIndex=").removesuffix(";\n"))["decision"]["decision_sha256"]


class OwnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.site = build_sample(Path(scratch.name), fictional_rows())

    def test_owner_identity_index(self):
        def part(name):
            script = (self.site / "parts" / (name + ".js")).read_text(encoding="utf-8")
            return json.loads(script.removeprefix("window.evidencePart(").removesuffix(");\n"))[2]

        script = (self.site / "reader-index.js").read_text(encoding="utf-8")
        index = json.loads(script.removeprefix("window.evidenceIndex=").removesuffix(";\n"))
        jobs = part("job-list")
        sets = part("owner-sets")
        self.assertEqual(len({json.dumps(s) for s in sets}),len(sets))
        actual = []
        for name in index["tests"]:
            for code, _, _, key, _, _ in part(name):
                self.assertIn(key,range(len(sets)))
                ids, classes, metrics = sets[key]
                for i, group, metric in zip(ids, classes, metrics, strict=True):
                    actual.append((jobs[i]["source"], jobs[i]["field"], code,
                                   index["testClasses"][group], index["testMetrics"][metric]))
        expected = [(s, FIELDS[s], code, CLASSES[s], metric)
                    for s, codes in BREAKDOWNS.items() for code, metric in codes.items()]
        self.assertCountEqual(actual, expected)

    @unittest.skipUnless(os.environ.get("READER_TEST_CHROME"), "Set READER_TEST_CHROME for synthetic browser checks")
    def test_percentage_boundaries(self):
        # A nonzero share of five out of fifty million rounds to 0.0000%.
        # The two overlap directions round to opposite misleading endpoints.
        with tempfile.TemporaryDirectory() as tmp:
            rows = percentage_rows({"Dawn":50_000_000, "Dusk":10_000_000_000},
                                   {"Dawn":125_005, "Dusk":5_000_000_000}, 125_000)
            site = build_sample(Path(tmp), rows)
            fresh, = result_links(site, q="X03", source="Dawn")
            dom = browser(site, fresh)
            first = dom.split('data-owner="selected"',1)[1].split('</section>',1)[0]
            self.assertIn("Positive, below display precision", first)
            self.assertNotIn(">0%</td>", first)
            pair = browser(site, "links?pair=sky")
            self.assertIn("125,000 of 125,005 people · <b>Below 100%, difference below display precision</b>", pair)
            self.assertIn("125,000 of 5,000,000,000 people · <b>Positive, below display precision</b>", pair)
            self.assertNotIn("<progress", pair)
        # An exact endpoint and an ordinary value keep their usual formatting.
        with tempfile.TemporaryDirectory() as tmp:
            rows = percentage_rows({"Dawn":1920, "Dusk":3840}, {"Dawn":960, "Dusk":1920}, 960)
            site = build_sample(Path(tmp), rows)
            pair = browser(site, "links?pair=sky")
            self.assertIn("<b>100.00%</b>", pair)
            self.assertIn("<b>50.00%</b>", pair)
            self.assertEqual(pair.count("<progress"), 2)

    @unittest.skipUnless(os.environ.get("READER_TEST_CHROME"), "Set READER_TEST_CHROME for synthetic browser checks")
    def test_both_directions_in_browser(self):
        stamp = decision(self.site)

        def arguments(**query):
            return [dict(parse_qsl(s.split("?", 1)[1], keep_blank_values=True)) for s in result_links(self.site, **query)]

        for src, codes in BREAKDOWNS.items():
            for metric in ("frequency", "scope", "year"):
                with self.subTest(source=src, metric=metric):
                    expected = [dict(code=code, source=src, field=FIELDS[src], metric=metric, decision=stamp)
                                for code,value in codes.items() if value == metric]
                    actual = []
                    for start in range(0, len(expected), 20):
                        actual.extend(arguments(source=src, metric=metric, start=start))
                    self.assertEqual(actual, expected)
            self.assertEqual(arguments(source=src, local=CLASSES["Dawn" if src=="Dusk" else "Dusk"]), [])
        self.assertEqual(arguments(source="Dawn", metric="year", q="X01"), [])
        self.assertEqual(arguments(source="Dusk", metric="frequency", q="X01"), [])
        self.assertEqual(arguments(source="Dawn", field="Set"), [])
        self.assertEqual(arguments(source="Dawn", field="RiseAlternate"), [])
        self.assertEqual(arguments(source="Dusk", q="X02"),
                         [dict(source="Dusk", field="Set", code="X02", metric="", decision=stamp)])
        fresh, = result_links(self.site, q="X01", source="Dusk", metric="year")
        selected = browser(self.site, fresh)
        self.assertIn('data-ready="test"', selected)
        first = selected.split('data-owner="',1)[1].split('</section>',1)[0]
        self.assertIn('selected" data-code="X01" data-source="Dusk" data-field="Set" data-metric="year"', first)
        self.assertIn("Independent breakdown · year", first)
        self.assertNotIn("Independent breakdown · frequency", first)
        wrong = browser(self.site, fresh.replace("metric=year", "metric=frequency"))
        self.assertIn('data-ready="error"', wrong)
        old = browser(self.site, "test?code=X01&source=Dusk&field=Set&metric=year")
        self.assertIn('data-ready="error"', old)

    @unittest.skipUnless(os.environ.get("READER_TEST_CHROME"), "Set READER_TEST_CHROME for synthetic browser checks")
    def test_release_states_and_fields(self):
        for check, message, released in (
            ("Dawn", "Groups are released for this result field", True),
            ("Dusk", "Only some groups are released", True),
            ("RiseAlternate", "Keep sibling results separate", False),
            ("SetAlternate", "An unavailable result is not a zero", False),
        ):
            dom = browser(self.site, "check?id=" + check)
            self.assertIn('data-ready="check"', dom)
            self.assertIn(message, dom)
            self.assertEqual("Inspect released descriptors" in dom, released)
        dom = browser(self.site, "source?source=Dusk")
        self.assertIn('href="#find?source=Dusk&amp;kind=Field">All fields', dom)
        results = browser(self.site, "find?source=Dusk&kind=Field").split('id="results">', 1)[1]
        self.assertEqual(results.count('href="#field?source=Dusk&amp;field='), 2)
        self.assertNotIn('href="#source?', results)
        self.assertNotIn('href="#test?', results)

    @unittest.skipUnless(os.environ.get("READER_TEST_CHROME"), "Set READER_TEST_CHROME for synthetic browser checks")
    def test_date_layers_agree(self):
        def summary(dom, source):
            return dom.split('data-time-source="' + source + '">', 1)[1].split('</dl>', 1)[0]

        directory = browser(self.site, "time")
        detail = browser(self.site, "time?source=Dawn")
        study = browser(self.site, "studies?study=sky&done=1")
        layers = summary(directory, "Dawn")
        self.assertEqual(layers, summary(detail, "Dawn"))
        self.assertEqual(layers, summary(study, "Dawn"))
        self.assertIn('data-time-layer="primary" data-status="no_usable_bins"', layers)
        self.assertIn('data-time-layer="annual" data-status="withheld"', layers)
        self.assertIn('data-time-layer="candidate_year" data-status="screened"', layers)
        self.assertIn("Day and month order unresolved", layers)
        self.assertIn("No usable years released", detail)
        self.assertIn('href="#time?source=Dawn"', study)
        no_date = browser(self.site, "time?source=Dusk")
        self.assertEqual(summary(directory, "Dusk"), summary(no_date, "Dusk"))
        self.assertIn("No date selected", no_date)
        self.assertNotIn("No usable years released", no_date)


if __name__ == "__main__":
    unittest.main()
