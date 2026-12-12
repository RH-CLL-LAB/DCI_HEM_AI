"""Publish reviewed project references and already-screened coverage metadata."""
import csv
import json
import re
from pathlib import Path

from output_evidence import confined_path


def order_registry_outcomes(rows):
    """Keep released registry results on the first themed page across lazy shard boundaries."""
    source_order = {s: i for i, s in enumerate(dict.fromkeys(r['table_name'] for r in rows))}
    return sorted(rows, key=lambda r: (source_order[r['table_name']], r['summary_status'] != 'published'))


def year_limitations(canonical):
    years = {(row.get('table_name'), row.get('date_column')) for row in canonical.get('atlas_temporal_coverage_years', [])}
    complete = {(r.get('table_name'), r.get('column_name')) for r in canonical.get('atlas_coverage_status', [])
                if r.get('dimension') == 'year' and r.get('collection_status') == 'complete'}
    return [dict(source=r['table_name'], field=r['date_column'], records=r['n_rows'])
            for r in canonical.get('atlas_date_quality_counts', [])
            if (r.get('table_name'), r.get('date_column')) in complete - years
            and r.get('quality_state') == 'unrecognised' and r.get('n_rows') is not None]


def write_reader_guides(stage, root, build_id, write, compact, run_dir, run_id, minimum, coverage=()):
    def config(name):
        path = confined_path(root, 'config/' + name + '.json')
        if not path.is_file():
            return {}
        if path.stat().st_size > 2097152:
            raise ValueError('Reader reference exceeds the configuration budget')
        return json.loads(path.read_text(encoding='utf-8-sig'))

    def script(name, key, data):
        write(name + '.js', 'window.' + key + ' = ' + compact(dict(build_id=build_id, data=data)) + ';\n')

    def csv_file(name, columns, rows):
        with (stage / 'downloads' / name).open('w', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=columns, lineterminator='\n')
            writer.writeheader()
            writer.writerows({k: ' | '.join(v) if isinstance(v, list) else v for k, v in row.items()} for row in rows)

    def columns(rows, keys, list_key=None):
        public = []
        for row in rows:
            current = {key: row[key] for key in keys}
            for key, value in current.items():
                valid = (isinstance(value,list) and all(isinstance(s,str) for s in value)) if key == list_key else isinstance(value,str)
                if not valid:
                    raise ValueError('Invalid reader reference field')
            public.append(current)
        return public

    guides = config('study-guides')
    if guides:
        reviewed = {}
        for audience in ('clinician', 'researcher', 'checklist'):
            if audience == 'checklist' and audience not in guides:
                continue
            guide = guides[audience]
            steps = [columns([step], [k for k in ('heading','body','source','field','view','pair','action') if k in step])[0] for step in guide['steps']]
            reviewed[audience] = columns([guide], ['title','intro'])[0] | dict(steps=steps)
        if guides.get('checklist', {}).get('requirements'):
            reviewed['checklist']['requirements'] = columns(guides['checklist']['requirements'],
                                                            ['left','right','dates','repeat','check'])
        reviewed['operator'] = {name: columns([guides['operator'][name]], ['title','steps','command'], 'steps')[0]
                                for name in ('rstudio','terminal','preflight')}
        guides = reviewed
    script('reader-guides', 'ATLAS_STUDY_GUIDES', guides)
    mapping = config('resource-relationships')
    resource_keys = 'id label domain sources row_grain role derivation time_anchor evidence'.split()
    pair_keys = 'id left right label basis scope route_status'.split()
    resources = columns(mapping.get('resources', []), resource_keys, 'sources')
    pairs = columns(mapping.get('pairs', []), pair_keys)
    unassigned_keys = ['source','role','reason']
    unassigned = columns(mapping.get('unassigned_sources', []), unassigned_keys)
    measured = []
    if pairs:
        from relationship_public import relationship_public
        measured = relationship_public(root, run_dir, run_id, minimum)
    limits = columns([r for r in coverage if r['dimension'] in ('year','region') and r['collection_status'] != 'complete'],
                     ['table_name','dimension','collection_status'])
    script('reader-resources', 'ATLAS_RESOURCES', dict(resources=resources, pairs=pairs, measured=measured,
                                                      unassigned_sources=unassigned, limits=limits))
    csv_file('resource-guide.csv', resource_keys, resources)
    csv_file('resource-pairs.csv', pair_keys, pairs)
    csv_file('unassigned-sources.csv', unassigned_keys, unassigned)
    review = config('registry-field-review')
    keys = 'table_name source_column label topic phase definition_status definition source_id locator form_unit form_codes stored_evidence_status review_action'.split()
    fields = columns(review.get('fields', []), keys)
    refs = columns(review.get('sources', []), ['id','title','url','revision'])
    display = config('reader-display')
    synonyms = columns(display.get('synonyms', []), ['table_name','source_column','terms'], 'terms')
    suggestions = columns(display.get('search_routes', []), ['terms','label','route'], 'terms')
    if any(not re.fullmatch(r'[a-z0-9-]+/[a-z0-9-]+', item['route']) for item in suggestions):
        raise ValueError('Invalid search route')
    index = []
    for offset in range(0, len(fields), 32):
        chunk = fields[offset:offset+32]
        page = offset // 32 + 1
        script('reader-review-' + str(page), 'ATLAS_REVIEW_PAGE_' + str(page), chunk)
        for row in chunk:
            index.append({k: row[k] for k in keys[:5]+['definition']} | dict(page=page))
    script('reader-review', 'ATLAS_REGISTRY_REVIEW', dict(index=index, sources=refs, synonyms=synonyms, suggestions=suggestions))
    csv_file('registry-definition-review.csv', keys, fields)
    csv_file('registry-definition-sources.csv', ['id','title','url','revision'], refs)
    tables = display.get('field_tables', [])
    if not isinstance(tables, list) or not all(isinstance(t, str) and re.fullmatch(r'[A-Za-z0-9_-]+', t) for t in tables):
        raise ValueError('Invalid reader display table reference')
    titles = {audience: guides[audience]['title'] for audience in ('clinician','researcher') if audience in guides}
    routes = columns(display.get('guide_routes', []), ['topic','audience','pair','pair_label'])
    pair_ids = {pair['id'] for pair in pairs}
    for r in routes:
        if (not re.fullmatch(r'[a-z0-9-]+', r['topic']) or r['audience'] not in titles
                or bool(r['pair']) != bool(r['pair_label']) or (r['pair'] and r['pair'] not in pair_ids)):
            raise ValueError('Invalid walkthrough route reference')
    notes = columns(display.get('date_notes', []), ['table','field','label','note'])
    return dict(date_notes=notes, sources=columns(display.get('sources', []), ['table','label']), field_tables=tables,
                guide_titles=titles, guide_routes=routes)

