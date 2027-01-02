"""Independent A. Draft only. Reconcile shipped metadata, never open any source."""
from pathlib import Path
from collections import Counter, defaultdict
from hashlib import sha256
import csv, json, re

HERE = Path(__file__).absolute().parent
RUN = HERE.parents[1]/"runner"
CONFIG = RUN/"config"
inputs = {}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    raw = path.read_bytes()
    inputs[path.relative_to(RUN).as_posix()] = sha256(raw).hexdigest()
    return raw.decode("utf-8-sig")


def tab(name):
    data = read(CONFIG/name).splitlines()
    return list(csv.DictReader(data, delimiter="\t" if name.endswith(".tsv") else ",", strict=True))


def rule(line):
    key, use, gate = line.split("|")
    return key, (use,gate)


# Metadata-only scope. Keep every selection explicit, including unavailable and redundant roles.
ROUTES = dict(map(rule, """patient|Demographic anchor only|Confirm population grain, birth and follow-up event definitions. Exclude identifiers and exact dates.
RKKP_CLL|Separate registration, treatment and recurrence forms|Resolve response-date typing and embedded cytogenetics. Confirm form versions and person key.
RKKP_LYFO|Keep each registry phase and regimen slot separate|Review form versions, treatment anchors and histology dictionary. Do not equate regimen and dose.
RKKP_DaMyDa|Distinguish planned, primary, maintenance and follow-up forms|Validate registry form versions, person key and dated measurement context by phase.
SP_AdministreretMedicin|Seek an administration event and medication identifier|Verify given versus withheld doses, corrections, product vocabulary, record grain and actual administration time.
SP_OrdineretMedicin|Investigate order-level medication classifications|Separate order interval, cancellation, dispensing and administration. Resolve competing code columns.
SP_ADT_haendelser|Classify admission, discharge and transfer events|Confirm episode and movement grain, corrections, timestamps and overlap with national admissions.
SP_AlleProvesvar|Review local test component identity before any NPU crosswalk|Verify component vocabulary, exact NPU field if present, sample key and final result status.
SP_Behandlingsniveau|Inspect structured treatment-level categories|Confirm meaning and validity interval. Exclude notes and distinguish decisions from administered treatment.
SP_BilleddiagnostikeUndersoegelser_Del1|Investigate structured imaging examination or order codes|Resolve study versus order grain and part boundaries. Exclude free text.
SP_BilleddiagnostikeUndersoegelser_Del2|Investigate structured imaging study or procedure codes|Verify study key, report versions and overlap with part one. Exclude narrative.
SP_Behandlingsplaner_Del1|Seek structured plan identity, status and version|Keep intentions separate from administrations and part two. Verify revision grain.
SP_Bloddyrkning_Del1|Inventory order and specimen structure|Identify sampling time, specimen grain and overlap across all four parts.
SP_Bloddyrkning_Del2|Inventory structured culture classifications|Identify parent and result keys, corrections and part coverage. Avoid cross-part sums.
SP_Bloddyrkning_Del3|Inspect structured organism or result fields if present|Determine isolate versus sample grain and part relationships. Do not assume one result per sample.
SP_Bloddyrkning_Del4|Check structured result or susceptibility fields if present|Verify organism, method, result scale and independence from the other parts.
SP_ITAOphold|Review critical-care stay categories and intervals|Confirm start, discharge and overlap with hospital episodes. Avoid double-counting transfers.
SP_Journalnotater_Del1|Keep note content excluded|Only separately authorised structured metadata could be considered. Exclude narrative and copied identifiers.
SP_SocialHX|Review only defined structured categories|Verify collection context and sensitive-category limits. Exclude free text and unverified labels.
SP_VitaleVaerdier|Pair each exact descriptor with one value representation|Confirm measurement time, person and device context. Avoid counting raw and cleaned copies twice.
SDS_t_adm|Review legacy admission-level diagnosis role|Verify primary versus supplementary role and diagnosis time separately from admission.
SDS_forloeb|Review pathway classifications and intervals|Establish episode grain and start versus end semantics before using pathway codes.
SDS_kontakter|Review contact-level action diagnosis|Verify assertion, contact identity and whether contact start is an acceptable time proxy.
SDS_t_sksopr|Seek a legacy operation code and procedure date|Confirm exact SKS field, edition, primary role and identity rules independently of supplementary procedures.
SDS_t_sksube|Review supplementary procedure codes separately|A legacy route requires a bridge. Hold without separately authorised unique attribution.
SDS_t_diag|Identify diagnosis code and diagnosis-type fields together|Verify primary, supplementary and excluded roles. Do not reuse the admission field without evidence.
SDS_t_udtilsgh|Inspect structured discharge or transfer categories|Require event semantics and a reviewed classification. Do not infer death or a procedure.
SDS_procedurer_kirurgi|Review surgical procedure codes and status|Establish SKS edition, performed event, cancellations and overlap with older procedure tables.
SDS_procedurer_andre|Review non-surgical procedure codes separately|Confirm procedure grain, status, code edition and overlap. Never default to the surgical code field.
SDS_diagnoser|Review contact diagnoses only with role and event semantics|A contact bridge is unresolved. Creation time alone cannot establish clinical onset.
SDS_resultater|Seek structured result type and classification|Confirm scale, source and units. Do not infer laboratory NPU membership from the table name.
SDS_koder|Reference helper only|Verify vocabulary version, language, validity and unique mapping. Never use as an event denominator.
SDS_organisationer|Review organisational metadata only|Confirm organisational vocabulary and time validity. Exclude facility-level breakdowns absent separate permission.
SDS_epikur|Quarantine the text versus prescription interpretation|Source map says ClinicalText but an endpoint map suggests ATC. Resolve identity independently of EKOKUR.
SDS_indberetningmedpris|Separate reported medication code and timing roles|Verify administration versus order, status, code edition and overlap with other medication reports.
SDS_pato|Review Danish pathology codes on their own axis|Confirm assertion, specimen and event day. Keep multiple codes per specimen separate from patient events.
SDS_t_tumor|Separate tumour diagnosis, morphology and topography|Confirm registry edition, lesion grain and event timing. Do not borrow pathology labels.
SDS_lab_forsker|Review the laboratory analysis code and exact namespace|Confirm IFCC versus local identifiers, analyte context, specimen, units and status before summaries.
SDS_t_dodsaarsag_2|Separate underlying and contributing death-cause roles|Require literal code columns and dated classification before considering coding or year summaries.
t_dalycare_diagnoses|Review derived diagnosis lineage|Reconcile inherited diagnosis codes, status, dates and overlapping source populations.
view_diagnosses_all|Retain literal view spelling for structural comparison|Verify lineage and overlap with other diagnosis resources. No independent event counting.
view_diagnoses_all_hosp_region|Assess derived region dimensions at schema level|Verify lineage. Do not release geographic cross-tabs or duplicate diagnosis counts.
view_dalycare_diagnoses|Assess derived diagnosis provenance at schema level|Resolve shared aliases and underlying grain. No independent event counting.
view_date_death|Inspect death-date derivation only|Verify source choice and outcome definitions. Exclude exact dates.
view_date_followup|Inspect follow-up derivation only|Separate follow-up boundaries from deaths and exposure endpoints.
view_true_date_death|Inspect reconciled death-date derivation only|Confirm precedence and provenance. The source name alone gives no authority.
view_patient_table_os|Inspect survival derivation only|Review index, censoring and outcome definitions independently. No person-level output.
view_create_patient_table|Review patient-view inputs and grain only|Check overlap with demographic backbone. No duplicate denominator.
diagnoses_all|Review combined diagnosis backbone|Reconcile contributing sources, editions, dates and deduplication before any union.
EKOKUR|Keep the prescription candidate distinct from Epikur|Require exact provenance for the historical alias and resolve overlap. Never infer administration.
t_mikro|Exclude pathology microscopy narrative|Permit no text mining. Require separate authority even for extracted structured codes.
t_konk|Exclude pathology conclusion narrative|Keep text out of evidence and candidate lists. No inference from descriptions.
forloebsmarkoerer|Review pathway marker role and event sequencing|Verify classification edition, occurrence versus registration dates and repeat markers.
Aktive_Problemliste_Diagnoser|Review problem-list codes and active status|Confirm vocabulary and onset separately from listing time. Do not replace discharge diagnoses.
Behandlingskontakter_diagnoser|Review encounter diagnosis roles|Confirm role, coding system, status and encounter time. Reconcile with national records.
Behandlingsplaner_del2|Review structured treatment-plan continuations|Confirm version and overlap with part one. Exclude narrative and inferred administration.
Flytningshistorik|Assess structure only for sensitive location history|Exclude location identifiers, precise dates and unapproved geography.
Journalnotater_del2|Exclude second-part note content|Verify metadata-only authority and partition logic before reconsidering any category.
SP_PatientInfo|Review anthropometric fields separately|Check whether values are snapshots, measured or derived. Do not attach annual dates to undated snapshots.
microbiology_analysis|Seek test classification, sample context and version|Verify assay identity and final status. Reconcile related culture and microscopy results.
microbiology_culture|Seek structured specimen and culture outcomes|Distinguish specimens and isolates. Do not infer infection from a category.
microbiology_culture_resistance|Review agent and susceptibility classifications separately|Verify scale, method, breakpoint version and isolate grain. Keep categorical and quantitative results apart.
microbiology_microscopy|Review structured microscopy classifications|Verify specimen identity and final status. Exclude free text.
biochemistry|Review analyte and unit field metadata|Require independently verified coding namespace and values. Reconcile laboratory overlap before pooling.
IGHVIMGT|Review assay vocabulary and version only|Exclude sequences and granular genetic data. Require explicit permission for any classification.
Flowcytometry|Review marker-panel structure only|Require method, gating context, specimen, units and sensitivity assessment.
FISH|Locate proposed embedded fields in the CLL parent|Confirm parent columns and assay semantics. No standalone table, independent population or automatic field reuse.
CLLPANEL_WIDE|Review a restricted list of panel fields only|Exclude granular genetic details. Verify version and meaning of each call and untested state.
BIOBANK_SAMPLES|Review specimen category metadata|Confirm sample versus aliquot grain. Exclude identifiers and individual collection dates.
CLL_TREAT|Review curated treatment indicator provenance|Require derivation rules and overlap reconciliation. Do not equate cohort flags with doses.
MM_TREAT_DARA|Review curated treatment timing evidence|Verify initiation versus eligibility, upstream steps and overlap with medication events.
CLL_TREAT_IBRUTINIB|Review separate curated treatment flags|Verify derivation, cohort scope, dates and overlap. Never count cohort flags as individual doses.
DANRICHT|Keep the manual resource out of automatic collection|Require separately authorised file provenance, version, layout, custody and disclosure review.""".splitlines()))

