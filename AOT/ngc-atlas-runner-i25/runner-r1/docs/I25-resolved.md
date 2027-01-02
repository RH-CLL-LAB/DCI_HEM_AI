# I25 reviewed definitions · release 2

**Local testing only.** Source [RUN_I25_RESOLVED.R](../RUN_I25_RESOLVED.R) from the extracted runner directory. Use R with digest and jsonlite available offline. This kit cannot collect observations. Release 1 is retained as a pinned baseline for the exact resolver. The validated changes only apply to the previously held rows. The [first release guide](I25-reference.md) records the historical inputs and limitations.

~~~r
source("RUN_I25_RESOLVED.R", encoding="UTF-8")
i25_reference$npu(c("NPU08829","NPU26944","NPU63013"))
i25_reference$pathology(c("M98662","M98662"),c("2000-01-01","2017-01-01"))
i25_reference$pathology("FE14K0","2027-01-01")
~~~

These are identifiers from the publications. Keep **code, system, edition, both texts and the notice** together. Danish pathology also requires start and end dates. A defined entry confirms a published text for display. It provides no evidence of clinical use or observation counts. A result marked held or unresolved must stay unlabelled. The English NPU snapshot provides no historical assignment. Never impute a unit, specimen, phenotype or equivalent code from a name.

- Thirty revised English NPU entries were checked against [LabTerm](https://www.labterm.dk/webportal/search) and the [IFCC publication](https://ifcc.org/ifcc-scientific-division/sd-committees/c-npu/). The three more specific analyte names require particular care. Do not recode earlier identifiers or combine measurements based on the change.
- The [Danish publisher](https://www.patobank.dk/snomed/) supplies a date-qualified short label and full text. Preserve both fields exactly. The 678 separately reviewed pairs can be displayed with their notices. The one unresolved marker remains hidden. Its [2019 amendment, page 8](https://www.patobank.dk/wp-content/uploads/2019/11/nye-10-2019.pdf#page=8) and [online codebook](https://www.patobank.dk/kodebog/?tag=V) disagree.
- The 2019 amendment is insufficient to repair the conflicting release automatically. A corrected official publication or specific authoritative clarification must be reviewed before lifting the hold.
- The [RF2 validation helper](I25-rf2.md) covers fictional English SNOMED CT input only. This package contains no CT terminology or automatic Danish pathology crosswalk.

The manifest pin is `9d24eb6b41d7dba776d46faf467e3a132a4cc76769a6ad46a6ce760c6f83b8a2`. The [reference regression](../tests/test-i25-resolved.R) checks all keys and Danish boundaries against the pinned second edition. The full workspace separately exercises the atlas writer and both synthetic upgrades. Keep authorised distribution, approvals for local field roles, privacy controls and production testing separate.

NPU Terminology is the property of IFCC and IUPAC. Publication site www.labterm.dk. Danish pathology classification from SDS via Patobank.
