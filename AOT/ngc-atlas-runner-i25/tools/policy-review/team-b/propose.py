"""Independent static I25 proposal. No observed values, credentials or runtime access.
Run with python -B propose.py from this directory. Writes only the local review JSON.
"""
from pathlib import Path
import csv, io, json, hashlib, collections
HERE = Path(__file__).absolute().parent
BASE = HERE.parents[1] / "runner"
CONFIG = BASE/"config"
PINS = {
"source-map.dalycare73.tsv":"62202c995d7d6ecc6193f76e072c387590f6f74dce774974940f76a1be275e47",
"canonical-dalycare-resources-64.tsv":"9c843c1d3dd0fbb5656dc00f05cc2d6e0558bc608d95cc8d30216eed5d93c1ad",
"registry-summary-policy-v2.json":"e7081b6a126f6c8935ec0b0f5e60a77689fb43fe542024a2be6de8fed6e5acfd",
"registry-summary-person-keys.example.csv":"1092ed3c8ea3e524fc9d5ed10bf37e0a3beffccbd62cc5ca1f9dfe4db405ee31",
"mcl_triangle_person_date_mapping.tsv":"a5bfe52139af874c86651c616c67eb366ba01f3cf6d98d4cd31b9ab929b169ee",
"mcl_triangle_toxicity_source_mapping.tsv":"07e5edf293802719e8ad1244eca78c18046ffc10f6534e254dfe08505bea71ae",
"mcl_triangle_treatment_code_mappings.tsv":"9a9654ef7fb32f296dd4f1d1a51ae6da20f35c21121830564bfee1c17a6844c1",
"public-measurement-policy.csv":"9ab7fe19e70fc2e8aec0727c799a232ccc28c7337b877ceab1dc1b082b67fe21"}
def need(ok):
    if not ok:
        raise ValueError("Static evidence changed or a proposal check failed. Review before rebuilding.")

def read(fname):
    data=(CONFIG/fname).read_bytes()
    need(hashlib.sha256(data).hexdigest()==PINS[fname])
    decoded=data.decode("utf-8-sig")
    if fname.endswith(".json"):return json.loads(decoded)
    return list(csv.DictReader(io.StringIO(decoded),delimiter="\t" if fname.endswith(".tsv") else ",", strict=True))

MAP,CANON,POLICY,EXAMPLE,PERSON,TOX,TREAT,NUMERIC=PINS
source=read(MAP)
canon={r["canonical_resource_id"]:i for i,r in enumerate(read(CANON),2)}
regs=read(POLICY)["fields"]
keys=read(EXAMPLE)
prior=read(PERSON)
tox=read(TOX)
treat=read(TREAT)
measures=read(NUMERIC)
need(len(source)==len({r["table_name"] for r in source})==73)
names={r["canonical_resource_id"] for r in source if r["canonical_resource_id"]}
need(names==set(canon) and len(canon)==64 and sum(bool(r["canonical_resource_id"]) for r in source)==64)
need(len(keys)==6 and all(not k["person_key"] and k["reviewed"]=="FALSE" for k in keys))
need(len(regs)==len({(r["table_name"],r["source_column"]) for r in regs})==217)
num={(r["table_name"],r["source_column"]) for r in regs if r["kind"]=="numeric"}
display={(r["table_name"],r["column_name"]) for r in measures}
need(len(num)==41 and len(display)==44 and num<display and {s for s,k in display-num}=={"SP_PatientInfo"})
need(len([r for r in regs if r["kind"]=="categorical" and r["mapping_status"]=="local_reviewed_recognition"])==9)
need(prior[1]["treatment_start_date_column"]=="date_birth" and prior[2]["treatment_start_date_column"]=="d_diagnosedato" and prior[3]["treatment_start_date_column"]=="d_rekvdato")
need(tox[4]["person_key_column"]=="" and tox[4]["linkage_confidence"]=="requires_bridge")
need(treat[7]["bridge_source_key_column"]=="v_recnum" and treat[7]["bridge_key_column"]=="k_recnum")
# Fixed numbers refer to shipped map records, including header. Hash above prevents shifts.
profiles={}
def propose(lines,family,scope,fields,grain,time,risk):
    for line in lines:
        need(line not in profiles)
        profiles[line]=(family,scope,fields,grain,time,risk)

