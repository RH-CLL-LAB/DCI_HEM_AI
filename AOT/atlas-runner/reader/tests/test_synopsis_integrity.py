"""Fictional synopsis conflicts and positive controls across release and lookup paths."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from test_build import build, package, sample
from test_contract import Lookup, VERSION, approved, key_for, load
from test_coverage_integrity import STATUS, REGIONS, labels
from test_failed_coverage import empty
from test_interop import coverage
from test_recording_limits import ACCEPT, CONFLICT, build_decision, visible_year


def example(kind):
    if kind == 'years':
        rows = coverage([80, 80])
        rows['source-evidence'][0].update(years_released='2012, 2013', year_evidence='released_years')
    elif kind == 'regions':
        rows = coverage([80, 80], region=True)
        for record, label in zip(rows[REGIONS], ['Pine', 'Elm']):
            record['region_name'] = label
        rows['source-evidence'][0].update(regions_released='2 labels covering 160 records',
                                          region_evidence='display_matches_rows')
    elif kind == 'quality':
        rows = coverage([80, 80], quality=160)
        rows['source-evidence'][0]['parse_result'] = 'valid 160'
    elif kind == 'failure':
        rows = empty('query_failed', 'failed')
    else:
        rows = coverage([])
        rows[STATUS][0]['release_status'] = 'withheld_privacy'
        rows['source-evidence'][0]['year_evidence'] = 'withheld_privacy'
    return rows


class SynopsisIntegrity(unittest.TestCase):
    def test_only_complete_same_rule_partitions_constrain_visible_years(self):
        matching = visible_year('2012')
        subset = deepcopy(matching)
        first = subset['aggregate-products'][-1]
        first.update(record_count=80, person_count=40, repeated=40, share_of_eligible='0.5')
        subset['aggregate-products'].append(dict(first, group_value='2013'))
        incomplete = deepcopy(subset)
        incomplete['aggregate-products'].pop()
        withheld = visible_year('2014')
        withheld['collection-outcomes'][-1]['screen'] = 'withheld'
        withheld['aggregate-products'].pop()
        for label, rows, expected in [
                ('matching', matching, ACCEPT), ('proper subset', subset, ACCEPT),
                ('withheld annual', withheld, ACCEPT),
                ('incomplete annual', incomplete, (('reject', 'Incomplete record partition'),) * 2),
                ('unsupported', visible_year('2014'), CONFLICT)]:
            for review, result in zip((False, True), expected):
                with self.subTest(case=label, review=review):
                    self.assertEqual(build_decision(rows, review), result)
        valid = load(subset)
        table = 'source-evidence'
        key = key_for(table, valid[table][0])
        self.assertEqual(approved(valid).resolve(table, key, 'years_released', **VERSION)['value'], '2012')
        invalid = deepcopy(valid)
        invalid[table][0]['years_released'] = '2014'
        invalid['atlas_temporal_coverage_years'][0]['year'] = '2014'
        self.assertEqual(Lookup(invalid).resolve(table, key, 'years_released', **VERSION)['decision'], 'abstain')
        with self.assertRaisesRegex(ValueError, 'annual'):
            approved(invalid).resolve(table, key, 'years_released', **VERSION)
        incomplete = deepcopy(valid)
        incomplete['aggregate-products'].pop()
        with self.assertRaisesRegex(ValueError, 'Incomplete annual record partition'):
            approved(incomplete).resolve(table, key, 'years_released', **VERSION)

    def check_build(self, rows, valid):
        for review_only in (False, True):
            with self.subTest(review_only=review_only), tempfile.TemporaryDirectory() as work:
                args = sample(Path(work) / 'data', rows)
                if valid:
                    pin = build.build(**args, review_only=review_only)
                    self.assertTrue(package.verify_tree(args['output'], pin=pin)['review_only'])
                else:
                    with self.assertRaisesRegex(ValueError, 'summary'):
                        build.build(**args, review_only=review_only)
                    self.assertFalse(args['output'].exists())

    def test_selected_summary_and_freshly_pinned_conflicts(self):
        for kind, conflicts in [
            ('years', [dict(years_released='2048'), dict(year_evidence='query_failed')]),
            ('regions', [dict(regions_released='3 labels covering 800 records')]),
            ('quality', [dict(parse_result='valid 80, missing 80')]),
            ('failure', [dict(years_released='2048')]),
            ('withheld', [dict(years_released='2048', year_evidence='released_years')]),
        ]:
            with self.subTest(kind=kind):
                clean = example(kind)
                self.check_build(clean, True)
                good = load(clean)
                table = 'source-evidence'
                owner = good[table][0]
                key = key_for(table, owner)
                for conflict in conflicts:
                    with self.subTest(conflict=conflict):
                        column = next(iter(conflict))
                        self.assertEqual(Lookup(good).resolve(table, key, column, **VERSION)['decision'], 'abstain')
                        result = approved(good).resolve(table, key, column, **VERSION)
                        if owner[column]:
                            self.assertEqual(result['value'], owner[column])
                        else:
                            self.assertEqual(result['decision'], 'abstain')
                        bad = deepcopy(clean)
                        bad[table][0].update(conflict)
                        self.check_build(bad, False)
                        tampered = deepcopy(good)
                        tampered[table][0].update(conflict)
                        self.assertEqual(Lookup(tampered).resolve(table, key, column, **VERSION)['decision'], 'abstain')
                        with self.assertRaisesRegex(ValueError, 'summary'):
                            approved(tampered).resolve(table, key, column, **VERSION)

    def test_partial_status_empty_and_independent_quality(self):
        rows = labels(2)
        source = rows['source-evidence'][0]
        source.update(year_evidence='labels_only_counts_withheld', years_released='2000, 2001')
        load(rows)
        source['year_evidence'] = 'released_years'
        with self.assertRaisesRegex(ValueError, 'summary'):
            load(rows)
        for state in ('published', 'budget_skipped'):
            rows = coverage([]) if state == 'published' else empty(state)
            source = rows['source-evidence'][0]
            source['year_evidence'] = 'check_complete_no_usable_bins' if state == 'published' else state
            load(rows)
            source['parse_result'] = 'valid 160'
            with self.assertRaisesRegex(ValueError, 'summary'):
                load(rows)

    def test_labels_only_region_does_not_authorise_count(self):
        rows = labels(1, region=True)
        rows[REGIONS][0]['region_name'] = 'East'
        src = rows['source-evidence'][0]
        src.update(region_evidence='labels_only', regions_released='1 labels without complete counts')
        load(rows)
        src['regions_released'] = '1 labels covering 160 records'
        with self.assertRaisesRegex(ValueError, 'summary'):
            load(rows)


if __name__ == '__main__':
    unittest.main()
