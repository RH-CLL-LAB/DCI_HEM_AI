"""Independent policy inventory. Reads only versioned runner configuration, code and docs.
Run python -B build.py. Its only output is the adjacent proposals.json.
"""
from pathlib import Path
import csv
import hashlib
import json
from collections import Counter, defaultdict

OUT = Path(__file__).absolute().parent
RUNNER = OUT.parents[1] / "runner"
REG = "config/registry-summary-policy-v2.json"
PUB = "config/public-measurement-policy.csv"
NPU = "config/npu-consensus-dictionary.tsv"
TERMS = "config/i25-project/definitions.csv"
MAP = "config/source-map.dalycare73.tsv"
DES = "config/metadata-descriptor-definitions.json"
ALIAS = "config/registry-source-mappings.json"
V2 = "docs/registry-summary-v2-contract.txt"
PILOT = "docs/I25-measurements.md"
INPUTS = [REG, PUB, NPU, TERMS, MAP, DES, ALIAS, V2, PILOT,
          "R/public_privacy.R", "R/clinical_readiness.R", "R/coverage.R",
          "R/npu_dictionary.R", "R/db_profile.R", "R/ki67_discovery.R",
          "R/i25_codes.R", "R/i25_measurements.R", "R/i25_readiness.R",
          "R/publication.R", "config/npu-detective-surfaces.tsv", "config/isotype-vectors.tsv"]
STATUS = "hold_for_review"


def ensure(ok, text):
    if not ok:
        raise ValueError(text)


def data(rel):
    ensure(rel in INPUTS, "Unknown configuration")
    with (RUNNER / rel).open(encoding="utf-8-sig", newline="") as src:
        if rel.endswith(".json"):
            return json.load(src)
        return list(csv.DictReader(src, delimiter="\t" if rel.endswith(".tsv") else ","))


def key(row):
    return row["table_name"], row["source_column"]


def pin():
    return {f: hashlib.sha256((RUNNER / f).read_bytes()).hexdigest() for f in INPUTS}


inputs = pin()
display = data(DES)
sources = data(MAP)
policies = data(REG)["fields"]
pub = data(PUB)
consensus = data(NPU)
aliases = data(ALIAS)["records"]
concepts = {(r["source_name"], r["raw_column"]): (i, r["clinical_concept_id"])
            for i, r in enumerate(display["registry_concepts"])}
rec = defaultdict(list)
unlisted = defaultdict(list)
eligible_keys = {key(r) for r in policies}
for i, m in enumerate(aliases):
    bucket = rec if key(m) in eligible_keys else unlisted
    bucket[key(m)].append(f"{ALIAS}#/records/{i}")
numeric = {key(r) for r in policies if r["kind"] == "numeric"}
names = [r["table_name"] for r in sources]
ensure(len(names) == len(set(names)) == 73, "Unexpected source roster")
ensure(len(concepts) == len(policies) == len({key(r) for r in policies}) == 217, "Registry identity drift")
ensure(len(aliases) == 62 and len(rec) == 9 and sum(map(len, rec.values())) == 55 and len(unlisted) == 2, "Local alias policy drift")
ensure([m for r in policies for m in r["mappings"]] == sorted(
       (m for m in aliases if key(m) in eligible_keys),
       key=lambda m: next(i for i, r in enumerate(policies) if key(r) == key(m))), "Review alias contents")
ensure(len(numeric) == 41 and len(pub) == 44, "Exact field policy drift")
ensure(numeric == {(r["table_name"], r["column_name"]) for r in pub if r["table_name"].startswith("RKKP_")},
       "Registry and public field rosters disagree")
ensure(len({(r["table_name"], r["column_name"]) for r in pub}) == len(pub), "Duplicate public field")

registry = []
reg_index = {}
for i, r in enumerate(policies):
    s, f = k = key(r)
    covered = k in rec
    ensure(covered == (r["mapping_status"] == "local_reviewed_recognition"), "Unexpected recognition scope")
    j, concept = concepts[k]
    is_number = k in numeric
    proposal = ("Use the linked numeric field review and retain the one-value-per-person rule."
                if is_number else "Recognise approved aliases only within this field, version and phase."
                if covered else "Keep recorded tokens uninterpreted until the field codebook is verified.")
    row = dict(id=f"R{i+1:03}", source=s, field=f, label=r["label"], topic=r["topic"],
               phase=r["phase"], kind=r["kind"], concept=concept, mapping_status=r["mapping_status"],
               source_ref=[f"{REG}#/fields/{i}", f"{DES}#/registry_concepts/{j}", *rec.get(k, [])],
               proposal=proposal, status=STATUS, unit=None, bands=None,
               method="registry_numeric" if is_number else "registry_categorical",
               evidence_needed="Exact field and phase, source version, person key, linkage, denominators, verified eligibility and disclosure. "
                               + ("Refer to linked measurement." if is_number else "Confirm categorical domain, aliases, unknown codes and versioned meanings. Numeric text cannot establish a measurement."))
    registry.append(row)
    reg_index[k] = row


