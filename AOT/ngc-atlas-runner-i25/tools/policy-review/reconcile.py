"""Reconcile local, review-only proposals. No runtime import and no production defaults."""
from pathlib import Path
import csv, json, hashlib, collections, re, sys
base=Path(__file__).absolute().parent
runner=base.parent/'runner'
def need(ok,msg):
    if not ok: raise ValueError(msg)
def read(p): return json.loads(p.read_bytes())
def rows(p,sep=','):
    with (runner/p).open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f,delimiter=sep))
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def pairs(rl,x,y):
    result={(r[x],r[y]) for r in rl}
    need(len(result)==len(rl),'duplicate identities')
    return result
def clean(s):
    return s.replace('; ','. ').replace(' + ',' and ').replace('  ',' ').strip().replace(' .','.')
def disp(s): return clean(s.replace('_',' ')).capitalize()
def tab(name, subtitle, headers, widths, data):
    need(len(headers)==len(widths) and all(len(r)==len(headers) for r in data) and data,name+' shape')
    pages.append(dict(name=name, subtitle=subtitle, headers=headers,widths=widths, rows=data))
def names(t):return [r['source'] for r in t['sources']]
teams=[base/('team-'+v) for v in 'abc']
a,b,c=[read(t/'proposals.json') for t in teams]
p=read(base/'adjudicated.json')
ctrl=p['controls']
need(p['approved'] is False and [r[0] for r in p['decisions']]==['D'+str(i) for i in range(1,11)],'design decisions')
need({r[0] for r in ctrl}=={r[0] for r in p['decisions']},'policy coverage')
smap=rows('config/source-map.dalycare73.tsv','\t')
skeys=[r['table_name'] for r in smap]
need(skeys==names(a)==names(b) and len(set(skeys))==73,'source coverage and order')
need(all(r['approved'] is False and r['collection_authorised'] is False for r in a['sources']+a['bindings']),'A authority')
need(all(r['authorised'] is False for r in b['sources']),'B authority')
need(not any(r['record_key'] for r in a['bindings']),'new record leads require re-review')
fields=pairs(a['bindings'],'source','field')
by_source=collections.Counter(x for x,y in fields)
need(len(fields)==245 and len(by_source)==19 and set(by_source)<=set(skeys),'field review scope')
reg=read(runner/'config/registry-summary-policy-v2.json')['fields']
regset=pairs(reg,'table_name','source_column')
num={(r['table_name'],r['source_column']) for r in reg if r['kind']=='numeric'}
pub=pairs(rows('config/public-measurement-policy.csv'),'table_name','column_name')
rec={(r['table_name'],r['source_column']) for r in read(runner/'config/registry-source-mappings.json')['records']}
need(regset <= fields and rec <= fields and len(regset)==217 and len(rec)==11 and len(rec&regset)==9,'registry coverage')
need(num<=pub and len(num)==41 and len(pub)==44 and pub<=fields,'measurement coverage')
need({(r['source'],r['field']) for r in a['bindings'] if r['state']=='outside_policy'}==rec-regset,'out-of-policy pointers')
need(any(r['field']=='Beh_Responsevaluering_dt' and r['state']=='blocked_type' for r in a['bindings']),'type discrepancy')
examples=rows('config/registry-summary-person-keys.example.csv')
need(len(examples)==6 and all(not r['person_key'] and r['reviewed'].lower()=='false' for r in examples),'key templates')
pr='config/i25-project/'
meta=read(runner/pr/'manifest.json')
need(digest(runner/pr/'manifest.json')=='55909c97c233fffcce4965a30c2256dc6aa511bb92887aedffee059f5fcd1dae' and meta['local_mapping']=='unapproved' and meta['observations']=='not_collected','reference scope')
defs=rows(pr+'definitions.csv')
need(len(defs)==meta['rows']==46359,'reference rows')
for token,label in [('FE14K0','CSF1R mutation ikke påvist'),('FE13M0','CEBPA mutation ikke påvist')]:
    hits=[r for r in defs if r['system']=='DK-PATO' and r['code']==token]
    need(len(hits)==1 and hits[0]['label']==label and (hits[0]['full']==label if token=='FE13M0' else not hits[0]['full'] and hits[0]['notice']),'project decision')