propose([2],"Identity","Denominator context only","No observation field","Single eligible person","No treatment date. Birth is demographic only.","No cohort linkage or exact dates.")
propose([3,4,5],"Registry","Separate categorical and numeric semantics by form and phase","Policy fields only","Form, phase and valid revision","Use a phase-specific event anchor.","Never collapse repeated forms across phases.")
propose([6],"Medication","Administration evidence only","Locate administered product and action status","Administration action and correction","Actual administration time","Exclude cancelled or chart-only actions. Orders do not establish exposure.")
propose([7],"Medication","Order evidence only","atc and atc5 require separate review","Order and version","order_start_time and order_end_time are boundaries.","Never equate an order with administration or sum two ATC columns.")
propose([8,58],"Encounter","Administrative movements only","Locate event class and encounter reference","Movement event","Actual movement time","Transfer is not a new admission. Preserve cancelled movements.")
propose([9,39,65],"Laboratory","Identify the native test dictionary before mapping","Check a unique NPU-like code field, value, unit and result status","Result, specimen, analyte and revision","Collection time, with reporting time separate","Keep native identifiers and overlapping laboratory feeds separate.")
propose([10],"Care context","Treatment-level status only","Locate structured status and end reason","Status interval","Effective interval","Care intensity cannot identify a drug or procedure.")
propose([11,12],"Imaging","Investigate modality and procedure identifiers","Structured investigation code only","Investigation and correction","Performance time","Resolve order versus completion and partition duplication. Exclude narrative.")
propose([13,57],"Treatment plan","Intended treatment only","Locate structured regimen and plan status","Plan and version","Planned effective time","Keep intentions separate from administrations and reconcile parts.")
propose([14,15,16,17],"Blood culture","Establish partition grain before any counting","Locate specimen, isolate, test and interpretation roles","Specimen, isolate and test","Specimen collection time","Do not add counts across parts or equate testing with infection.")
propose([18],"ICU","Stay context only","Locate stay status and setting","Episode and revision","Start and end of stay","Resolve spanning stays and transfers before any annual split.")
propose([19,59],"Notes","Metadata only","No content or fragments","No event extraction","No annual split","No narrative scan, free-text export or date recovery.")
propose([20],"Social history","Metadata only","No narrative or structured exposure binding","No event extraction","No annual split","Sensitive domain needs separate controlled vocabulary and purpose.")
propose([21],"Vitals","Select a reviewed descriptor and one result field","displayname with meas_value, meas_value_clean or numericvalue separately","Reading, descriptor, encounter and revision","Measurement time","Prevent triple counting of parallel value representations.")
propose([22],"Diagnosis","Admission diagnosis context","c_adiag","Admission with diagnosis role","d_inddto anchors admission only.","Do not infer onset or sum with contact diagnoses.")
propose([23],"Encounter","Pathway context","Locate pathway and status roles","Care pathway","Pathway start and end","No patient join through an unverified pathway identifier.")
propose([24],"Diagnosis","Contact diagnosis context","aktionsdiagnose","Contact with diagnosis role","dato_start anchors contact only.","Confirm diagnosis role and corrections before any comparison.")
propose([25,26,29,30],"Procedure","Confirm national procedure system and role","Identify operation code, role and status","Performed procedure, code slot and revision","Procedure performance time","Check episode bridge and overlaps across generations. No code prefix inference.")
propose([27,31],"Diagnosis","Review principal and supplementary diagnosis roles separately","Identify exact diagnosis token and role","Diagnosis assignment per episode and slot","Clinical diagnosis assignment date","No positive diagnosis inferred from administrative coding or cancellation.")
propose([28],"Encounter","Discharge or transfer context only","Locate discharge role and destination type","Discharge event","Effective discharge time","Do not release institution IDs or classify destination as a diagnosis.")
propose([32],"Result context","Resolve result type before coding","Locate result class, representation and status","Result and revision","Effective result time","No automatic laboratory or numerical interpretation.")
propose([33],"Helper","Reference metadata only","Validate dictionary edition and validity separately","No patient event","Dictionary validity only","Exclude from patient denominators.")
propose([34],"Organisation","Reference metadata only","No observation field","No patient event","Organisation validity only","No institution-level frequencies or geographic inference.")
propose([35],"Conflicted domain","Reconcile the source identity first","Legacy atc mapping conflicts with the configured domain","Unknown until identity resolved","Do not reuse eksd until source is confirmed.","Do not parse text or infer a medication event.")
propose([36],"Medication","Review drug reporting role","c_atc with version and assertion","Reported medication event and version","Keep d_ord_start and d_adm separate.","Verify order or administration semantics. Exclude prices.")
propose([37],"Pathology","Danish pathology classification only","c_snomedkode with an explicit axis","Request, specimen, diagnosis slot and revision","Distinguish d_rekvdato, d_svardato and date_received.","No SNOMED CT inference, case assertion or extraction from narrative.")
propose([38],"Tumour","Separate tumour characteristics and diagnosis","Locate morphology, topography and classification versions","Tumour registration and revision","d_diagnosedato may denote diagnosis only.","Do not use age as a date or diagnosis as treatment start.")
propose([40],"Mortality","Review underlying and contributing causes separately","Identify each cause slot, role and edition","Death registration and cause slot","Death date after adjudication","No exposure timing from coding date. Protect rare causes.")
propose([41,50],"Diagnosis overlap","Reconcile diagnosis lineages before any count","diagnosis requires code-system and role proof","Original diagnosis assignment","date_diagnosis requires semantic confirmation.","Exclude pooled counts with the underlying sources or alternate views.")
propose([42,43,44,45,46,47,48,49],"Derived view","Respect the configured schema-only mode","No event or value binding","No independent census","No event date","Exclude all view-derived counts and overlap comparisons.")
propose([51],"Medication","Resolve legacy medication source alias","atc is a lead only if alias is verified","Prescription or dispensing event","Verify eksd after source resolution.","Confirm event semantics. Prescription does not establish ingestion.")
propose([52,53],"Pathology text","Metadata only","No microscopy or conclusion text","No person bridge","No annual split","No text search or linkage through pathology administrative keys.")
propose([54],"Care markers","Classification context","Locate marker and role","Pathway marker and revision","Marker effective time","A marker is not a procedure or diagnosis.")
propose([55],"Problem list","Review active or historical problem status","Locate diagnosis system, assertion and status","Problem and version","Onset, entry and resolution separately","Active listing does not establish incident diagnosis.")
propose([56],"Diagnosis","Review encounter diagnosis roles","Locate encounter, diagnosis system and assertion","Contact and code slot","Clinical assignment time","Reconcile against other encounter diagnosis sources.")
propose([60],"Demographic measures","Separate anthropometric fields","Review listed fields separately","Measurement or snapshot with provenance","Measurement time required for annual distributions","Distinguish calculated and recorded values. No derived BMI fallback.")
propose([61,62,63,64],"Microbiology","Separate analysis, culture, susceptibility and microscopy","Locate controlled test, specimen, organism and result roles","Specimen, test and isolate as applicable","Specimen collection time","Resolve nested results and cross-source overlap before counting.")
propose([66,67,69],"Specialist assay","Specialist review of assay, panel and representation","No sequence, variant string or unreviewed result binding","Specimen, assay version and target","Specimen collection time","Withhold rare molecular or phenotype strata and raw identifiers.")
propose([68],"Embedded assay","Resolve evidence within the host registry only","Confirm the host field and distinguish test status from finding","No independent FISH event stream","Host-specific test time only","No standalone collection, duplicate cohort or positivity inference.")
propose([70],"Biobank","Metadata only","No specimen identifiers or linkage","No event extraction","No annual split","Do not infer available specimens or cohort membership.")
propose([71,72,73],"Curated treatment","Resolve derivation and drug-event definition","Identify curated exposure rule and underlying grain","Curated treatment episode","Validate drug-specific initiation time","Do not pool derived treatment episodes with prescribing or administration.")
propose([74],"Manual resource","Respect manual skip","No file access or extraction","No event extraction","No annual split","Separate provenance and manual approval required.")
need(set(profiles)==set(range(2,75)))

