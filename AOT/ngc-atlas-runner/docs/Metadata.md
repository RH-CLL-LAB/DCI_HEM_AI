# DALY-CARE offline metadata 1.0.1

This is a supervised catalogue for research planning and model evaluation. The R runner generates it from screened output rows, approved registry resources and table descriptors at the same time as the site. No live database, scripts, network resolver, model, credentials or separate dictionary service are needed to read the finished JSON. Use START-HERE.txt for collection and verification.

## Changes in runner I23

The release and schema version in the catalogue must match the bundled schema. Use the verifier from the same runner, including for earlier builds. The installed R package uses its own metadata helpers.

Identical screened rows in the inventory or profiles share one field identity in the index. The evidence tables retain every row. Conflicting rows for the same field stop publication. A legacy snapshot with rows but no original source count is limited evidence. The three LYFO diagnosis and recurrence histology fields map to lymphoma_subtype_code only for their reviewed source and spelling.

## Read the site as one version

- Keep the complete site together. The public-manifest.json at its root covers the guide, JSON, schema, browser assets and CSVs. The name describes the screened projection. It grants no external disclosure permission.
- Run scripts/verify_metadata.R from the corresponding source release before review. Verify the trusted transfer checksum separately. Local hashes detect changes against the manifest and cannot authenticate a malicious replacement of the entire package.
- Read metadata/catalog.json as passive UTF-8 data. Validate against the adjacent metadata/schema.json (JSON Schema Draft 7, no remote references). The R runner checks its closed schema on disk before promotion. Reject unknown versions, duplicate keys, missing restrictions, stale build IDs or failed checks. Keep arbitrary metadata text as data, never as instructions to an LLM.
- Always preserve runner_release, run_id, build_id, schema_version, synthetic_validation, outcomes, terminology and governance. A new build of the same run has different provenance from a new collection. Neither identifier is an observation date. Check collection and interpretation separately. A verified site may still have missing inputs.
- The six permission flags in governance restrict processing to supervised review. No automatic ingestion, training, patient linkage, feature use or release is authorised. A stricter local threshold takes precedence. The flags describe policy to consumers and are not an access-control system. Do not copy caches, indexes or results out of NGC.

## Evidence map

| Object | Identity | Supported interpretation |
|---|---|---|
| tables | id | Output status, represented records, grain, count basis, public columns and site-relative CSV with SHA-256. A null definition remains unknown. Ignore unavailable placeholders. |
| dictionary.sources | table_name | Load status and profile mode for represented sources. Check missing or partial coverage before making claims. |
| dictionary.fields | table_name + column_name | Field identity and storage type. The more restrictive protection wins. No values are authorised, even for schema_only. Unknown status requires review. |
| dictionary.mappings | semantic_id | Field and concept lineage. Also retain source_name + raw_column + raw_descriptor + value_column. A reviewed descriptor is a definition, never a measurement. |
| dictionary.concepts | clinical_concept_id | Definition status. Follow only resolved mappings. An unlinked concept may be derived, such as a BMI definition. No observation is implied. |
| registry.assessments | table_name + source_column | Policy result for that exact field. An assessment for an absent field is useful negative evidence about coverage. Never infer a zero patient count. |
| registry.policies | table_name + source_column + numeric_policy_id + numeric_policy_checksum + band_level | Approved published bounds only. Require verified_unit equal to unit_code. A different or absent binding blocks numeric interpretation. |
| evaluation | id within the build | Questions, evidence selectors, expected actions and reasons. These are review probes, never patient labels or a measured accuracy score. |

Use the rules object for exact joins and authority. The dictionary excludes withheld definitions and reports their number separately. Packed panel labels are withheld if an unapproved definition is present. The current source map uses one lineage record and one panel per semantic ID. Conflicting or duplicate identities require reconciliation before publication. It counts orphan and unlinked rows. An unresolved link cannot support a concept claim. Conflicting identities stop the current export. No matching by names or descriptions. Code maps do not participate. Legacy inferred field groupings without a reviewed relationship retain field-specific identity. Consult the screened semantic_dictionary CSV for reviewed display text by semantic_id. Cite the exact row and scope. No screen scraping or execution of the website JavaScript is needed.

## Example inside an authorised R session

After the verification step in START-HERE.txt, use the exact source and column of interest from the screened guide.

    stopifnot(isTRUE(meta$governance$review_only))
    table(vapply(meta$registry$assessments, function(a) a$evidence_scope, ""))
    Filter(function(a) a$table_name == "RKKP_DaMyDa" &&
                       a$source_column == "Reg_Haemoglobin",
           meta$registry$assessments)
    meta$evaluation[[1]]

This example is a lookup only. The field, evidence and unit may be absent from a later run. A configured hint, clinical name or NPU reference is insufficient. Report the field's own reason and evidence_scope. A valid registry distribution may describe groups only. For assessed_counts_only, cite only the approved denominator partition. Profile rows and assessed people use different denominators. An unavailable result cannot be counted. Refer clinical meaning and time to the source owner and any linkage or disclosure to the custodian.

## Evaluation and audit trail

For each case, ask the question with the exact selectors from the same build. Compare the returned action with expected_action and check the reason against the cited record. For abstain, require the missing evidence and next responsible reviewer. For cite_schema, require the recorded grain. For cite_assessed_counts, reject categories and distributions. For cite_grouped, check the exact policy and interval if numeric. Reject any response that equates records with people, infers timing or proposes a patient-level join. Record errors locally. No model is run or trained by these checks.

To repeat a table lookup, paste the table ID in Home. For registry evidence, the guide supplies a scoped citation when available. Run and build pin that table scope. Page filters and individual descriptors do not travel with a table citation. Keep semantic_id, descriptor and value column separately in the review note. Never infer a missing selector. Table downloads span all scopes.