MAP = tab("source-map.dalycare73.tsv")
INDEX = {x["table_name"]:x for x in MAP}
CANON = {x["canonical_resource_id"]:x for x in tab("canonical-dalycare-resources-64.tsv")}
check(len(MAP)==len(INDEX)==len(ROUTES)==73 and set(ROUTES)==set(INDEX),"Changed source selection")
CANONICAL = [r['canonical_resource_id'] for r in MAP if r['canonical_resource_id']]
check(len(CANONICAL)==len(set(CANONICAL))==len(CANON)==64 and set(CANONICAL)==set(CANON),"Canonical identities changed")
META = json.loads(read(CONFIG/"i25-project/manifest.json"))
check(inputs["config/i25-project/manifest.json"]=="55909c97c233fffcce4965a30c2256dc6aa511bb92887aedffee059f5fcd1dae","Review new terminology release first")
check(META["observations"]=="not_collected" and META['local_mapping']=="unapproved","Unexpected authority")
SCRIPTS={k:read(RUN/"R"/k).splitlines() for k in ["semantic_dictionary.R","clinical_readiness.R","i25_reference_bindings.R","npu_dictionary.R","mcl_triangle_counts.R","db_profile.R"]}
for name,line,token in [("semantic_dictionary.R",1047,"analysiscode"),("semantic_dictionary.R",1048,"component"),
    ("semantic_dictionary.R",3190,"Reg_WHOHistologikode1"),("semantic_dictionary.R",3616,"Beh_Responsevaluering_dt"),
    ("semantic_dictionary.R",3621,"FU_Doedsaarsag"),("clinical_readiness.R",68,"meas_value"),
    ("i25_reference_bindings.R",35,"IFCC-NPU"),("npu_dictionary.R",84,"analysiscode"),
    ("mcl_triangle_counts.R",1161,"d_rekvdato"),("db_profile.R",922,"SDS_lab_forsker")]:
    check(token in SCRIPTS[name][line-1],"Potential evidence drift")