pages=[]
source_data=[]
routes={}
holds={'blocked_type':'Check type','outside_policy':'Outside policy','blocked_competing_fields':'Competing fields','blocked_namespace':'Namespace unresolved','blocked_bridge':'Missing bridge','blocked_identity':'Conflicting identity','blocked_lineage':'Shared lineage'}
for i,(s,x,y) in enumerate(zip(smap,a['sources'],b['sources']),2):
    key=s['table_name']
    need(s['profile_mode']==x['mode'] and x['field_candidates']==by_source[key] and x['extra_validation']==(s['requires_production_validation']=='TRUE'),'route '+key)
    state=x['state']
    if s['load_strategy']=='skip': route='Skip'
    elif s['profile_mode']=='schema': route='Schema only'
    elif state in holds: route=holds[state]
    elif state=='exclude_content' or y['route']=='restricted_metadata': route='Metadata only'
    elif y['route'] in ['dictionary_only','organisation_only'] or key=='patient': route='Context only'
    elif y['family']=='Imaging': route='Check partition'
    elif x['extra_validation'] or s['attempted_in_current_run']!='TRUE': route='Validate target'
    elif by_source[key]: route='Review fields'
    else: route='Check schema'
    routes[key]=route
    verify='Flagged' if x['extra_validation'] else ('Unattempted' if s['attempted_in_current_run']!='TRUE' else 'Still required')
    if key=='FISH':
        x=dict(x,recommendation='Skip standalone collection. Check embedded RKKP_CLL and RKKP_DaMyDa fields only.',blocker='Require a separate host, field, method and assertion for each. Never infer test completion.')
        y=dict(y,event_time='No independent event clock',scope='Embedded fields only')
    source_data.append([key,route,by_source[key],('Review category metadata only' if key=='SP_SocialHX' else clean(x['recommendation'])),clean(x['blocker']),('No event-time binding' if route=='Metadata only' else clean(y['event_time'])),verify,clean(y['scope']),x['alias_overlap'] or ('Identity disputed' if route=='Conflicting identity' else 'None flagged'),s['source_key'] or 'No source key',s['canonical_resource_id'] or 'No canonical ID','Map row '+str(i)])
need(collections.Counter(routes.values())['Schema only']==8 and list(routes.values()).count('Skip')==2,'schema and skips')
need(sum(s['profile_mode']=='summary' and s['attempted_in_current_run']!='TRUE' for s in smap)==23 and sum(x['extra_validation'] for x in a['sources'])==22,'validation discrepancy')
need(sum(bool(x['alias_overlap']) for x in a['sources'])==9,'alias groups')
source_data.sort(key=lambda r:(r[1],r[0]))
tab('Sources','All 73 entries are on hold. Field counts describe static leads. Every source still needs target checks. Map rows refer to source-map.dalycare73.tsv.',
    ['Map entry','Review route','Fields','Proposed use','What to resolve','Time to verify','Target check','Second review','Alias overlap','Map source key','Canonical ID','Evidence'],
    [245,168,79,225,279,215,132,205,202,192,183,105],source_data)
leads=[]
for x in a['bindings']:
    key=x['source']
    state=holds.get(x['state'],routes[key])
    if x['state']=='field_candidate' and state=='Review fields': state='Review only'
    leads.append([x['id'],key,x['field'],state,disp(x['role']),x['system'] or 'No system proposed',clean(x['decision']),clean(x['assertion']),('Blocked' if state=='Conflicting identity' else x['event_date'] or 'Unverified'),('Blocked' if state=='Conflicting identity' else x['person_key'] or 'Unverified'),x['edition'] or 'Unverified',x['evidence']])
leads.sort(key=lambda row:(row[3]=='Review only',row[1],row[2]))
tab('Bindings','All record keys are unverified. Names in the date and person columns are leads only. Every field inherits its source restrictions and D1 to D4.',
    ['ID','Source','Field','Review route','Proposed role','System to verify','Required evidence','Assertion check','Possible date','Possible person key','Edition lead','Local evidence'],
    [71,206,228,158,151,162,250,242,195,152,188,266],leads)

need([r['source'] for r in c['source_gates']]==skeys and all(c[k] is False for k in ('approved','collection_authorised','publication_authorised')),'C route or authority')
for k in ('source_gates','measurements','laboratory','registry','disclosure'):
    need(all(r['status']=='hold_for_review' for r in c[k]),'C nonhold '+k)
need(pairs(c['registry'],'source','field')==regset,'A and C registry identity')
mc=c['measurements']
need(len({(r['source'],r['field'],r['descriptor']) for r in mc})==len(mc)==104,'channel identity')
need({(r['source'],r['field']) for r in mc}=={(r['source'],r['field']) for r in a['bindings'] if r['role']=='measurement'},'A and C measurement fields')
need({(r['source'],r['field']) for r in mc if not r['descriptor']}==pub,'public policy identity')
need(all(r['unit_verified'] is False for r in mc+c['laboratory']),'no active unit')
methods={'registry_numeric':'One per person','patient_snapshot':'Snapshot only','repeated':'Choose one channel','ordinal':'Ordinal hold'}
need(collections.Counter(r['method'] for r in mc)==dict(registry_numeric=41,patient_snapshot=3,repeated=54,ordinal=6),'method counts')
mid={(r['source'],r['field']):r['id'] for r in a['bindings']}
def refstr(r): return '\n'.join(r['source_ref'][:1])
measure_rows=[]
for r in mc:
    pair=r['source'],r['field']
    measure_rows.append([r['id'],*pair,r.get('descriptor') or r['phase'] or 'Date unverified',r['label'],methods[r['method']],r['unit'] or 'Unspecified',r['unit_basis'].capitalize(),clean(r['evidence_needed']),mid[pair],refstr(r)])
