# I25 project reference in RStudio

Open the folder containing `RUN_I25_PROJECT.R` as the working directory. Use R with the packages listed in [the reference guide](I25-reference.md). Run the following in a fresh session.

```r
source("RUN_I25_PROJECT.R", encoding="UTF-8")
i25_reference$pathology(c("FE14K0", "FE13M0"), "2027-01-01")
i25_reference$npu("NPU26944")
```

The date above is an example. Use an ISO calendar date for Danish pathology. A missing date cannot select a dated definition. NPU is a current snapshot. Keep the notice with the result, including where both short and full labels are present.

| DK-PATO | Display label | Source |
|---|---|---|
| FE14K0 | CSF1R mutation ikke påvist | Project-confirmed Kodetekst, [October 2019, page 8](https://www.patobank.dk/wp-content/uploads/2019/11/nye-10-2019.pdf#page=8) |
| FE13M0 | CEBPA mutation ikke påvist | Unchanged, [October 2019, page 6](https://www.patobank.dk/wp-content/uploads/2019/11/nye-10-2019.pdf#page=6) |

The [January 2027 Patobank workbook](https://www.patobank.dk/wp-content/uploads/2026/12/patoSnoMed_2027-01.xlsx) has conflicting text for FE14K0 in row 797. This release suppresses its Fuldtekst and retains an explicit warning. FE13M0 remains as published in row 572. The discrepancy remains open with the publisher. See [the decision](../config/i25-project/decision.json). Recheck both codes on any new edition.

This local exercise supplies reference definitions only. It confers no clinical interpretation, local source assignment, collection permission or release approval. The previous entry points reproduce their frozen editions and will still show earlier holds. Use `Rscript --vanilla tests/test-i25-project.R` to check the new entry point's underlying lookup and interval boundaries.