def field_policy(field):
    q = field.lower()
    hints = {"_gl": "g/L", "_mikmoll": "µmol/L", "_mmoll": "mmol/L", "_millimoll": "mmol/L",
             "_nmoll": "nmol/L", "_in_cm": "cm", "_in_kg": "kg"}
    hint = next((v for k, v in hints.items() if q.endswith(k)), None)
    if "albumin" in q and "calcium" not in q:
        note = "Verify protein identity, matrix and assay. Check the mMoll spelling and scale independently. Keep mass and substance concentration separate."
    elif "creatinin" in q:
        note = "Verify specimen, calibration, method and era. Only verified equivalent mmol/L and µmol/L streams could use a reviewed ×1000 milli-to-micro rule."
    elif "immu" in q or "_ig" in q:
        note = "Verify isotype, matrix, assay, quantitative scale and result type. Separate mass and substance concentration. Do not infer a molecular weight."
    elif "reaktivt" in q:
        note = "Verify assay sensitivity, calibration, specimen and scale. Do not convert mass to amount."
    elif "haemoglobin" in q:
        note = "Verify specimen, analyte definition and reporting convention. No assumed mass to substance conversion."
    elif "calcium" in q:
        note = ("Require the correction equation and input conventions. Keep adjusted results separate."
                if "korrig" in q else "Require specimen, pH convention and method. Keep ionised results separate.")
    elif "ldh" in q or "lactat" in q:
        note = "Confirm quantitative enzyme activity versus ratio, reference flag or category. Require assay conditions. Keep similarly named fields distinct."
    elif "leuko" in q or "thromb" in q:
        note = "Verify absolute cell concentration, count scale and instrument. Separate percentages and keep timing phases distinct."
    elif q == "bmi":
        note = "Verify stored BMI formula, input timing and kg/m² convention. No derivation from unlinked height or weight."
    elif any(x in q for x in ("hoejde", "vaegt", "weight", "height")):
        note = "Confirm measured versus reported, scale, unit and effective date. Do not infer a chronology from a patient snapshot."
    else:
        raise ValueError("Unreviewed measurement family")
    return hint, note


measurements = []
for i, row in enumerate(pub, 2):
    s, f = row["table_name"], row["column_name"]
    link = reg_index.get((s, f))
    hint, note = field_policy(f)
    identity = f"M{i-1:03}"
    refs = [f"{PUB}:{i}", "R/public_privacy.R:26-30,218-227"]
    if link:
        link["measurement_id"] = identity
        refs.extend([*link["source_ref"], V2 + ":13-54,60-109"])
    else:
        ensure(s == "SP_PatientInfo", "Unknown public field")
    measurements.append(dict(id=identity, source=s, field=f, descriptor=None, label=row["label"],
        family="registry" if link else "patient_snapshot", phase=link["phase"] if link else None,
        source_ref=refs, existing=row["policy_basis"], status=STATUS,
        proposal="Retain phase-specific one-value-per-person semantics." if link else "Overall patient snapshot only after proving one valid value per person.",
        unit=hint, unit_basis="field spelling only" if hint else "unknown", unit_verified=False,
        method="registry_numeric" if link else "patient_snapshot",
        bands="none_shipped", evidence_needed=note + " Apply shared verification controls."))

