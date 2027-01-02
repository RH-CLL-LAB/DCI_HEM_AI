"""Final public-export disclosure guard. Counts describe source rows, not people."""
import copy
import csv
import math
import os
import re
from pathlib import Path
from registry_summary_privacy import sanitize_registry_summaries, audit_registry_summaries
from metadata_privacy import metadata_only, metadata_identity_approved, metadata_screen, metadata_path, metadata_fallback, metadata_context as build_metadata_context

VERSION = '2026-10-11-public-privacy-1'
STATS = {'min', 'max', 'mean', 'median', 'p25', 'p75', 'sd', 'q25', 'q75', 'iqr'}
DATES = {'min_date','max_date','raw_min_date','raw_max_date','display_min_date','display_max_date','date_min','date_max','date_range','display_min_year','display_max_year','as_of_date','lag_days'}
VALUES = {'value','label','top_value','mode','sample','samples','example','examples','snippet','raw_value','category','category_value','breakdown_value','display_value','raw_code','raw_descriptor','statistic_value'}
REFERENCE = {'npu_display_dictionary','clinical_display_dictionary'}
FIELD_MEASURES = STATS | {
    'n_rows', 'n_available', 'pct_available', 'n_missing', 'pct_missing', 'n_distinct_capped',
    'n_distinct', 'n_valid', 'n_invalid', 'n_observed', 'n_patients', 'n', 'count', 'frequency',
    'pct', 'pct_rows', 'pct_patients', 'denominator_n', 'sample_size', 'record_count',
    'person_count', 'matched_rows', 'matched_patients', 'statistic_value',
    'year', 'region_code', 'region_name', 'quality_state', 'icd_group', 'atc_group',
}
FIELD_SELECTORS = {'column_name', 'source_column', 'feature', 'raw_column', 'value_column',
                   'code_column', 'date_column', 'name_col', 'value_col', 'year_column',
                   'diagnosis_column', 'atc_column', 'region_column'}
INCOMPLETE = 'withheld_incomplete_profile'
PROTECTED = re.compile(r'(^id$|(^|_)id($|_)|id$|^dw_ek_|identifier|uuid|guid|accession|requisition|record|recnum|contact|cpr|pnr|patient|person|name|address|email|phone|report|text|comment|postcode|municip|organisation|organization|location|drug|medication)',re.I)

def number(value):
    if value is None or isinstance(value,bool): return None
    try:
        n=float(value)
        return n if math.isfinite(n) else None
    except (ValueError,TypeError): return None

def availability_unsafe(row,k,total=None):
    if row.get('availability_privacy_status')=='withheld_small_complementary_cells':return True
    total=number(row.get('n_rows')) if number(row.get('n_rows')) is not None else number(total)
    cells=[number(row.get(key)) for key in ('n_available','n_missing')]
    if total is not None:
        cells.extend(total-v for v in list(cells) if v is not None)
        for key in ('pct_available','pct_missing'):
            pct=number(row.get(key))
            if pct is not None:cells.extend((total*pct/100,total*(100-pct)/100))
    return any(v is not None and 0<v<k for v in cells)

def threshold(value):
    """Apply the R decimal ceiling without losing a tiny positive fraction."""
    if type(value) is str and len(value) <= 128 and re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', value):
        # Only ASCII digits and a decimal point survive, so length is also
        # the byte count. Never round textual settings through binary64.
        digits, _, fraction = value.partition('.')
        whole = int(digits)
        if 1 <= whole <= 2_147_483_647:
            return max(5, whole + int(any(d != '0' for d in fraction)))
    elif type(value) in (int, float) and 1 <= value <= 9_007_199_254_740_991:
        return max(5, math.ceil(value))
    raise ValueError('Invalid explicit privacy threshold')

def measurement_policy(root=None):
    root=Path(root) if root else Path(__file__).resolve().parents[1]
    with (root/'config/public-measurement-policy.csv').open(encoding='utf-8-sig',newline='') as f:
        return {(r['table_name'],r['column_name']) for r in csv.DictReader(f)}

def _field_identity(row):
    field = next((row[key] for key in ('column_name', 'source_column', 'feature', 'date_column', 'raw_column')
                  if row.get(key) is not None), '')
    table = row.get('table_name') if row.get('table_name') is not None else row.get('registry')
    return str(table or ''), str(field or '')