static = {
 2:[(PERSON,"3")],3:[(TREAT,"10")],4:[(PERSON,"2"),(TREAT,"2-4")],7:[(TREAT,"6")],
 9:[("R/npu_dictionary.R","79-85")],21:[("R/clinical_readiness.R","58-75")],
 22:[(TOX,"4")],24:[(TOX,"5")],26:[(TREAT,"9")],31:[(TOX,"6")],
 35:[(TREAT,"7")],36:[(TREAT,"5")],37:[(PERSON,"5"),("R/mcl_triangle_counts.R","1475")],
 38:[(PERSON,"4")],39:[("R/npu_dictionary.R","79-85")],41:[(TOX,"2")],50:[(TOX,"3")],
 51:[(TREAT,"8")],60:[(NUMERIC,"43-45")],65:[("R/semantic_dictionary.R","1273-1300")],
 68:[("R/run_atlas.R","1514-1525")],73:[(TREAT,"11")]}
examples={r["table_name"]:i for i,r in enumerate(keys,2)}
special={12:"partition_identity",33:"dictionary_only",34:"organisation_only",35:"role_conflict",41:"lineage_hold",50:"lineage_hold",51:"alias_hold",68:"embedded_skip",74:"manual_skip"}
legacy={2,3,4,7,22,24,36,37,38,41,50,73}
def reference(f,loc):
    return f"{f} lines {loc}" if f.startswith("R/") else f"config/{f} rows {loc}"
