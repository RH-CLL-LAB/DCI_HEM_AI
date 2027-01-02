"""Entirely fictional parity cases for the Python offline evidence writer."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import output_evidence
import public_privacy


class PrivacyParity(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        (self.root / 'config').mkdir()
        (self.root / 'config/public-measurement-policy.csv').write_text('table_name,column_name\nSky,signal\n')
        context = patch.object(public_privacy, 'build_metadata_context',
                               return_value={'pairs': {('Sky', 'signal'), ('Moss', 'signal')}, 'schemas': []})
        context.start()
        self.addCleanup(context.stop)
        limits = patch.dict(os.environ, {'DALYCARE_MIN_CELL_COUNT': '5'})
        limits.start()
        self.addCleanup(limits.stop)
        rows = [dict(table_name=name, column_name='signal', is_sensitive=False) for name in ('Sky', 'Moss')]
        self.payload = {
            'sources': [dict(table_name=row['table_name'], n_rows=30) for row in rows],
            'column_rows': [dict(row, n_missing=10, n_distinct_capped=6) for row in rows],
            'column_profile_rows': [dict(row, profile_kind='numeric', n_rows=30, n_available=20,
                                         n_missing=10, n_distinct_capped=6, mean=10) for row in rows],
            'panels': {'signals': [dict(table_name=row['table_name'], feature='signal', n_rows=30,
                                         n_available=20, n_missing=10, record_count=20) for row in rows]},
        }

    def screen(self):
        result = public_privacy.sanitize_public_payload(self.payload, project_root=self.root)
        self.assertEqual(public_privacy.audit_public_payload(result, project_root=self.root), [])
        return result

    def test_exact_decimal_threshold_in_every_entry_point(self):
        os.environ.pop('DALYCARE_MIN_CELL_COUNT')
        self.assertEqual(public_privacy.effective_threshold(), 5)
        self.assertEqual(self.screen()['privacy_metadata']['minimum_cell_count'], 5)
        for value, expected in [('1', 5), ('4.9', 5), ('0005.000', 5),
                                ('5.0000000000000001', 6), ('10.0000000000000001', 11),
                                ('5.' + '0' * 125 + '1', 6), ('2147483647.01', 2147483648)]:
            with self.subTest(value=value):
                os.environ['DALYCARE_MIN_CELL_COUNT'] = value
                self.assertEqual(public_privacy.effective_threshold(), expected)
                self.assertEqual(self.screen()['privacy_metadata']['minimum_cell_count'], expected)
                os.environ['DALYCARE_MIN_CELL_COUNT'] = '5'
                self.assertEqual(public_privacy.effective_threshold(min_cell_count=value), expected)
                self.assertEqual(public_privacy.effective_threshold(context={'minimum_cell_count': value}), expected)
                for payload in ({'privacy_metadata': {'minimum_cell_count': value}},
                                {'run_summary': [{'metric': 'min_cell_count', 'value': value}]}):
                    self.assertEqual(public_privacy.effective_threshold(payload), expected)
                    result = public_privacy.sanitize_public_payload(payload, project_root=self.root)
                    self.assertEqual(result['privacy_metadata']['minimum_cell_count'], expected)

    def test_invalid_claims_never_fall_back_to_a_weaker_threshold(self):
        def rejects(payload, **options):
            for fn in (public_privacy.effective_threshold, public_privacy.sanitize_public_payload,
                       public_privacy.audit_public_payload):
                with self.assertRaisesRegex(ValueError, '^Invalid explicit privacy threshold$'):
                    fn(payload, **options)

        invalid = ('', '0', '0.999999999999999999', '-5', '+5', '.5', '5.', '5e0', '0x05',
                   ' 5', '5 ', '5\n', '５', '1_0', '5.' + '0' * 127, '2147483648',
                   'NaN', 'Inf', 'malformed', True, None, [], {}, 0, -1, float('nan'), float('inf'))
        for value in invalid:
            with self.subTest(value=value):
                if isinstance(value, str):
                    with patch.dict(os.environ, {'DALYCARE_MIN_CELL_COUNT': value}):
                        rejects(self.payload, min_cell_count=12)
                rejects(self.payload, min_cell_count=value)
                rejects({'privacy_metadata': {'minimum_cell_count': value}})
                rejects({'run_summary': [{'metric': 'min_cell_count', 'value': 12},
                                         {'metric': 'min_cell_count', 'value': value}]})
                with self.assertRaisesRegex(ValueError, '^Invalid explicit privacy threshold$'):
                    public_privacy.effective_threshold(self.payload, {'minimum_cell_count': value})
        rejects({'run_summary': [{'metric': 'min_cell_count'}]})
        rejects({'run_summary': {'metric': 'min_cell_count', 'value': 12}})
        rejects({'run_summary': [None]})
        rejects({'privacy_metadata': [{'minimum_cell_count': 12}]})

    def test_strictest_threshold_retained_across_offline_screening(self):
        self.payload['run_summary'] = [{'metric': 'unrelated'}, {'metric': 'min_cell_count', 'value': 7.1},
                                       {'metric': 'min_cell_count', 'value': '10.0000000000000001'}]
        self.payload['privacy_metadata'] = {'minimum_cell_count': 9}
        os.environ['DALYCARE_MIN_CELL_COUNT'] = '6.5'
        self.assertEqual(public_privacy.effective_threshold(self.payload, {'minimum_cell_count': 12}), 12)
        self.assertEqual(public_privacy.effective_threshold(self.payload, min_cell_count=13.1), 14)
        safe = self.screen()
        self.assertEqual(safe['privacy_metadata']['minimum_cell_count'], 11)
        self.assertIsNone(safe['column_profile_rows'][0]['n_available'])
        self.assertIsNone(safe['column_profile_rows'][0]['n_missing'])
        os.environ['DALYCARE_MIN_CELL_COUNT'] = '5'
        safe.pop('run_summary')
        self.assertEqual(public_privacy.sanitize_public_payload(safe, project_root=self.root)
                         ['privacy_metadata']['minimum_cell_count'], 11)
        legacy = {'privacy_metadata': {}, 'run_summary': [{'metric': 'unrelated', 'value': None}]}
        self.assertEqual(public_privacy.effective_threshold(legacy, {'bindings': []}), 5)

    def test_strongest_copy_wins_by_exact_field(self):
        self.payload['review_infrastructure_sections'] = {'columns': [
            dict(table_name='Sky', column_name='signal', is_sensitive='1'),
            dict(table_name='Sky', column_name='signal', is_sensitive=False, n_rows=30)]}
        self.payload['column_profile_rows'][0]['numeric_privacy_status'] = 'needs_validation_unreviewed_field'
        safe = self.screen()
        for row in (safe['column_rows'][0], safe['column_profile_rows'][0], safe['panels']['signals'][0],
                    safe['review_infrastructure_sections']['columns'][1]):
            self.assertTrue(all(row[key] is None for key in public_privacy.FIELD_MEASURES & row.keys()))
        self.assertEqual(safe['column_profile_rows'][0]['numeric_privacy_status'], 'protected_field')
        self.assertEqual(safe['column_profile_rows'][1]['summary_method'], 'numeric_profile_withheld')
        self.assertEqual(safe['panels']['signals'][1]['record_count'], 20)
        self.assertEqual(self.payload['column_profile_rows'][0]['n_rows'], 30)
        safe['panels']['signals'][0]['record_count'] = 0
        self.assertTrue(public_privacy.audit_public_payload(safe, project_root=self.root))
        self.assertEqual(safe['panels']['signals'][0]['record_count'], 0)

    def test_complementary_counts_across_copies(self):
        self.payload['column_rows'][0]['n_missing'] = 2
        safe = self.screen()
        self.assertIsNone(safe['column_profile_rows'][0]['n_available'])
        self.assertIsNone(safe['column_rows'][0]['n_distinct_capped'])
        self.assertIsNone(safe['panels']['signals'][0]['n_missing'])
        self.assertEqual(safe['panels']['signals'][1]['n_available'], 20)

    def test_scoped_failures_and_protection_across_all_field_selectors(self):
        selectors = ('column_name', 'source_column', 'feature', 'raw_column', 'value_column',
                     'code_column', 'date_column', 'name_col', 'value_col', 'year_column',
                     'diagnosis_column', 'atc_column', 'region_column')
        # A complete adjacent field in the same table and a same-named field
        # in another table must retain their independent screened evidence.
        self.payload['column_rows'].append(dict(self.payload['column_rows'][0], column_name='neighbor'))
        self.payload['column_profile_rows'].append(dict(self.payload['column_profile_rows'][0],
                                                        column_name='neighbor', sampling_complete=True))
        for field in ('signal', 'neighbor'):
            self.payload['panels'][field] = [
                {'table_name': 'Sky', key: field, 'record_count': 20, 'pct_available': 80} for key in selectors]
        self.payload['panels']['diagnosis_icd_groups'] = [
            dict(table_name='Sky', diagnosis_column='signal', icd_group='fiction', n=20, pct_rows=20)]
        self.payload['panels']['medication_atc_groups'] = [
            dict(table_name='Sky', atc_column='signal', atc_group='fiction', n=20, pct_rows=20)]
        self.payload['panels']['atlas_spatial_region_counts'] = [dict(
            table_name='Sky', region_column='signal', region_code='fiction', region_name='fiction', n_rows=20,
            pct_rows=20, count_basis='person_supported_region_records', partition_complete=True, support_k=5,
            person_support_safe=True, outside_person_support_safe=True, outside_record_support_safe=True)]
        for state, protected, complete in [('ok', True, True), ('ok', False, False), ('partial', False, False)]:
            with self.subTest(state=state, protected=protected):
                self.payload['sources'][0]['load_status'] = state
                self.payload['column_profile_rows'][0]['sampling_complete'] = complete
                self.payload['column_rows'][0]['is_sensitive'] = protected
                result = self.screen()
                for safe in (result, public_privacy.sanitize_public_payload(result, project_root=self.root)):
                    self.assertIsNone(safe['column_profile_rows'][0]['n_available'])
                    self.assertIsNone(safe['column_rows'][0]['n_missing'])
                    self.assertEqual(safe['column_profile_rows'][1]['n_available'], 20)
                    self.assertEqual(safe['column_profile_rows'][2]['n_available'], 20)
                    self.assertTrue(all(r['record_count'] is None for r in safe['panels']['signal']))
                    self.assertTrue(all(r['record_count'] == 20 for r in safe['panels']['neighbor']))
                    self.assertIsNone(safe['panels']['diagnosis_icd_groups'][0]['n'])
                    self.assertIsNone(safe['panels']['medication_atc_groups'][0]['pct_rows'])
                    self.assertIsNone(safe['panels']['atlas_spatial_region_counts'][0]['n_rows'])
                    self.assertIsNone(safe['panels']['atlas_spatial_region_counts'][0]['region_code'])
                result['panels']['medication_atc_groups'][0]['n'] = 20
                self.assertTrue(public_privacy.audit_public_payload(result, project_root=self.root))

    def test_incomplete_source_and_stream_diagnostics(self):
        self.payload['column_profile_rows'][0]['sampling_complete'] = None
        self.assertEqual(self.screen()['column_profile_rows'][0]['n_available'], 20)
        self.payload['db_query_log'] = [dict(table_name='Sky', column_name='signal',
                                             query_category='column_stream', status='error')]
        self.assertIsNone(self.screen()['panels']['signals'][0]['n_available'])
        self.payload['db_query_log'][0]['query_category'] = 'unrelated_diagnostic'
        self.assertEqual(self.screen()['panels']['signals'][0]['n_available'], 20)
        for state in ('partial', 'incomplete', 'failed', 'skipped'):
            self.payload['sources'][0]['load_status'] = state
            safe = self.screen()
            self.assertIsNone(safe['panels']['signals'][0]['n_available'])
            self.assertEqual(safe['panels']['signals'][1]['n_available'], 20)
        self.payload['sources'][0].update(load_status='ok', profile_mode='schema')
        self.assertIsNone(self.screen()['panels']['signals'][0]['n_available'])

    def test_no_permission_from_one_copy_or_another_source(self):
        self.payload['column_rows'].pop(0)
        self.payload['panels']['extra'] = [
            dict(source_name='Sky', raw_column='signal', value_column='other', n=0),
            dict(table_name='Moss', source_name='Sky', feature='signal', n=20),
            dict(registry='Moss', source_column='signal', n=20),
            dict(source_name='Moss', name_col='signal', value_col='unknown', n=20),
            dict(source_name='Sky', feature='signal', n=None),
            dict(source_name='Sky', feature='signal', semantic_id='demo', n=20),
        ]
        safe = self.screen()
        self.assertEqual([r['n'] for r in safe['panels']['extra']], [None, None, 20, None, None, None])
        self.assertEqual(safe['panels']['extra'][0]['availability_privacy_status'], 'registry_identity_only')
        for row in safe['panels']['extra'][-2:]:
            self.assertNotIn('availability_privacy_status', row)
        self.payload['sources'].pop()
        self.assertIsNone(self.screen()['panels']['signals'][1]['record_count'])

    def test_conflicting_duplicates_and_embedded_codes(self):
        self.payload['column_rows'].append(dict(self.payload['column_rows'][0]))
        self.payload['semantic_code_map_rows'] = [dict(source_name='Sky', raw_column='signal',
                                                        semantic_id='fictional_observed_code', label='fictional')]
        row = self.screen()['semantic_code_map_rows'][0]
        self.assertEqual(row['raw_column'], 'signal')
        self.assertIsNone(row['semantic_id'])
        self.payload['column_rows'][-1]['n_missing'] = 8
        with self.assertRaises(ValueError):
            self.screen()

    def test_context_controls_bound_inputs_only(self):
        out = self.root / 'outputs'
        out.mkdir()
        entries = []
        for name in ('included', 'stale', 'diagnostic', 'resource'):
            path = 'outputs/' + name + '.csv'
            entries.append(dict(id=name, title=name, source_file=path, group='fiction', kind='table',
                                row_grain='field', count_basis='none', projection=['tag'], schemas=[{'tag': 'string'}],
                                arg_path=[] if name == 'diagnostic' else [name], payload_path=[name],
                                resource=name == 'resource'))
            (self.root / path).write_text('tag\n' + name + '\n')
        registry = dict(artifacts=entries, input_max_bytes=4000, public_table_max_bytes=4000)
        context_file = out / 'atlas_build_context.json'
        context_file.write_text(json.dumps(dict(schema_version=1, registry_version=1, bindings=['included'])))
        def collect():
            return {r['id']: r for r in output_evidence.collect_output_evidence(self.root, self.root)}
        with patch.object(output_evidence, 'load_registry', return_value=registry):
            with patch.object(output_evidence, 'read_registered_csv', wraps=output_evidence.read_registered_csv) as read:
                evidence = collect()
                self.assertEqual({call.args[1]['id'] for call in read.call_args_list}, {'included', 'diagnostic', 'resource'})
            self.assertEqual(evidence['stale']['status'], 'not_produced')
            self.assertIsNone(evidence['stale']['source_row_count'])
            self.assertEqual(evidence['stale']['rows'], [])
            self.assertEqual(evidence['included']['rows'], [{'tag': 'included'}])
            (out / 'included.csv').unlink()
            with self.assertRaises(ValueError):
                collect()
            context_file.unlink()
            self.assertEqual(collect()['stale']['rows'], [{'tag': 'stale'}])

    def test_withheld_definition_is_removed_from_generated_links(self):
        self.payload.update(
            semantic_dictionary_rows=[dict(source_name='Sky', raw_column='signal', semantic_id='unverified',
                                           mapping_status='unreviewed', raw_descriptor='fictional')],
            semantic_panel_links=[dict(semantic_id='unverified')],
            clinical_concept_rows=[dict(clinical_concept_id='current_fictional')],
            domain_panel_rows=[dict(related_clinical_concepts='current_fictional')],
            review_clinical_variables={'distributions': [dict(clinical_concept_id='current_fictional',
                                                              clinical_variable='fictional')]})
        safe = self.screen()
        self.assertEqual(safe['semantic_panel_links'], [])
        self.assertEqual(safe['clinical_concept_rows'], [])
        self.assertIsNone(safe['domain_panel_rows'][0]['related_clinical_concepts'])
        self.assertIsNone(safe['review_clinical_variables']['distributions'][0]['clinical_variable'])


if __name__ == '__main__':
    unittest.main()