def _protected(row, field):
    return (bool(field and PROTECTED.search(field)) or str(row.get('is_sensitive', '')).lower() in ('true', '1')
            or row.get('profile_kind') == 'sensitive' or row.get('value_privacy_status') == 'protected_field'
            or row.get('numeric_privacy_status') == 'protected_field')


def _field_restrictions(payload, k, totals):
    """Accumulate restrictions across copies. A less restrictive copy cannot reset one."""
    profiles, restrictions = {}, {}
    unavailable, partial, targeted = set(), set(), set()
    for row in payload.get('sources') or []:
        table = row.get('table_name')
        state = str(row.get('load_status', '')).lower()
        if state in ('partial', 'incomplete'):
            partial.add(table)
        if (state in ('failed', 'error', 'skipped', 'skipped_risky_full_load', 'unavailable', 'known_unavailable',
                      'manual_file_not_available', 'embedded_fields_represented')
                or str(row.get('profile_mode', '')).lower() == 'schema'):
            unavailable.add(table)
    for row in payload.get('db_query_log') or []:
        failed = (row.get('budget_decision') in ('stream_failed', 'code_counts_incomplete')
                  or (row.get('query_category') == 'column_stream' and row.get('status') != 'ok'))
        table, field = row.get('table_name'), row.get('column_name')
        if not failed or not table:
            continue
        if field:
            restrictions.setdefault((table, field), set()).add('incomplete')
        else:
            unavailable.add(table)
    copies = (payload.get('column_profile_rows'), payload.get('column_rows'),
              (payload.get('review_infrastructure_sections') or {}).get('columns'))
    for index, rows in enumerate(copies):
        for row in rows or []:
            if not isinstance(row, dict) or not row.get('table_name') or not row.get('column_name'):
                continue
            pair = (str(row['table_name']), str(row['column_name']))
            flags = restrictions.setdefault(pair, set())
            if (str(row.get('sampling_complete', '')).lower() in ('false', '0')
                    or row.get('availability_privacy_status') == INCOMPLETE or row.get('value_privacy_status') == INCOMPLETE):
                flags.add('incomplete')
            if index == 0 and 'incomplete' in flags:
                targeted.add(pair[0])
            if _protected(row, pair[1]):
                flags.add('protected')
            if availability_unsafe(row, k, totals.get(pair[0])):
                flags.add('availability')
            if index == 0:
                profiles[pair] = row
                support = number(row.get('n_available'))
                if support is None or support < k:
                    flags.add('distinct')
    # Exact SQL and file profiles may omit sampling flags. A partial source
    # with no evidence identifying the failed fields must be held as a unit.
    return profiles, restrictions, unavailable | (partial - targeted)


def _allowed_fields(payload):
    """Mirror the R catalogue's qualified keys and two affirmative sensitivity flags."""
    def index(rows, columns):
        result = {}
        for row in rows or []:
            if not isinstance(row, dict) or any(not isinstance(row.get(key), str) or not row[key] for key in columns):
                raise ValueError('Missing metadata key')
            key = tuple(row[name] for name in columns)
            if key in result:
                previous = result[key]
                if len(columns) == 1 or previous != row or any(type(previous[k]) is not type(row[k]) for k in row):
                    raise ValueError('Duplicate or conflicting metadata key')
            result[key] = row
        return result

    sources = index(payload.get('sources'), ('table_name',))
    profiles = index(payload.get('column_profile_rows'), ('table_name', 'column_name'))
    inventory = index(payload.get('column_rows'), ('table_name', 'column_name'))
    return {pair for pair in profiles.keys() & inventory.keys() if (pair[0],) in sources
            and all(row.get('is_sensitive') is False and row.get('value_privacy_status') in (None, '')
                    for row in (profiles[pair], inventory[pair]))}