def make(line,r):
    family,scope,fields,grain,time,risk=profiles[line]
    name=r["table_name"]
    blockers=[risk]
    validation=r["requires_production_validation"]=="TRUE"
    route=special.get(line,"target_validation" if validation else "review")
    if 42<=line<=49:route="schema_only"
    if line in (19,20,52,53,59,70):route="restricted_metadata"
    evidence=[reference(MAP,line)]
    resource=r["canonical_resource_id"]
    if resource:evidence.append(reference(CANON,canon[resource]))
    if name in examples:evidence.append(reference(EXAMPLE,examples[name]))
    evidence.extend(reference(*item) for item in static.get(line,[]))
    person="Unknown. Verify one stable person per eligible record and any bridge."
    if line in legacy:person="patientid is a disease-specific lead only. Validate identity, coverage, scope and collision handling."
    if line==26:
        person="Review v_recnum to k_recnum bridge separately. Require one patient per matched record and quantify nonmatches."
        fields="c_opr as SKS lead only"
        time="Validate d_odto as clinical procedure time before annual counts."
    if line==31:
        person="No direct key in legacy policy. Require documented contact bridge and loss and multiplicity checks."
        fields="diagnosekode with reviewed role and system"
        time="Reject datetime_created as evidence of clinical event time."
    if line==73:
        fields="Review ibrutinib_mono and ibrutinib_combination as curated indicators."
        time="Review ibrutinib_start as derived initiation only."
    if line in (3,4,5):
        relevant=[k for k in regs if k["table_name"]==name]
        n=sum(k["kind"]=="numeric" for k in relevant)
        c=sum(k["kind"]=="categorical" for k in relevant)
        recogn=sum(k["mapping_status"]=="local_reviewed_recognition" for k in relevant if k["kind"]=="categorical")
        fields=f"{c} categorical fields, {recogn} with reviewed recognition. {n} numeric candidates."
        evidence.extend(["config/"+POLICY+" fields for "+name,reference("R/registry_v2.R","51-103"), reference("R/registry_v2_producer.R","80")])
        if line==3:
            fields+=" Review Beh_TargeteretBeh_Ibrutinib as a local indicator only."
            time="Beh_Behandling_Start_dt is a treatment lead only. Require a separate date by phase."
        if line==4:
            fields+=" Beh_Kemoterapiregime1/2/3 are separate local slots."
            time="Separate Reg_DiagnostiskBiopsi_dt, Beh_KemoterapiStart_dt and Rec_RelapsProgressions_dt by phase."
    if line==60:fields=", ".join(sorted(k for s,k in display-num))+" are display candidates only."
    record="Unverified grain. "+grain+". Require a stable source event key and correction rule."
    measurement="No numerical policy. Discovery of eligible structured roles only after review."
    if line in (3,4,5):
        measurement="Registry review only. Preserve single unambiguous per-person summaries separately from repeated measures. Verify form, stored unit and range."
    if line in (9,21,39,65):
        measurement="Potential repeated measurements only after proving identity, value, units, qualifier, method, specimen, revision and phase. Apply common measurement controls."
    if line==60:measurement="Require a field-specific stored-unit policy, time, provenance and proof of repeated versus snapshot grain."
    if line in (61,62,63,64):measurement="Keep ordinal interpretations, censored results and quantitative assays separate. No numeric extraction."
    if route in {"manual_skip","embedded_skip","schema_only","dictionary_only","organisation_only","restricted_metadata","role_conflict","alias_hold"}:
        person="No proposed person binding."
        record=grain+". No proposed record binding."
        measurement="Excluded pending separate eligibility review."
    if validation:
        blockers.append("Unattempted in static map. Verify target resolution, schema and permissions first.")
    if line==50:blockers.append("Also unattempted despite no target-validation flag. Resolve lineage and selection.")
    if line==12:blockers.append("Confirm partition identity and alias independently of the first part.")
    if name in examples:blockers.append("Example person key is blank and unreviewed.")
    if line in (9,39,65):blockers.append("A matching column name does not prove a coding system or a shared measurement.")
    if line in (2,37,38):blockers.append("Legacy treatment-start slot has incompatible semantics. Exclude from automatic reuse.")
    if line in (26,31):blockers.append("No code or measurement release through an unresolved bridge.")
    if line in (35,51):blockers.append("Do not inherit medication code or person fields from a legacy source label.")
    return dict(source=name,route=route,family=family,scope=scope,fields=fields,person_key=person,record_key=record,event_time=time,
                measurement=measurement,disclosure="Withhold all values, counts, presence, coverage and annual slices. "+risk,blockers=blockers,evidence=evidence,authorised=False)