measure_rows.sort(key=lambda r:(['Ordinal hold','Choose one channel','Snapshot only','One per person'].index(r[5]),r[3],r[2]))
tab('Measures','44 named fields and 60 descriptor alternatives. Choose at most one channel per event. No unit, band edge or conversion is approved. See D5 to D7.',
    ['ID','Source','Field or channel','Descriptor or phase','Measure','Policy','Unit lead','Basis for lead','What to verify','Field ID','Evidence'],
    [75,177,200,188,198,161,102,152,290,92,230],measure_rows)
lab=c['laboratory']
legacy=rows('config/npu-consensus-dictionary.tsv','\t')
lk={r['code']:r for r in defs if r['system']=='IFCC-NPU'}
need(len(lab)==155 and [r['code'] for r in lab]==[r['Code'] for r in legacy],'legacy inventory')
need(len(set(r['code'] for r in lab))==155 and len(lk)==25812,'code uniqueness')
need(set(r['code'] for r in lab)-lk.keys()=={'DNK35302','NPU21709','NPU29680'},'namespace discrepancy')
def issue(r):
    flags=r['flags']
    if 'separate_namespace' in flags:return 'Separate namespace'
    if 'absent_from_local_ifcc_snapshot' in flags:return 'No exact reference'
    if 'no_reference_unit' in flags:return 'No reference unit'
    if 'axis_text_differs' in flags:return 'Compare axis text'
    if flags:return 'Check context'
    return 'Verify local use'
lab_rows=[]
for r,old in zip(lab,legacy):
    match=lk.get(r['code'],{})
    need((r['reference_unit'] or '')==match.get('unit','') and (r['reference_axis'] or '')==match.get('axis','') and r['legacy_system']==old['System'],'axis or unit')
    flags=[{'no_reference_unit':'Reference unit missing','axis_text_differs':'Axis notation differs','scale_or_notation_requires_verification':'Check scale or notation','collection_interval_required':'Check collection interval','absent_from_local_ifcc_snapshot':'Absent in pinned IFCC edition','separate_namespace':'Separate namespace'}[v] for v in r['flags']]
    lab_rows.append([r['code'],issue(r),match.get('label','No matching label in this edition'),r['legacy_system'] or 'Unknown',r['reference_axis'] or 'Unknown',r['reference_unit'] or 'Unknown','\n'.join(flags) or 'No extra flag',r['vector'],r['source_ref'][0],next((x for x in r['source_ref'] if 'definitions.csv' in x),'No match')])
need(sum('no_reference_unit' in r['flags'] for r in lab)==42 and sum('axis_text_differs' in r['flags'] for r in lab)==21,'laboratory flags')
lab_rows.sort(key=lambda r:(r[1]=='Verify local use',r[1],r[0]))
tab('Laboratory','155 search tokens compared with the IFCC snapshot. Flags overlap. A reference unit never verifies the recorded result unit. Do not pool by search group.',
    ['Token','First check','Reference label','Legacy axis','IFCC axis','IFCC unit','All extra checks','Search group','Legacy locator','Reference locator'],
    [116,170,286,127,116,132,215,203,222,228],lab_rows)
term=[
['IFCC-NPU','ifcc-retrieved-2027-01-02','Exact reference lookup only. Treat as a current snapshot.','An exact analysis code still needs local dictionary, role, time, specimen, method and unit evidence. No historical equivalence follows.','config/i25-project/manifest.json'],
['Danish pathology','patoSnoMed-2027-01','DK-PATO lookup by verified event day within inclusive validity dates.','Require a unique match, correct axis, assertion and episode. Keep request, report and receipt dates separate.','docs/I25-project.md'],
['FE14K0','DK-PATO row 797','CSF1R mutation ikke påvist','Short text only. Keep the conflict warning and exclude the conflicting full text. Recheck on edition change.','config/i25-project/decision.json'],
['FE13M0','DK-PATO row 572','CEBPA mutation ikke påvist','Keep the unchanged label. Recheck both codes against replacement editions.','config/i25-project/definitions.csv'],
['SNOMED CT','No project edition','No inference from Danish pathology or a field name.','Require permitted edition, module, version and language, concept identity, active status, assertion and valid date.','docs/I25-rf2.md'],
['SDS and local fields','Source-specific','SDS identifies provenance. A source may contain several vocabularies.','Confirm source dictionary, field semantics, historical revisions and precise namespace. Never infer an international code by appearance.','config/source-map.dalycare73.tsv'],
['SKS and diagnoses','Unverified','Keep procedure, principal diagnosis and supplementary diagnosis roles apart.','Verify the Danish edition, prefix, granularity, bridge and contact episode. Never strip a prefix to force an ICD match.','config/mcl_triangle_treatment_code_mappings.tsv'],
['ATC and local products','Unverified','Separate orders, dispensings, administrations and product identifiers.','Check edition, granularity and source event. Require the exact column and linkage. No inferred exposure or automatic substitution.','config/mcl_triangle_treatment_code_mappings.tsv'],
['Registry values','Registry v2','Use field-specific recognition only. Generic tokens do not prove meaning.','Nine covered fields have recognition aliases. Two more pointers are outside the 217 fields. Preserve exact field, phase and form version.','config/registry-source-mappings.json']]
tab('Terminology','Definitions support local lookup only. Keep source meaning and display authority separate. NPU Terminology is the property of IFCC and IUPAC. Publication site www.labterm.dk.',
    ['Scope','Edition or context','Current interpretation','Condition before use','Local evidence'],[172,203,270,353,245],term)