def _field_projection(payload, errors=None):
    """Screen a newly copied payload, or inspect it without changes when auditing."""
    allowed = _allowed_fields(payload)

    def walk(row, path):
        if isinstance(row, list):
            for i, item in enumerate(row):
                walk(item, path + (str(i),))
            return
        if not isinstance(row, dict) or {'category_counts_json', 'numeric_groups_json'} & row.keys():
            return
        held = FIELD_MEASURES & row.keys()
        if held and FIELD_SELECTORS & row.keys():
            fields = {row[k] for k in FIELD_SELECTORS & row.keys() if isinstance(row[k], str) and row[k]}
            sources = {row[k] for k in {'table_name', 'source_name'} & row.keys() if isinstance(row[k], str) and row[k]}
            if not sources and isinstance(row.get('registry'), str):
                sources.add(row['registry'])
            if fields and (len(sources) != 1 or not all((next(iter(sources)), field) in allowed for field in fields)
                           or row.get('is_sensitive') is True or row.get('value_privacy_status') == 'protected_field'
                           or row.get('availability_privacy_status') == INCOMPLETE or row.get('sampling_complete') is False):
                if any(row[key] not in (None, '') for key in held):
                    if errors is not None:
                        errors.append('.'.join(path + ('identity_only_quantity',)))
                    else:
                        for key in held:
                            row[key] = None
                        if 'semantic_id' not in row and row.get('availability_privacy_status') is None:
                            row['availability_privacy_status'] = 'registry_identity_only'
        for key, value in row.items():
            if key not in REFERENCE and key != 'registry_field_summaries' and isinstance(value, (dict, list)):
                walk(value, path + (key,))
    walk(payload, ())


def _screen_definition_copies(payload):
    """A withheld descriptor may also have been encoded in a generated identifier."""
    definitions = payload.get('semantic_dictionary_rows') or []
    raw = payload.get('panel_raw_field_rows') or []
    if any(row.get('mapping_status') == 'definition_withheld' for row in definitions + raw):
        approved = [row for row in definitions if row.get('mapping_status') != 'definition_withheld']
        ids = {row['semantic_id'] for row in approved if row.get('semantic_id')}
        concepts = {row['clinical_concept_id'] for row in approved if row.get('clinical_concept_id')}
        concepts.update(('bmi', 'imaging_availability', 'microbiology_infection_data'))
        for key in ('semantic_panel_links', 'semantic_value_map_rows'):
            if key in payload:
                payload[key] = [row for row in payload[key] or [] if row.get('semantic_id') in ids]
        for row in payload.get('domain_panel_rows') or []:
            if 'related_clinical_concepts' in row:
                row['related_clinical_concepts'] = None
        review = payload.get('review_clinical_variables') or {}
        for parent, key, distributions in ((payload, 'clinical_concept_rows', 'panel_distribution_rows'),
                                            (review, 'concepts', 'distributions')):
            if parent.get(key):
                parent[key] = [row for row in parent[key] if row.get('clinical_concept_id') in concepts]
            for row in parent.get(distributions) or []:
                concept = row.get('clinical_concept_id')
                if isinstance(concept, str) and concept.startswith('current_') and concept not in concepts:
                    for field in {'clinical_concept_id', 'clinical_variable', 'raw_descriptor'} & row.keys():
                        row[field] = None
    aliases = {'treatment_codes': 'treatment', 'clinical_outcomes': 'diagnosis_atlas'}
    for row in payload.get('semantic_panel_links') or []:
        if row.get('panel_id') in aliases:
            row['panel_id'] = aliases[row['panel_id']]


