# I25 offline terminology check

**Local validation only.** This component reads only the checked reference files. It has no connection to NGC and no authority to classify a field, infer the presence of a code or release a count. Keep the existing I24 runner and its approved dictionaries unchanged.

## Run locally

Open the runner directory in RStudio. Source `RUN_I25_REFERENCE.R`. R packages `digest` and `jsonlite` must already be available. The program verifies a pinned manifest and CSV before enabling the two functions. Keep the original release hash independently. File hashes protect integrity only when the expected values come from a trusted source.

~~~r
source("RUN_I25_REFERENCE.R", encoding = "UTF-8")
i25_reference$npu(c("NPU03899", "NPU19763"))
i25_reference$pathology(c("F01051", "F01051"), c("2015-09-30","2015-10-01"))
~~~

These are public dictionary tests. The entire date on a pathology lookup must be YYYY-MM-DD. A single day can apply to a batch, or supply one day per code. Use literal text, including case, Danish characters, leading zeros and the axis. The result always reports observation as not collected and local mapping as unapproved. `defined` means the exact source text can be displayed. `held` suppresses disputed text. `unresolved` indicates no key in this release. `outside_interval` means no applicable Danish row. No single undated pathology version is assigned. No historical assignment is supported for IFCC.

## Provenance and constraints

- [IFCC English NPU](https://ifcc.org/ifcc-scientific-division/sd-committees/c-npu/) was downloaded on 2 January 2027 from the [current file](https://cms.ifcc.org/wp-content/uploads/npu-codes-latest.csv). The retrieval date is a snapshot identifier. The source contains 25,812 current codes. The 30 changed short and full definitions since the October snapshot are held. Internal database IDs change between downloads. Identity requires system, edition and literal code. No codes are padded, expanded or translated. Source start dates show calendar days only. A zero date stays unknown. The source end column contains only zero date sentinels. Missing context markers and missing units do not imply absence. Warnings cover 902 explicit context flags and three short identifiers.
- [LabTerm](https://www.labterm.dk/webportal/search) was checked individually on 2 January 2027. The [SDS national name guide](https://sundhedsdatastyrelsen.dk/indberetning/terminologi/npu/nationale-kortnavne-npu) supplied the two ferritin examples. Both are active and share a Danish name despite different units. No harmonisation follows from the shared name. The identifier missing since October, NPU63013, appeared inactive. The current IFCC file names NPU26944 as its replacement. LabTerm showed that entry active with a name change. Its definition remains held. No historical code is rewritten. No Danish bulk release, DNK mapping, or MedCom table was incorporated.
- [Patobank January 2027](https://www.patobank.dk/snomed/) supplies the [SDS pathology workbook](https://www.patobank.dk/wp-content/uploads/2026/12/patoSnoMed_2027-01.xlsx). Use literal SKSkode, Kodetekst and Fuldtekst with DatoFra and DatoTil. [The file specification](https://filer.sundhedsdata.dk/sks/docs/patoSnoMed-tabelstruktur.pdf) separates validity and maintenance dates. Treating the endpoints as inclusive is a documented implementation assumption supported by the adjacent intervals and a one-day row. Preserve the explicit end 2500-01-01. Gaps, future dates outside a published interval and unknown dates do not resolve. All 679 short and full text differences are held, even when the explanation might be truncation.
- [BioPortal](https://bioportal.bioontology.org/ontologies/SNOMEDCT?p=classes&conceptid=root) identified its displayed reference as the US edition of SNOMED CT. The hierarchy root was checked as a public browser example only. Neither those terms nor a pathology-to-CT crosswalk are included. The separate [RF2 validator](I25-rf2.md) supports a future authorised self-contained English file pair. It has been exercised on fictional files only.
- The [Danish publication process](https://sundhedsdatastyrelsen.dk/indberetning/terminologi/npu/download-labterm-npu), [NPU terms](https://cms.npu-terminology.org/wp-content/uploads/2024/06/NPU-License-Terms-of-Use.pdf), [SDS classification conditions](https://sundhedsdatastyrelsen.dk/indberetning/klassifikationer) and [CT licensing guidance](https://sundhedsdatastyrelsen.dk/indberetning/terminologi/snomed-ct/licens-snomed) must be checked for the proposed deployment and audience. No licence, redistribution or transfer approval is implied.

## Local verification

~~~powershell
Rscript --vanilla RUN_I25_REFERENCE.R
Rscript --vanilla tests/test-i25-reference.R
Rscript --vanilla tests/test-i25-rf2.R
~~~

The exact-reference test checks every IFCC key, every Danish start and end, the 18 gaps, date and system mismatches, held text, the retired example and altered files. The approved input for this test is manifest SHA-256 `c0c6961d42152848b63ee83ae6b5bd9698415df73c77a28d12e34c66a8da156a`. Neither the lookup nor a successful test grants live data access. Keep code bindings, record and person denominators, event dates and disclosure approvals under separate control before integration.

NPU Terminology is the property of IFCC and IUPAC. Publication site www.labterm.dk. Danish pathology classification from SDS via Patobank.