vital_targets = {
    "Weight": ("kg", "Confirm scale and actual body weight versus estimate."),
    "Height": ("cm", "Confirm standing or recumbent protocol and unit."),
    "Pulse": ("beats/min", "Confirm pulse measurement method and rate basis."),
    "Respiratory rate": ("breaths/min", "Confirm duration and distinguish measured rate from device setting."),
    "Oxygen saturation": ("%", "Resolve method and scale including fraction versus percentage. Verify range in the approved unit."),
    "Diastolic blood pressure": ("mmHg", "Confirm diastolic component, site, modality and pressure unit."),
    "Systolic blood pressure": ("mmHg", "Confirm systolic component, site, modality and pressure unit."),
    "Temperature": ("°C", "Confirm body site, instrument and temperature scale before any affine conversion."),
    "Oxygen flow": ("L/min", "Verify delivered flow, device and unit. Do not mix flow with oxygen fraction."),
    "EWS total": (None, "Confirm scoring version and valid categories. Treat as ordinal pending a separate metric policy.")
}
channels = {"meas_value": "Check raw qualifiers and token grammar.",
            "meas_value_clean": "Audit cleaning lineage and retention of censoring, sentinel and missing markers.",
            "numericvalue": "Audit parsing, rounding, censoring and missing-marker lineage against the raw representation."}
for i, d in enumerate(display["display_definitions"]):
    item, label = d["descriptor"], d["clinical_variable"]
    target, rule = vital_targets[label]
    if item == "vagt":
        rule += " This spelling requires explicit local confirmation."
    ordinal = label == "EWS total"
    for channel, caution in channels.items():
        measurements.append(dict(id=f"V{len(measurements)-len(pub)+1:03}", source="SP_VitaleVaerdier", field=channel,
            descriptor=item, descriptor_field="displayname", label=label, concept=d["clinical_concept_id"], family="vitals",
            source_ref=[f"{DES}#/display_definitions/{i}", "R/coverage.R:727-728", "R/clinical_readiness.R:68-69"],
            existing="Reviewed descriptor, candidate value channel only.", status=STATUS, unit=target, unit_verified=False,
            unit_basis="ordinal" if ordinal else "descriptor spelling only" if label == "Oxygen flow" else "review target only",
            proposal="Hold as ordinal." if ordinal else "Admit one authoritative value per event after reconciliation. Never add alternative columns.",
            method="ordinal" if ordinal else "repeated", bands="inapplicable" if ordinal else "none_shipped",
            evidence_needed=f"{rule} {caution} Confirm descriptor, event identity, any conflicting channels and timing."))

ensure(len(measurements) == 104 and len({(r["source"], r["field"], r["descriptor"]) for r in measurements}) == 104,
       "Unexpected field inventory")

labs = ["SP_AlleProvesvar", "SDS_lab_forsker", "biochemistry"]
wanted = {r["Code"] for r in consensus}
lookups = defaultdict(list)
for i, term in enumerate(data(TERMS), 2):
    if term["system"] == "IFCC-NPU" and term["code"] in wanted:
        lookups[term["code"]].append((i, term))
ensure(len(wanted) == len(consensus) == 155 and all(len(v) == 1 for v in lookups.values()), "Term scope or duplicate drift")
laboratory = []
for i, r in enumerate(consensus, 2):
    code = r["Code"]
    namespace = "DNK" if code.startswith("DNK") else "NPU"
    refs = [f"{NPU}:{i}", "R/npu_dictionary.R:80-85", "R/db_profile.R:904,922,944"]
    flags = []
    term = {}
    if code in lookups:
        n, term = lookups[code][0]
        refs.append(f"{TERMS}:{n}")
        if not term["unit"]:
            flags.append("no_reference_unit")
        if term["axis"] != r["System"]:
            flags.append("axis_text_differs")
        if term["unit"] in {"(p.d.u.)", "× 109/L", "× 10³ IU/L"}:
            flags.append("scale_or_notation_requires_verification")
        if term["unit"].endswith("/d"):
            flags.append("collection_interval_required")
    else:
        flags.append("separate_namespace" if namespace == "DNK" else "absent_from_local_ifcc_snapshot")
    ensure(namespace == "DNK" or code.startswith("NPU"), "Unexpected namespace")
    laboratory.append(dict(id=f"L{i-1:03}", code=code, namespace=namespace, vector=r["Consensus vector"],
        legacy_system=r["System"], legacy_status=r["Status (LabTerm)"] or None,
        reference_axis=term.get("axis"), reference_edition=term.get("edition"),
        reference_unit=term.get("unit") or None, unit_verified=False, flags=flags,
        source_ref=refs, candidate_sources=labs, status=STATUS, method="laboratory_validation",
        existing="Consensus search token and any exact edition reference. Neither proves local use or result type.",
        proposal="Review the exact code independently in each source before assessing repeated measurement eligibility.",
        bands="none_shipped", evidence_needed="Verify namespace, code validity at observation time, property, method, specimen, scale, unit, interval, ordered versus completed result, comparator, corrected-result policy and event keys."))
