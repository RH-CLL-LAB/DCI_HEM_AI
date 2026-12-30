"""Fictional v1 cross-table checks, including invalid packages and safe controls."""
from pathlib import Path
import tempfile
import unittest

from test_build import build, sample
from test_contract import _fixtures, load, approved, key_for, VERSION, Lookup
from test_coverage_integrity import availability
from test_failed_coverage import empty
from test_owners import fictional_rows


def recording(n):
    rows = _fixtures()
    for field in rows['source-evidence'] + rows['field-evidence']:
        if field['source_name'] == 'Oak':
            field.update(record_scope='source_rows')
    rows['field-evidence'][0].update(column_type='integer', n_available=n, n_missing=160-n,
                                    pct_available=n*100/160, pct_missing=100-n*100/160)
    owner = rows['aggregate-products'][0]
    rows['aggregate-products'].extend(dict(owner, group_value=g) for g in ('recorded','parsed','numeric'))
    return rows


def candidate(n):
    rows = availability(empty('query_failed','failed'),n)
    rows['collection-outcomes'].append(dict(rows['collection-outcomes'][0],id='new-year',field='When',
        module='candidate_year',review='diagnostic_only',basis='descriptive_date_only',screen='screened',
        unit_decision='not_applicable'))
    rows['aggregate-products'].append(dict(rows['aggregate-products'][0],id='new-year',descriptor='all',
        group_value='2040',terminology='not_applicable',local_group='not_applicable',
        basis='candidate_year_only',record_count=160,person_count=80,repeated=80,share_of_eligible=1))
    return rows


class Consistency(unittest.TestCase):
    def test_recorded_subset_and_nested_controls(self):
        for n in (80,160):
            load(recording(n))
        for n in (0,40):
            with self.subTest(n=n), self.assertRaisesRegex(ValueError,'exceed.*available'):
                load(recording(n))

    def test_disjoint_descriptors_only(self):
        rows = fictional_rows()
        field = rows['field-evidence'][0]
        field.update(n_available=120,n_missing=1800,pct_available='6.25',pct_missing='93.75')
        for x in ('X01','X02'):
            item = next(a for a in rows['aggregate-products'] if a['id']=='Dawn' and a['descriptor']==x)
            rows['aggregate-products'].append(dict(item,group_value='recorded'))
        with self.assertRaisesRegex(ValueError,'exceed.*available'):
            load(rows)

    def test_candidate_year_needs_recorded_date(self):
        load(candidate(160))
        with self.assertRaisesRegex(ValueError,'exceed.*available'):
            load(candidate(0))

    def test_failed_checks_cannot_supply_stale_summaries(self):
        for state,op in [('query_failed','failed'),('budget_skipped','budget_skipped')]:
            for dim,key,value in [('year','years_released','2040'),('region','regions_released','2 labels')]:
                rows = empty(state,op if dim=='year' else None)
                rows['atlas_coverage_status'][0]['dimension']=dim
                t=load(rows)
                self.assertEqual(approved(t).resolve('atlas_coverage_status',
                    key_for('atlas_coverage_status',t['atlas_coverage_status'][0]),'release_status',**VERSION)['value'],state)
                rows['source-evidence'][0][key]=value
                with self.subTest(dim=dim,state=state), self.assertRaisesRegex(ValueError,'summary'):
                    load(rows)

    def test_failure_does_not_invalidate_independent_quality(self):
        rows=empty('query_failed','failed')
        rows['source-evidence'][0]['parse_result']='valid 160'
        rows['atlas_coverage_status'].append(dict(rows['atlas_coverage_status'][0],
            dimension='date_quality',collection_status='complete',release_status='published'))
        rows['atlas_date_quality_counts'].append(dict(table_name='Oak',date_column='When',
            quality_state='valid',n_rows=160,person_support_safe='true',outside_person_support_safe='true',
            outside_record_support_safe='true',partition_complete='true',support_k=5))
        load(rows)

    def test_registry_pure_states_do_not_mean_mixed(self):
        for col in ('n_missing','n_unrecognised','n_conflicting'):
            rows=_fixtures()
            rows['collection-outcomes'][1].update(state='query_failed',screen='unavailable')
            rows['aggregate-products']=rows['aggregate-products'][:1]
            summary=rows['registry_field_summaries'][0]
            summary.update(n_missing=0,n_unrecognised=0,n_conflicting=0)
            summary[col]=80
            with self.subTest(col=col),self.assertRaisesRegex(ValueError,'registry state'):
                load(rows)

    def test_documentary_conflict_travels_with_units(self):
        rows=_fixtures()
        for row in (rows['registry-definition-review'][0],rows['field-evidence'][-1]):
            row.update(definition_status='conflicting_documentation')
        rows['collection-outcomes'][1]['review']='conflicting_documentation'
        rows['registry-definition-review'][0]['form_unit']='illustrative'
        rows['field-evidence'][-1]['reference_unit']='illustrative'
        t=load(rows)
        for table,col in [('field-evidence','reference_unit'),('registry-definition-review','form_unit')]:
            key=key_for(table,t[table][-1])
            self.assertEqual(Lookup(t).resolve(table,key,col,**VERSION)['decision'],'abstain')
            result=approved(t).resolve(table,key,col,**VERSION)
            self.assertEqual(result['decision'],'resolved')
            self.assertEqual(result.get('context',{}).get('definition_status'),'conflicting_documentation')
            self.assertEqual(result['unit_authority'],'none_for_stored_values')

    def test_no_partial_output(self):
        for review in (True,False):
            with self.subTest(review=review),tempfile.TemporaryDirectory() as work:
                args=sample(Path(work)/'input', recording(0))
                with self.assertRaisesRegex(ValueError,'exceed.*available'):
                    build.build(**args,review_only=review)
                self.assertFalse(args['output'].exists())