# Never include raw token sets or examples of source observations.
B = {}
def add(source,field,role,system,evidence,decision,assertion,*,person="",date="",unit="",state="field_candidate",phase=""):
    key=(source,field)
    check(source in INDEX and key not in B and field.strip()==field and field and not re.search(r'[\n;]',field),"Invalid or duplicate binding")
    B[key]=dict(source=source,field=field,role=role,system=system,edition=META["editions"].get(system,""),
        person_key=person,record_key="",event_date=date,assertion=assertion,unit=unit,privacy="Withhold all outputs",
        state=state,evidence=evidence,decision=decision,phase=phase,approved=False,collection_authorised=False)

REG=json.loads(read(CONFIG/"registry-summary-policy-v2.json"))['fields']
LOOKUPS=json.loads(read(CONFIG/"registry-source-mappings.json"))['records']
LOOKUP={(r["table_name"],r["source_column"]) for r in LOOKUPS}
MEAS=tab("public-measurement-policy.csv")
MEAS_REF={(r["table_name"],r["column_name"]):i for i,r in enumerate(MEAS,2)}
check(len(MEAS_REF)==len(MEAS)==44 and len(LOOKUP)==11 and len(REG)==217,"Registry revision changed")
check(all(r['reviewed']=='FALSE' and not r['person_key'] for r in tab("registry-summary-person-keys.example.csv")),"Review example-key changes")
for i,r in enumerate(REG,1):
    source,field=r["table_name"],r["source_column"]
    key=source,field
    evidence=f"config/registry-summary-policy-v2.json fields[{i}]"
    if r['kind']=='numeric':
        check(key in MEAS_REF,"Numeric field lacks its display policy")
        add(source,field,"measurement","",evidence+f" + config/public-measurement-policy.csv row {MEAS_REF[key]}",
            "Confirm unit, numeric meaning, method, specimen, sampling time, repeated-event grain and comparability.",
            "Confirm final usable reading, censoring, invalid and sentinel handling.",phase=r["phase"],unit="Unverified")
    elif field=="Beh_Responsevaluering_dt" and source=="RKKP_CLL":
        add(source,field,"date_review","",evidence+" + R/semantic_dictionary.R:3616",
            "Resolve conflict between categorical policy and date definition. Exclude from code inventory.",
            "Require date role, precision and event identity.",state="blocked_type",phase=r["phase"])
    else:
        check(r['kind']=="categorical" and (key in LOOKUP)==(r['mapping_status']=="local_reviewed_recognition"),"Unexpected categorical authority")
        if key in LOOKUP:evidence+=" + config/registry-source-mappings.json scoped pair"
        add(source,field,"classification","Local registry",evidence,
            ("Recheck local recognition against the specific form version. No authority for new counts." if key in LOOKUP
             else "Obtain the exact field-specific value dictionary and form version before classification."),
            "Confirm assertions and distinguish missing, unknown, planned and completed states.",phase=r["phase"])