def sanitize_public_payload(payload, min_cell_count=5, project_root=None, metadata_context=None):
    k = effective_threshold(payload, min_cell_count=min_cell_count)
    if metadata_context is None:metadata_context=build_metadata_context(payload,project_root)
    registry_k=k
    approved=measurement_policy(project_root)
    source_totals={r.get('table_name'):r.get('n_rows') for r in payload.get('sources',[]) if isinstance(r,dict)}
    profiles, restrictions, unavailable = _field_restrictions(payload, k, source_totals)
    year_paths = {('panels','atlas_temporal_coverage_years'), ('review_temporal_coverage','years')}
    has_ranges = any(isinstance(r,dict) and r.get('coverage_basis') == 'source_date_range'
                     for rows in (payload.get('panels',{}).get('atlas_temporal_coverage_years',[]), payload.get('review_temporal_coverage',{}).get('years',[])) for r in rows)
    def walk(obj, path=()):
        if path and path[-1] in {"coverage_evidence","vital_descriptors","vital_descriptor_assessment"}: return []
        summary_row=isinstance(obj,dict) and bool({'category_counts_json','numeric_groups_json'} & obj.keys())
        summary_table=isinstance(obj,list) and any(isinstance(r,dict) and bool({'category_counts_json','numeric_groups_json'} & r.keys()) for r in obj)
        if path and path[-1]=='registry_field_summaries' or summary_row or summary_table:
            result=sanitize_registry_summaries([obj] if summary_row else obj,project_root,registry_k)
            return (result[0] if result else {}) if summary_row else result
        if isinstance(obj,list):
            if path in year_paths:
                normalized=[]; seen=set()
                for row in obj:
                    if isinstance(row,dict) and row.get('coverage_basis') == 'source_date_range':
                        identity=tuple(row.get(key) for key in ('table_name','date_column','coverage_basis'))
                        if identity in seen: continue
                        seen.add(identity)
                        row={key:row.get(key) for key in ('table_name','domain','subdomain','atlas_role','date_column','coverage_basis') if key in row}
                        row.update(year=None,n_rows=None,pct_rows=None,date_privacy_status='withheld_derived_source_range')
                    normalized.append(row)
                obj=normalized
            structural_panel_path=(path in {('panel_groups',),('review_overview','panel_groups')} or bool(path and path[-1]=='panels' and path[0].startswith('review_')))
            if structural_panel_path and all(isinstance(x,dict) and set(x)=={'group','panel_name','title','n_rows'} for x in obj):
                out=copy.deepcopy(obj)
                if has_ranges:
                    for row in out:
                        if row.get('panel_name') == 'atlas_temporal_coverage_years': row['n_rows']=None
                return out  # Inventory sizes must not restore inferred range length.
            out=[walk(x,path) for x in obj]
            if any(isinstance(x,dict) and any(number(x.get(key)) is not None and 0<number(x.get(key))<k for key in ('n','n_rows','n_observed','n_patients','count','frequency','choropleth_value','damyda_n','matched_rows','matched_patients')) for x in obj):
                for row in out:
                    if isinstance(row,dict):
                        for key in row:
                            if key in {'n','n_rows','n_observed','n_patients','count','frequency','choropleth_value','damyda_n','matched_rows','matched_patients','pct'} or key.startswith('pct_'): row[key]=None
                        row['count_privacy_status']='withheld_residual_small_distribution'
            return out
        if not isinstance(obj,dict):
            if isinstance(obj,str) and path and path[-1] in {'message','note','story','date_qc','description'}:
                return re.sub(r'\b\d{4}-\d{2}-\d{2}\b','[clinical date withheld]',obj)
            return copy.deepcopy(obj)
        if metadata_identity_approved(obj,path,project_root,metadata_context): return metadata_screen(obj,metadata_context)
        if metadata_path(path):return metadata_fallback(obj,metadata_context)
        if (path and path[-1] in ('semantic_code_map_rows', 'semantic_code_map')) or obj.get('distribution_type') == 'code_map':
            keep = set()
            source, field = obj.get('source_name'), obj.get('raw_column')
            if isinstance(source, str) and isinstance(field, str) and (source, field) in metadata_context['pairs']:
                keep.update(('source_name', 'raw_column'))
            if obj.get('distribution_type') == 'code_map':
                keep.add('distribution_type')
            row = {key: value if key in keep else None for key, value in obj.items()}
            row['value_privacy_status'] = 'withheld_unvalidated_distribution'
            return row
        if has_ranges and path == ('review_temporal_coverage','summary') and 'n_year_rows' in obj:
            obj=dict(obj,n_year_rows=None)
        r={key:(copy.deepcopy(v) if key in REFERENCE else walk(v,path+(key,))) for key,v in obj.items() if key != 'registry_interpretation_diagnostics'}
        for key in ('sampling_method','sample_size','eligible_n','sampling_complete'): r.pop(key,None)
        if ('year' in r and 'coverage_basis' in r) or ('region_code' in r and 'count_basis' in r) or 'quality_state' in r:
            support_k=number(r.get('support_k'))
            supported=(support_k is not None and support_k>=k and all(r.get(key) is True for key in ('person_support_safe','outside_person_support_safe','outside_record_support_safe')))
            valid=r.get('partition_complete') is True and supported
            label_only=supported and (r.get('coverage_basis')=='person_supported_label_only' or r.get('count_basis')=='person_supported_label_only') and 'quality_state' not in r
            for key in ('person_count','outside_person_count','outside_record_count','total_person_count','total_record_count'): r.pop(key,None)
            if not valid:
                for key in {'n_rows','pct_rows'} & r.keys(): r[key]=None
                if not label_only:
                    for key in {'year','region_code','region_name','quality_state'} & r.keys(): r[key]=None
                r['count_privacy_status']='withheld_partition_counts' if label_only else 'unavailable_person_partition_evidence'
        if 'coverage_status' in r and 'basis' in r and r.get('basis')!='person_supported_region_records':
            for key in {'n_rows','pct_rows'} & r.keys(): r[key]=None
            if r.get('coverage_status')=='observed': r['coverage_status']='not_assessed'
        if 'choropleth_basis' in r and r.get('choropleth_basis')!='person_supported_region_records':
            for key in {'damyda_n','choropleth_value','pct_total'} & r.keys(): r[key]=None
        for key in DATES & r.keys(): r[key]=None
        if DATES & r.keys(): r['date_privacy_status']='withheld_exact_clinical_bounds'
        table, field = _field_identity(r)
        flags = restrictions.get((table, field), set())
        profile=('profile_kind' in r or 'column_name' in r and 'n_available' in r)
        if 'availability' in flags or availability_unsafe(obj,k,source_totals.get(table)):
            for key in {'n_available','n_missing','pct_available','pct_missing'} & r.keys(): r[key]=None
            r['availability_privacy_status']='withheld_small_complementary_cells'
        protected = 'protected' in flags or _protected(r, field)
        if profile or STATS & r.keys():
            original=profiles.get((table,field),obj)
            support=number(original.get('n_available'))
            missing=number(original.get('n_missing'))
            if (support is not None and 0<support<k) or (missing is not None and 0<missing<k):
                for key in {'n_available','n_missing','pct_available','pct_missing'} & r.keys(): r[key]=None
                r['availability_privacy_status']='withheld_small_complementary_cells'
            reason=None
            distinct=number(original.get('n_distinct_capped'))
            if protected: reason='protected_field'
            elif (table,field) not in approved: reason='needs_validation_unreviewed_field'
            elif r.get('availability_privacy_status')=='withheld_small_complementary_cells': reason='withheld_small_complementary_cells'
            elif support is None: reason='withheld_unknown_support'
            elif support<k: reason='withheld_insufficient_support' if support else 'unavailable_zero_support'
            elif distinct is None: reason='needs_validation_unknown_distinctness'
            elif distinct<=1: reason='withheld_constant_profile'
            elif distinct>=support*0.9: reason='withheld_near_unique_profile'
            elif number(original.get('min')) is None and original.get('numeric_privacy_status')!='eligible_stored_summary': reason='needs_validation_missing_range_evidence'
            elif number(original.get('min')) is not None and number(original.get('min'))<0: reason='needs_validation_negative_sentinel'
            if not protected and r.get('numeric_privacy_status') and r['numeric_privacy_status']!='eligible_stored_summary': reason=r['numeric_privacy_status']
            # Exact legacy summaries have no verified unit/group/person evidence.
            for key in STATS & r.keys(): r[key]=None
            r['numeric_privacy_status']=reason or 'needs_verified_grouped_evidence'
            r['summary_scope']='stored_source_row_profile'
            r['summary_method']='numeric_profile_withheld' if r.get('profile_kind') == 'numeric' else 'not_applicable'
            if protected:
                r['is_sensitive']=True
                r['value_privacy_status']='protected_field'
                for key in VALUES & r.keys(): r[key]=None
            if protected or support is None or support<k or r.get('availability_privacy_status')=='withheld_small_complementary_cells':
                if 'n_distinct_capped' in r: r['n_distinct_capped']=None
        if field and (table in unavailable or 'incomplete' in flags):
            for key in (VALUES | {'n_rows','n_available','n_missing','pct_available','pct_missing','n_distinct_capped','n','pct_rows'}) & r.keys():
                r[key] = None
            r['availability_privacy_status'] = r['value_privacy_status'] = INCOMPLETE
            if 'numeric_privacy_status' in r:
                r['numeric_privacy_status'] = INCOMPLETE
        if protected:
            for key in (VALUES | {'n_rows','n_available','n_missing','pct_available','pct_missing','n_distinct_capped','n','pct_rows'}) & r.keys(): r[key]=None
            r['value_privacy_status']='protected_field'
            if 'column_name' in r: r['is_sensitive']=True
        if protected or 'distinct' in flags or r.get('availability_privacy_status') == 'withheld_small_complementary_cells':
            if 'n_distinct_capped' in r: r['n_distinct_capped']=None
        # Arbitrary observed categories fail closed: no exact categorical policy yet.
        observed=bool(VALUES & r.keys()) and (any(key in r for key in ('n','n_observed','n_patients','n_rows','frequency','count','pct_rows')) or any('top_value' in x or 'value_map' in x or x=='panel_distribution_rows' for x in path))
        code_usage=('code_column' in r and any(key in r for key in ('n','n_rows','n_observed')))
        if observed or code_usage:
            # Named reference metrics/aggregate structural summaries are not categories.
            structural_schemas={'npu_dictionary_summary':{'metric','label','value'},'npu_dictionary_vectors':{'consensus_vector','n_dictionary_codes','systems'},'panel_kpi_rows':{'panel_id','kpi_id','unit','count_scope'},'registry_clinical_summary':{'table_name','registry','n_cols'},'situation_report_summary':{'metric_id','definition_basis','definition_status'},'atlas_spatial_region_coverage':{'region_code','coverage_status','basis'},'atlas_dk_choropleth_regions':{'region_code','svg_path','choropleth_basis'}}
            safe_structural=any(x in path and keys.issubset(r) for x,keys in structural_schemas.items()) and not field
            structural_section=('panel_distribution_rows' in path and r.get('distribution_type')=='clinical_section' and r.get('value_class')=='section' and all(r.get(key) in (None,'') for key in ('n','pct','statistic','statistic_value','raw_column','raw_descriptor','raw_code','raw_value')))
            if not structural_section and any(r.get(key) not in (None,'') for key in ('display_value','raw_code','raw_value','raw_descriptor','statistic_value')): safe_structural=False
            if not (safe_structural or structural_section):
                for key in (VALUES|{'code','npu_code','lab_code','n','n_rows','n_observed','n_patients','frequency','count','pct_rows','pct_patients','pct'}) & r.keys(): r[key]=None
                r['value_privacy_status']='withheld_unvalidated_distribution'
        # Positive small aggregate cells and their percentages cannot remain anywhere.
        count_keys=[key for key in r if key in {'n','n_rows','n_observed','n_patients','matched_rows','matched_patients','n_cohort','damyda_n','choropleth_value'}]
        if any(number(r[key]) is not None and 0<number(r[key])<k for key in count_keys):
            for key in count_keys+[key for key in r if key.startswith('pct_') or key=='pct']: r[key]=None
            r['count_privacy_status']='withheld_small_cells'
        return r
    result=walk(payload)
    _screen_definition_copies(result)
    _field_projection(result)
    result['privacy_metadata']={'policy_version':VERSION,'minimum_cell_count':k,'count_basis':'legacy summaries: source_rows; published registry_field_summaries: distinct people per exact field','categorical_policy':'legacy distributions withheld; registry_field_summaries require complete-field distinct-person validation','summary_scope':'stored_source_row_profile'}
    return result