flag_totals = Counter(flag for r in laboratory for flag in r["flags"])
ensure(len(lookups) == 152 and flag_totals["axis_text_differs"] == 21 and flag_totals["no_reference_unit"] == 42,
       "Reference drift requires a new comparison")

source_gates = []
for i, row in enumerate(sources, 2):
    s = row["table_name"]
    refs = [f"{MAP}:{i}"]
    if s.startswith("RKKP_"):
        group, constraint = "registry", "Only the exact field and phase in the registry contract. Never infer units or timing from clinical labels."
        refs.extend([REG, V2])
    elif s == "SP_PatientInfo":
        group, constraint = "patient_snapshot", "Three named fields only. Verify each stored value and any measurement timestamp."
        refs.append(PUB)
    elif s == "SP_VitaleVaerdier":
        group, constraint = "vitals", "Review descriptor and competing channels together. One event can contribute once per approved concept."
        refs.extend([DES + "#/display_definitions", "R/coverage.R:727-728"])
    elif s in labs:
        group, constraint = "laboratory", "Exact source-specific code and result binding required. Search vectors confer no pooling, numeric or conversion authority."
        refs.extend(["R/db_profile.R:904,922,944", "R/npu_dictionary.R:80-85"])
    elif s == "SDS_pato":
        group, constraint = "pathology", "Require verified structured analyte, stain, encoding, assay, specimen and era before considering Ki-67 percent. Exclude narrative extraction and qualitative dual stains."
        refs.append("R/ki67_discovery.R:727-729,1033-1056")
    elif s in ("SP_AdministreretMedicin", "SP_OrdineretMedicin"):
        group, constraint = "medication", "Separate prescribed and administered events. Require amount versus rate, formulation, ingredient, route, time basis and verified unit. Never derive from instructions."
    elif s in ("microbiology_culture_resistance", "microbiology_analysis"):
        group, constraint = "microbiology", "Verify isolate, antimicrobial, method, dilution scale, qualifier and unit before any numeric policy. Susceptibility categories are not continuous."
    elif s in ("EKOKUR", "SDS_resultater", "Flowcytometry", "CLLPANEL_WIDE", "IGHVIMGT", "FISH"):
        group, constraint = "structured_review", "Obtain explicit numeric field and domain evidence, assay, scale and version. Keep classifications, marker flags and identifiers outside numeric summaries."
    else:
        group, constraint = "discovery_only", "No exact measurement authority established in this review. Require schema evidence and independent field approval. Exclude identifiers, dates, narrative, flags and codes from numeric discovery."
    source_gates.append(dict(source=s, family=group, status=STATUS, source_ref=refs, constraint=constraint))
ensure({r["source"] for r in measurements + registry}.union(labs) <= set(names), "Unknown source")

controls = {
    "shared": "Bind exact source, field, concept, phase or descriptor, semantic version, specimen, assay, scale, result provenance, person and event keys, unit evidence and validity interval. Separate incompatible eras and variants. Require review, immutable evidence hashes and disclosure approval. An unverified item stays withheld.",
    "registry_numeric": "Keep registry v2. One resolved value per linked person and field. Identical normalised repeats collapse. Distinct nonblank values conflict even in the same band. Negative values are invalid. Use its bounded parser and existing eligibility partitions. Do not silently substitute the repeated-measurement algorithm.",
    "registry_categorical": "Retain recognition limits. Resolve one category per person and field. A recognised and an unrecognised value in one person is a conflict. Withhold unverified clinical interpretations.",
    "patient_snapshot": "Proposed overall only after proving one value per person. Hold conflicts. Annual summaries need verified dated observations and a separate event policy.",
    "ordinal": "Require versioned score ranges and category policy. No arithmetic quantiles proposed.",
    "laboratory_validation": "Check the exact analysis code on one unambiguous approved field, then confirm an eligible quantitative result with the correct property, unit and interval. A lexical axis discrepancy needs reconciliation. Missing snapshot matches imply no conclusion about retirement. The legacy 9 surfaces and 28 vectors are search aids only.",
    "repeated": "On complete reviewed events use the pilot grammar, including the 128-byte bound. Classify missing, censored, sentinel and invalid separately. Do not impute or strip comparators. Negative results require a signed policy. Block ambiguous or duplicate event identities. Reconcile superseded and corrected results before analysis.",
    "conversion": "Only after verification, apply a source-, code-, unit-, method- and era-specific approved conversion before computing summaries. Require an unambiguous policy, finite positive multiplier and finite offset. Keep source units available for audit. Unknown units are never defaulted. Require separate authority for nonlinear or analyte-specific transformations.",
    "bands": "No new clinical edges specified. Approve a predetermined unit-specific partition and coarsenings before any release. Registry v2 starts at zero, ends open and permits at most 64 bands and 16 strictly nested adjacent coarsening levels. Use the first safe level. Signed streams require a separate compatible policy. Never reuse fictional edges.",
    "bindings": "Registry v2 needs source field, unit_code, unit evidence revision and source, authoritative_source_metadata tier, verified status, evidence and binding checksums, numeric policy ID, version and checksum. Keep actual approvals and bindings outside this inventory.",
    "review": "Present at most ten risk-stratified decisions per round. Flag unresolved conflicts, ambiguous terminology, non-equivalent scales and missing evidence separately. Sampling never confers authority on unreviewed sources, units or disclosure rules.",
}

