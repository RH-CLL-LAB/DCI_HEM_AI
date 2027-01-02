# I25 terminology and curation

The workflow below covers the fictional pilot. See [the published reference check](I25-reference.md) for the separate IFCC and Danish pathology editions and the [RF2 validator](I25-rf2.md) for the future licensed SNOMED CT route.

## Who decides what

The pilot uses fictional definitions and permitted local checks of the bundled laboratory reference. It makes no requests to external terminology services. Keep any real field inventory, reference usage, local exceptions, decisions, reviewer comments, evaluation material and identifiers inside the authorised environment. A public browser link provides a place to investigate terminology. It does not grant permission to download, process with agents or redistribute an edition.

| Question | Authority to consult and record before importing anything |
|---|---|
| What is the laboratory property? | Check [LabTerm](https://www.labterm.dk/webportal/search), the [Danish publication guidance](https://sundhedsdatastyrelsen.dk/indberetning/terminologi/npu/download-labterm-npu) and [IFCC](https://ifcc.org/ifcc-scientific-division/sd-committees/c-npu/npusearch/). Keep NPU and DNK distinct. Verify specimen, property, method, unit and date. |
| Is the source Danish pathology? | Start with [Patobank](https://www.patobank.dk/snomed/). Verify the local classification, historical interval and axes. A correspondence to SNOMED CT needs separate approval. |
| Does the field explicitly use SNOMED CT? | Check the relevant edition in the [SNOMED International browser](https://browser.ihtsdotools.org/), together with [Danish licensing guidance](https://sundhedsdatastyrelsen.dk/indberetning/terminologi/snomed-ct/licens-snomed). Use [BioPortal](https://bioportal.bioontology.org/ontologies/SNOMEDCT?p=classes&conceptid=root) as a secondary US edition check only. |
| What does SDS mean here? | Identify the source, extract version and field first. SDS can identify a family of datasets. Require an actual classification and exact field role. |
| Diagnosis, supplementary code or procedure? | Check [SKS releases](https://sundhedsdatastyrelsen.dk/indberetning/klassifikationer/sks-klassifikationer/download-sks), [Danish ICD-10](https://sundhedsdatastyrelsen.dk/indberetning/klassifikationer/sks-klassifikationer/klassifikation-sygdomme) and the [LPR reporting version](https://sundhedsdatastyrelsen.dk/indberetning/patientregistrering/indberetning-lpr3). Preserve refuted and supplementary assertions separately. |
| Medicine or product? | Verify the dated [ATC index](https://atcddd.fhi.no/atc_ddd_index/) for a class. A package, local product, order or administration needs its own source documentation. |

No new external dictionary is bundled. The reference pilot checks 25,700 installed display entries, including one reviewed legacy reference, and pins the separate 155-code local grouping resource. These are counts of reference entries. The reference retrieval date cannot establish historical validity or use in a clinical source.

## Before deployment in Codex

1. Have the reference owner approve the source, edition, exact permitted uses, hash and observation-independent task list. Give two different reviewers the same task specification. A task states the terminology, edition, identifier as text, date, specimen, relationship and citation. The supplied example is in R/i25_review_fixture.R.
2. Collect each proposal independently. Each reviewer supplies an exact label and citation or abstains. Retain the original answers before exchanging them. The coordinator stores the review roster, reference digest and the result of i25_reference_receipt separately from the editable inputs.
3. Exchange the two proposals for an evidence-based challenge. Ask a third reviewer to adjudicate using the original reference. Record reasons for each clearance, objection or deferral. No majority vote establishes a new clinical equivalence.
4. Use i25_verify_round to check the original commitment, compare the pinned reference and apply deterministic checks. Only exact, scoped definitions may pass. Objections, missing authority, missing required specimens, incompatible systems or dates, and new groupings remain unresolved. Never send local workbook data back to the reviewers.
5. The supplied R replay uses the normalized fictional reviews. It runs offline. A file hash detects changed contents. It does not establish who submitted a vote or prove when it was recorded. An authorised operator must control reviewer identities, the initial commitments and approved release hashes before real use.

## Offline review round

From the runner directory, source RUN_I25_PILOT.R in RStudio for a new isolated example. The supplied review-pilot folder contains a ready-made example. The runner writes its site, receipt and review directory separately. The user need only inspect review-items.csv and fill in decisions.csv. Keep the master receipt digest, original evidence and full queue under separate custody.

* Import the two CSVs as UTF-8 text in Excel. The visible code prefix keeps leading zeros intact. Match by decision_id. Preserve the original review-items file, headers, identifiers and batch identifier.
* Change only decision and reason in decisions.csv. Use accept, reject or defer with a plain-text reason for every displayed item. Save as a comma-delimited UTF-8 CSV. The importer refuses missing or repeated IDs, stale evidence, altered source rows, unsafe spreadsheet formulas and contradictory replies.
* [Quality rounds](I25-curation.md) select at most five samples from eligible definitions and up to five grouped exceptions. Sample unsampled classes first. Defer any excess. Each new or changed class needs an actual passing sample before display. A grouped representative cannot approve unseen exceptions. Preserve the frozen queue and trusted history outside the reader.
* A verified display change takes effect only in the next eligible build. The fictional example can add the approved specimen to a confirmed label. It cannot change a count or make the specimen conflict valid. Defer keeps an exception in the backlog. A rejected automatic mapping suspends the affected rule and scope. Inspect affected-builds.csv and build-history.csv before reuse.
* A change in reference evidence, date, role or scope needs a new controlled review. The coordinator runs the new proposed round through i25_verify_round and calls i25_refresh_review with its decisions, prior history and usage. Changed decisions reopen under new IDs. Earlier build receipts remain immutable. A changed batch cannot be forced through the old form. Rules under suspension require an explicit owner decision before reinstatement.

### Rebuild the fictional example

The example command below expects a completed form. The third argument pins the untouched original receipt. Changes to a form do not edit the existing site. Choose a new destination on every rebuild.

~~~powershell
Rscript --vanilla scripts/run_i25_pilot.R ../reviewed-example ../review-pilot 5f379f2fcd31ea48e5e79e3cd0a937289c15cb2b1492e1a4707560ddd333c0fd
~~~

For another pilot, use the receipt digest recorded independently at its creation. Do not recalculate a trusted digest from an unverified submission. The pilot has no live collection adapter and does not change the generic atlas or an earlier registry policy.