def audit_public_payload(payload,project_root=None,min_cell_count=5,metadata_context=None):
    """Independent structural audit; returns only paths, never patient-derived values."""
    k=effective_threshold(payload,min_cell_count=min_cell_count)
    if metadata_context is None:metadata_context=build_metadata_context(payload,project_root)
    errors=[]
    source_totals={r.get('table_name'):r.get('n_rows') for r in payload.get('sources',[]) if isinstance(r,dict)}
    _, restrictions, unavailable = _field_restrictions(payload, k, source_totals)
    _field_projection(payload, errors)
    def visit(obj,path):
        summary_row=isinstance(obj,dict) and bool({'category_counts_json','numeric_groups_json'} & obj.keys())
        summary_table=isinstance(obj,list) and any(isinstance(r,dict) and bool({'category_counts_json','numeric_groups_json'} & r.keys()) for r in obj)
        if path and path[-1]=='registry_field_summaries' or summary_row or summary_table:
            errors.extend('.'.join(path[:-1]+(reason,)) for reason in audit_registry_summaries([obj] if summary_row else obj,project_root,k))
            return
        if isinstance(obj,list):
            for i,x in enumerate(obj): visit(x,path+(str(i),))
        elif isinstance(obj,dict):
            if metadata_only(obj,tuple(x for x in path if not x.isdigit()),project_root,metadata_context): return
            if metadata_path(tuple(x for x in path if not x.isdigit())):
                if obj!=metadata_fallback(obj,metadata_context):errors.append('.'.join(path+('unapproved_metadata',)))
                return
            table, field = _field_identity(obj)
            flags = restrictions.get((table, field), set())
            if 'protected' in flags or _protected(obj, field) or (field and (table in unavailable or 'incomplete' in flags)):
                for key in FIELD_MEASURES & obj.keys():
                    if obj[key] not in (None, ''): errors.append('.'.join(path+(key,)))
            if availability_unsafe(obj,k,source_totals.get(table)) or 'availability' in flags:
                for key in {'n_available','n_missing','pct_available','pct_missing'} & obj.keys():
                    if obj[key] not in (None,''): errors.append('.'.join(path+(key,)))
            if ('distinct' in flags or 'availability' in flags) and obj.get('n_distinct_capped') not in (None, ''):
                errors.append('.'.join(path + ('n_distinct_capped',)))
            structural_count=(len(path)>0 and any(x in {'panel_groups','panels'} for x in path) and set(obj)=={'group','panel_name','title','n_rows'})
            if not structural_count:
                for key in {'n','n_rows','n_observed','n_patients','matched_rows','matched_patients','n_cohort','damyda_n','choropleth_value'} & obj.keys():
                    n=number(obj[key])
                    if n is not None and 0<n<k:errors.append('.'.join(path+(key,)))
            structural_section=(obj.get('distribution_type')=='clinical_section' and obj.get('value_class')=='section' and all(obj.get(key) in (None,'') for key in ('n','pct','statistic','statistic_value','raw_column','raw_descriptor','raw_code','raw_value')))
            for key in {'raw_value','raw_code','raw_descriptor','statistic_value','display_value'} & obj.keys():
                if obj[key] not in (None,'') and not (key=='display_value' and structural_section): errors.append('.'.join(path+(key,)))
            if obj.get('value_privacy_status') in {'protected_field','withheld_unvalidated_distribution'}:
                for key in VALUES & obj.keys():
                    if obj[key] not in (None,''): errors.append('.'.join(path+(key,)))
            for key,v in obj.items():
                if key in REFERENCE: continue
                if key in DATES and v not in (None,''): errors.append('.'.join(path+(key,)))
                if key in STATS and v not in (None,''): errors.append('.'.join(path+(key,)))
                if key in {'min','max'} and v not in (None,''): errors.append('.'.join(path+(key,)))
                visit(v,path+(key,))
    visit(payload,())
    return sorted(set(errors))


def effective_threshold(payload=None, context=None, min_cell_count=5):
    """Require every declared minimum, including prior guards on offline inputs."""
    k = max(threshold(min_cell_count), threshold(os.environ.get('DALYCARE_MIN_CELL_COUNT', '5')))
    # Historical inputs can omit the metadata or the run summary entirely.
    # A claimed threshold with no usable value cannot be reconstructed.
    metadata = {}
    if payload is not None:
        if not isinstance(payload, dict):
            raise ValueError('Invalid explicit privacy threshold')
        metadata = payload.get('privacy_metadata', {})
        summary = payload.get('run_summary', [])
        if not isinstance(summary, list):
            raise ValueError('Invalid explicit privacy threshold')
        for row in summary:
            if not isinstance(row, dict):
                raise ValueError('Invalid explicit privacy threshold')
            if row.get('metric') == 'min_cell_count':
                k = max(k, threshold(row.get('value')))
    for source in (metadata, context if context is not None else {}):
        if not isinstance(source, dict):
            raise ValueError('Invalid explicit privacy threshold')
        if 'minimum_cell_count' in source:
            k = max(k, threshold(source['minimum_cell_count']))
    return k