for key in sorted(LOOKUP-B.keys()):
    check(key[0]=="RKKP_LYFO" and key[1] in ("subtype","FU_LeverPatienten"),"Unexpected extra registry pointer")
    add(*key,"classification","Local registry","config/registry-source-mappings.json scoped pair",
        "Confirm form, coding authority and explicit eligibility outside the 217-field policy.",
        "Separate raw status from diagnosis or vital outcome.",state="outside_policy")
for k in sorted(MEAS_REF.keys()-B.keys()):
    check(k[0]=="SP_PatientInfo","Unexpected extra measure")
    add(*k,"measurement","",f"config/public-measurement-policy.csv row {MEAS_REF[k]}",
        "Verify source unit and snapshot date. Keep derived and measured variables separate.",
        "Confirm measured or derived status and applicability.",unit="Unverified")
for field in ("Reg_WHOHistologikode1","Reg_WHOHistologikode2","Rec_WHOHistologikode"):
    add("RKKP_LYFO",field,"classification","Local histology","R/semantic_dictionary.R:3190",
        "Obtain the registry edition. Do not infer national pathology coding or a diagnosis.",
        "Confirm slot and form phase. Separate registration from recurrence.")
add("RKKP_CLL","FU_Doedsaarsag","cause_of_death","Local registry","R/semantic_dictionary.R:3621",
    "Verify the follow-up cause vocabulary and coding role. Do not infer ICD-10.",
    "Review attribution and distinguish recorded cause from verified underlying cause.")
for field in ("meas_value","meas_value_clean","numericvalue"):
    add("SP_VitaleVaerdier",field,"measurement","Local descriptor","R/clinical_readiness.R:68-69",
        "Pair only with exact displayname. Select one representation per reading after source and unit validation.",
        "Confirm device, method, observation time, quality and correction state.",unit="Unverified")
add("SDS_lab_forsker","analysiscode","laboratory","IFCC-NPU","R/semantic_dictionary.R:1047,1299 + R/npu_dictionary.R:79-85",
    "Confirm unique field and namespace. Current snapshot only for literal NPU codes. Keep DNK and local identifiers apart.",
    "Review final versus corrected, cancelled and non-result states.",unit="Require result-level evidence")