def situation(r):
    if r[1] in ['Registry fields']:return 'Registry v2 only'
    if r[1] in ['Record identity','Denominators','Attribution','Calendar assignment','Conversion','Cleaning','Repeated results','Band estimates','Joint code cells','Measurement cells']:return 'Partial pilot'
    return 'New gate required'
tab('Disclosure','Proposed controls for D1 to D10. Partial pilot means a fictional check exists. Broader controls still require implementation, testing and separate authority.',
    ['ID','Control','Proposed rule','Required checks','If unresolved','Current coverage','Local evidence'],[74,157,301,302,266,138,223],
    [[r[0],r[1],*r[2:5],situation(r),r[5]] for r in ctrl])

need(sum(r['source_key']!=r['table_name'] for r in smap)==21,'source keys')
reviews={letter+str(j):v for letter,t in zip('ABC',teams) for j,v in enumerate(read(t/'challenge.json')['reviews'],1)}
issues=read(base/'resolutions.json')
need(len(reviews)==39 and set(reviews)=={id for r in issues for id in r[-1].split()},'unreviewed challenge')
tab('Challenges','39 independent checks grouped into 16 findings. A covers field identities, B challenges routes and permissions, C reviews measurement policy. Numbers refer to each challenge file.',
    ['ID','Issue','Finding','Proposed resolution','Checks'],[75,173,342,385,146],issues)
tests=read(base/'rehearsal.json')
need(len(tests)==22,'incomplete rehearsal')
tab('Rehearsal','Fictional data only. Pass means the expected behaviour was reproduced, including known limitations. These checks do not establish target compatibility.',
    ['ID','Fictional check','Result','What it shows','Evidence'],[76,320,110,452,168],[[r['area'],r['test'],'Pass',r['implication'],'rehearse.R'] for r in tests])
need({x[4] for x in p['decisions']}<=set(t['name'] for t in pages),'unknown review sheet')
inputs={}
for source in (a['evidence_sha256'],c['inputs']):
    for path,sha in source.items():
        need(digest(runner/path)==sha,'changed '+path)
        inputs['runner/'+path]=sha
for path in ('docs/I25-project.md','docs/I25-rf2.md','R/i25_terminology.R','R/i25_review_fixture.R','R/run_atlas.R','config/i25-project/decision.json'):
    inputs['runner/'+path]=digest(runner/path)
inputs['NGC-READINESS.md']=digest(base.parent/'NGC-READINESS.md')
for path in [*base.glob('*.R'),*base.glob('*.py'),base/'.work/create.mjs',*teams]:
    if path.is_file(): inputs['policy-review/'+path.name if path.parent==base else 'policy-review/.work/'+path.name]=digest(path)
for path in ([base/(s+'.json') for s in ('adjudicated','controls','principles','resolutions','rehearsal')]+[t/p for t in teams for p in ['challenge.json','proposals.json']]+list(base.glob('team-*/*.py'))):
    inputs['policy-review/'+path.relative_to(base).as_posix()]=digest(path)
out=dict(schema='i25.local.design.review.1',status='HOLD',authority={k:False for k in ('binding','collection','linkage','conversion','deployment','transfer','release')},
    decisions=p['decisions'],pages=pages,inputs=inputs)
def encoded(t):return (json.dumps(t,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode()
target=base/'review.json'
if sys.argv[1:]==['--write']:
    target.write_bytes(encoded(out))
else:
    need(not sys.argv[1:] and target.read_bytes()==encoded(out),'snapshot drift or invalid arguments')
print('HOLD',len(inputs),'inputs',len(reviews),'challenges',[(t['name'],len(t['rows'])) for t in pages])