disclosure = []


def rule(topic, current, proposed, reason, need, *refs):
    disclosure.append(dict(id=f"C{len(disclosure)+1:02}", topic=topic, current=current, proposed=proposed,
                           reason=reason, evidence_needed=need, source_ref=list(refs), status=STATUS))


rule("Authority", "I25 pilots are fictional. Registry v2 is a separate contract.",
     "Require explicit scope, source, role, time, unit, metric, destination, disclosure and release decisions. Default to withheld.",
     "A mapping or successful simulation cannot confer collection or publication permission.",
     "Versioned local authority, reviewer and permitted destination.", PILOT + ":1-18", V2 + ":3-16", "R/i25_readiness.R")
rule("Minimum cell support", "Pilot floor is five. The legacy public helper can fall back on malformed settings.",
     "Require an approved threshold. Compute k as the maximum of five, approved floors, rounded-up request and environment, archived privacy floors and strict row threshold when applicable. Reject missing required, malformed, nonfinite or contradictory controls.",
     "An inherited fallback cannot be relied on as a production policy.",
     "Approved local rule and tests for strict parsing, boundary values and higher inherited limits.",
     "R/public_privacy.R:18-25", PILOT + ":72-85", V2 + ":55-65")
rule("Code frequencies", "The code pilot distinguishes record, person, presence, coverage and joint permissions.",
     "Require complete unique event keys and reviewed person linkage. Compute record counts and distinct people independently by exact approved scope. Gate each output separately. Without reliable linkage withhold people and all outputs requiring their support.",
     "One person can contribute many events. Even presence can disclose information.",
     "Record grain, duplicate handling, coverage denominator, person key and explicit permissions.", "R/i25_codes.R:35-48,115-143,153-190")
rule("Cells and complements", "Existing checks vary by contract.",
     "Require each positive cell and every positive complement to meet k in each applicable record and person universe, including eligible, valid, excluded, coverage and residual totals. Reject impossible denominators. Withhold a connected family if a failed cell is derivable. Never relabel withheld as zero.",
     "Totals, missingness and overlapping categories can reveal unreported cells.",
     "Partition definitions, overlap matrix, tested secondary suppression and derivability review.",
     V2 + ":55-75,94-102", "R/i25_codes.R:115-190", PILOT + ":78-88")
rule("Measurement eligibility", "Registry has minimum 20 valid people and withholds constants. Repeated pilot also requires two occupied bands.",
     "For new measurement displays require at least max(20, k, approved minimum) valid people, two safe occupied bands, no constants and protected complements per period and basis. Keep any stricter rules.",
     "Reading volume does not substitute for distinct people.",
     "Approved minimum and partition per exact unit and source. Boundary, conflict and constant tests.",
     V2 + ":30-35,94-103", PILOT + ":78-88")
rule("Time and weighting", "The repeated pilot recomputes person medians from converted readings in each period.",
     "Derive year and policy validity from a verified instant in the approved timezone. Review Europe/Copenhagen explicitly. For repeated events compute all-reading and one-median-per-person distributions for each year and overall. Recompute overall from events and union people directly. Never sum annual person counts or take medians of annual medians.",
     "Annual sets can overlap. Registry phase and snapshot dates do not prove observation year.",
     "Exact timestamps, validity boundaries, timezone, complete window and event lineage.", PILOT + ":30-53", "R/i25_measurements.R:177-242")