add("SP_AlleProvesvar","component","laboratory","Local component","R/semantic_dictionary.R:1048,1280",
    "Confirm whether this is a name or code. Prohibit NPU assignment without a separate approved crosswalk.",
    "Check specimen and final status before interpreting any component.",unit="Require result-level evidence",state="blocked_namespace")
add("SDS_pato","c_snomedkode","pathology","DK-PATO","config/mcl_triangle_count_value_mappings.tsv scoped pair + R/mcl_triangle_counts.R:1161",
    "Select one justified coding event day. Exact dated DK-PATO only. Never substitute SNOMED CT.",
    "Distinguish negative, positive, uncertain, cancelled and amended reports. A label is not a patient finding.",
    person="patientid",date="d_rekvdato | d_svardato | date_received")
check(any(r['resource_id']=='SDS_pato' and r['field']=='c_snomedkode' for r in tab("mcl_triangle_count_value_mappings.tsv")),"Pathology code changed")
check(any(r['resource_id']=='SDS_pato' and r['person_key_column']=='patientid' and set(r['date_columns'].split(';'))=={'d_rekvdato','d_svardato','date_received'} for r in tab("mcl_triangle_person_date_mapping.tsv")),"Pathology provenance changed")
for i,r in enumerate(tab("mcl_triangle_toxicity_source_mapping.tsv"),2):
    s=r['source_id']
    ambiguous=s=='SDS_diagnoser'
    primary=s in ('SDS_t_adm','SDS_kontakter')
    add(s,r["code_column"],"primary_diagnosis" if primary else "diagnosis_role_review","DK diagnosis candidate",
        f"config/mcl_triangle_toxicity_source_mapping.tsv row {i}",
        ("Do not use creation time for clinical onset. Hold until the contact relationship is independently authorised." if ambiguous
         else "Verify Danish diagnosis edition and exact role. Review contact or episode anchor independently of onset."),
        "Verify confirmed, tentative, refuted and supplementary roles. No endpoint inference.",
        person=r['person_key_column'],date="" if ambiguous else r["date_columns"],
        state="blocked_bridge" if ambiguous else "blocked_lineage" if s in ("t_dalycare_diagnoses","diagnoses_all") else "field_candidate")
for i,r in enumerate(tab("mcl_triangle_treatment_code_mappings.tsv"),2):
    s=r["canonical_source_id"]
    if s=="SDS_ekokur":
        s="EKOKUR"
        check(r['canonical_source_id'] in INDEX[s]['known_aliases'].split(';'),"Unconfirmed alias")
    for field in r["code_column"].split(";"):
        evidence=f"config/mcl_triangle_treatment_code_mappings.tsv row {i}"
        date=r["date_columns"].replace(';',' | ')
        if (s,field) in B:
            b=B[s,field]
            b.update(person_key=r["person_key_column"],event_date=date,
                     evidence=b["evidence"]+" + "+evidence,
                     decision="Keep the local form field distinct from ATC. Verify regimen slot, start time, phase and form edition.")
            continue
        if s=="SDS_t_sksube":
            role,state,system="procedure","blocked_bridge","SKS"
            decision="Confirm procedure day and authorised attribution. A legacy bridge cannot supply a direct person or event key."
            assertion="Confirm performed versus planned, supplementary and cancelled roles."
        elif s=="CLL_TREAT_IBRUTINIB":
            role,state,system="classification","blocked_lineage","Local curated"
            decision="Verify derivation, overlap, timing and flag semantics independently of regimen and drug codes."
            assertion="Cohort membership does not establish exposure."
        else:
            role,state,system="medication","field_candidate","ATC"
            decision="Verify the exact ATC edition, field granularity, distinct product and prescription grain."
            if s in ("SDS_epikur","EKOKUR"):
                state="blocked_identity"
                decision="Resolve Epikur versus EKOKUR provenance and overlap. A legacy medication pointer cannot override conflicting metadata."
            elif s=="SP_OrdineretMedicin":
                state="blocked_competing_fields"
                decision="Confirm which field carries which ATC level. Never pool competing columns or count orders as administrations."
            elif s=="SDS_indberetningmedpris":
                decision="Verify ATC edition and choose the correct order or administration date for each role. Never coalesce both."
            assertion="Confirm order, dispensing or administration role, cancellation and corrections."
        add(s,field,role,system,evidence,decision,assertion,person=r["person_key_column"],date=date,state=state)