rows=[make(i,r) for i,r in enumerate(source,2)]
need(len(rows)==len({r["source"] for r in rows})==73 and all(not r["authorised"] and r["evidence"] and r["blockers"] for r in rows))
need(sum(s["profile_mode"]=="schema" for s in source)==10)
need(sum(s["requires_production_validation"]=="TRUE" and s["attempted_in_current_run"]=="FALSE" for s in source)==22)
result={"schema":"i25-independent-source-challenge-1","status":"proposal_only_unapproved","sources":rows,
"checks":{"sources":73,"canonical":64,"summary":63,"schema_including_skips":10,"validation_flag":22,"unattempted_summary":23,
          "blank_example_person_keys":6,"registry_categorical":176,"local_reviewed_recognition":9,"registry_numeric":41,"additional_display_candidates":3,
          "authorised":0,"routes":dict(sorted(collections.Counter(r["route"] for r in rows).items()))},
"recommendations":{
"scope":"Static identifiers and earlier disease-specific assumptions are leads only. Require reviewed source resolution, exact typed roles, provenance, scope, validity and eligibility. No automatic release.",
"measurement":"Separate measurement-weighted and person-weighted distributions overall and by year. Recompute one median per person in each interval from eligible events. Require exact identity, verified affine units, explicit qualifier and censoring policy, valid bounds and agreed quartile convention. Do not mix registry single-value summaries.",
"disclosure":"Keep all release permissions off. In a separately authorised pilot require explicit joint permission, complete support and deduplication, the greatest applicable floor and complementary and intersecting cell checks across outputs, years and rebuilds. Pilot floors alone do not ensure disclosure safety.",
"references":["R/i25_codes.R lines 106-161","R/i25_measurements.R lines 177-239","R/registry_v2.R lines 51-103","R/registry_v2_producer.R line 80"]}}
out=HERE/"proposals.json"
payload=(json.dumps(result,ensure_ascii=False,indent=2)+"\n").encode()
if not out.is_file() or out.read_bytes()!=payload:out.write_bytes(payload)
need(json.loads(out.read_bytes())==result)
print(json.dumps(result["checks"]))