rule("Joint and longitudinal disclosure", "Pilot checks contribution patterns across both bases and every period. Shared people between completed streams trigger withholding. Historical releases are outside that pilot.",
     "Require k people per complete pattern including multiplicity, conversions, exclusions, code overlap, all periods and both measurement bases even for one requested slice. Block unresolved overlap and differences against other scopes, releases and published totals. Require a release ledger and independent comparison.",
     "An annual remainder or rare pattern can be exposed even with safe marginal counts.",
     "Joint population definitions and explicit historical review. Test adjacent years, revised windows, parallel code tables and prior outputs.", PILOT + ":48-58,78-88", "R/i25_measurements.R:243-318")
rule("Statistics", "Type 7 internal pilot results differ from registry and researcher band ranks.",
     "Keep exact type 7 quartiles and IQR = Q3 − Q1 internal only for approved repeated streams. For authorised grouped displays report rank ceil(Np) bands and IQR interval [max(0,L3−U1), U3−L1] with open upper endpoint retained as unbounded. Suppress unsupported estimates.",
     "Grouped rank bands need not contain interpolated type 7 values.",
     "Predeclared bands and independent reproduction from screened counts, including open tails.", PILOT + ":88-99", V2 + ":100-109")
rule("Missing and absent results", "Registry permits narrowly defined safe counts-only empty assessments. Incomplete queries carry no estimates.",
     "Keep existing exceptions only within that exact approved contract. Separate absent, failed, incomplete, unverified, suppressed and measured zero. Withhold incomplete families and any unapproved exclusions.",
     "Missing evidence cannot establish zero, and status text can leak support.",
     "Completeness attestation and screened, non-revealing status vocabulary.", V2 + ":55-75", PILOT + ":55-71")
rule("Publication and rebuild", "Legacy public screening does not supply verified grouped evidence. Pilot researcher outputs are fictional.",
     "Apply approved changes only at an eligible rebuild. Validate policy and evidence versions, re-screen jointly against prior outputs and keep publication separately gated. No raw tokens, exact results, identifiers, private diagnostics or unreviewed labels. Offline rebuilds cannot derive missing units, linkage or fresh events.",
     "A historical display or a terminology match cannot recover evidence missing at collection.",
     "Verified inputs, review log, release ledger, destination allowlist and separate publication review.",
     "R/public_privacy.R:218-227", "R/publication.R", V2 + ":3-13", PILOT + ":1-18")

counts = {
    "sources": len(source_gates), "source_groups": dict(Counter(r["family"] for r in source_gates)),
    "registry": len(registry), "registry_kinds": dict(Counter(r["kind"] for r in registry)),
    "fields_with_recognition": len(rec), "recognition_bindings": sum(map(len, rec.values())),
    "unlisted_recognition_fields": len(unlisted), "unlisted_recognition_aliases": sum(map(len, unlisted.values())),
    "public_fields": len(pub), "public_registry_overlap": len(numeric),
    "vital_descriptors": len(display["display_definitions"]), "vital_channels": len(channels),
    "measurement_candidates": len(measurements), "measurement_groups": dict(Counter(r["family"] for r in measurements)),
    "ordinal_channels": sum(r["method"] == "ordinal" for r in measurements),
    "laboratory_tokens": len(laboratory), "consensus_vectors": len({r["vector"] for r in laboratory}),
    "exact_ifcc_references": len(lookups), "laboratory_flags_nonexclusive": dict(flag_totals),
    "disclosure_topics": len(disclosure), "approved": 0
}
report = dict(schema="i25-review-team-c-v1", status=STATUS, approved=False, collection_authorised=False,
              outside_registry=[dict(source=s, field=f, status=STATUS, source_ref=refs, proposal="Excluded from the 217 fields. Do not extend v2 authority.")
                                for (s, f), refs in unlisted.items()],
              publication_authorised=False, counts=counts, source_gates=source_gates, measurements=measurements,
              registry=registry, laboratory=laboratory, disclosure=disclosure, controls=controls, inputs=inputs,
              scope="Proposals from shipped code and static configuration only. Counts describe policy entries, not data. Source gates are review routes, never field authority. Candidate units are unverified. Inventory sections overlap. All references are runner-relative. CSV and TSV are logical record numbers including the header. JSON pointers use zero-based indices.")
ensure(all(row["status"] == STATUS for group in (registry, measurements, source_gates, laboratory, disclosure) for row in group),
       "Review status drift")
ensure(pin() == inputs, "Source changed during inventory")
encoded = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
ensure(json.loads(encoded) == report, "Output serialisation changed")
(OUT / "proposals.json").write_text(encoded, encoding="utf-8", newline="\n")
print(json.dumps(counts, ensure_ascii=True))