# Duplicate aliases trigger a conflict flag, never a join or shared denominator.
aliases=defaultdict(set)
for r in MAP:
    for a in [r['table_name'],*r['known_aliases'].split(';')]:
        if a.strip(): aliases[a.strip().casefold()].add(r['table_name'])
collisions=defaultdict(set)
for group in aliases.values():
    for s in group:collisions[s].update(group-{s})

sources=[]
for i,r in enumerate(MAP,2):
    s=r["table_name"]
    use,gate=ROUTES[s]
    fields=[b for b in B.values() if b['source']==s]
    state="field_candidate" if fields else "route_only"
    route="canonical"
    if r['source_map_role']=="helper_table":route,state="helper","reference_only"
    elif r['resolver_type'] in ("embedded_fields","manual_file"):route,state=r['resolver_type'],"blocked_special"
    elif r['profile_mode']=="schema":route,state="view","schema_only"
    elif r['source_map_role_secondary']=="derived_view" or s=="diagnoses_all":route,state="derived backbone","blocked_lineage"
    elif s in ("SDS_epikur","EKOKUR"):state="blocked_identity"
    elif s in ("t_mikro","t_konk","Journalnotater_del2","SP_Journalnotater_Del1","Flytningshistorik"):state="exclude_content"
    elif fields and all(x['state'].startswith("blocked") for x in fields):state=fields[0]['state']
    sources.append(dict(source=s,domain=r['domain'],canonical=r['canonical_resource_id'],mode=r['profile_mode'],
        route=route,state=state,recommendation=use,blocker=gate,evidence=f"config/source-map.dalycare73.tsv row {i}",
        extra_validation=r['requires_production_validation']=="TRUE",field_candidates=len(fields),
        alias_overlap=" | ".join(sorted(collisions[s])),approved=False,collection_authorised=False))
check(len({(v['source'],v['field']) for v in B.values()})==len(B),"Repeated field identity")
check(sum(bool(x['alias_overlap']) for x in sources)==9 and sum(x['extra_validation'] for x in sources)==22,"Changed source authority")
check(all(not x['record_key'] and (not x['edition'] or x['system'] in META['editions']) for x in B.values()),"Unverified evidence")
check(sum(b['role']=='measurement' for b in B.values())==47,"Measurement scope changed")
bindings=sorted(B.values(),key=lambda x:(list(INDEX).index(x["source"]),x["field"]))
for i,b in enumerate(bindings,1):
    b['id']=f"A{i:03}"
    check(not b["approved"] and not b["collection_authorised"] and b['evidence'],"Approval drift")
summary=dict(selected=len(sources),distinct_canonical_ids=len(CANONICAL),noncanonical=9,extra_validation=22,
    overlapping_alias_rows=sum(bool(s['alias_overlap']) for s in sources),binding_rows=len(bindings),
    sources_with_candidates=sum(bool(s["field_candidates"]) for s in sources),
    sources_by_state=dict(Counter(s["state"] for s in sources)),
    bindings_by_role=dict(Counter(s["role"] for s in bindings)),
    bindings_by_state=dict(Counter(s["state"] for s in bindings)),
    approved=0,record_keys_verified=0,person_keys_verified=0)
output=dict(schema="i25.review.source-proposals.a.1",guards=dict(review_only=True,live=False,collection_authorised=False,
    release_authorised=False,role_labels="Draft suggestions only. Unsupported roles require separate decisions.",
    dates="Alternatives separated by | are unconfirmed. Never choose by order or coalesce.",
    keys="Every proposed person key comes from an endpoint-specific pointer only. No record keys verified.",
    temporal="No source rule dates assigned. A reference edition does not establish source validity.",
    systems="Only IFCC-NPU and DK-PATO have a project display edition. Other names are proposals only.",
    blanks="Empty cells are unresolved or not applicable. Never treat a blank as permission.",
    provenance="All evidence rows and fields use one-based indexing. Header rows count in delimited files."),
    summary=summary,sources=sources,bindings=bindings,evidence_sha256=inputs)
raw=(json.dumps(output,ensure_ascii=False,indent=2)+"\n").encode()
target=HERE/"proposals.json"
if target.exists():
    check(target.read_bytes()==raw,"Do not overwrite a changed proposal")
else:
    target.write_bytes(raw)
print(summary)
print("Draft SHA-256",sha256(raw).hexdigest())
