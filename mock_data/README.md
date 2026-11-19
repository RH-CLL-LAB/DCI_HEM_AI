# DALY-CARE Mock Data

[`mock_data.zip`](./mock_data.zip) is a small mock version of the DALY-CARE data structure. It is intended for development, demonstrations, and pipeline testing.

The archive contains 71 Parquet files:

| Folder | Files | Contents |
|---|---:|---|
| `core/current/` | 5 | Curated patient, diagnosis, death-date, and data-availability tables |
| `import/SDS/2000-01-01/` | 41 | Raw Danish national health-register style data after import |
| `import/SP/2000-01-01/` | 22 | Raw Sundhedsplatformen electronic health record style data after import |
| `import/SUNDK/2000-01-01/` | 3 | Raw CLL, multiple myeloma, and lymphoma quality-registry style data after import |

The dated folders represent the snapshot layout used by the mock package; `2000-01-01` should not be interpreted as clinical coverage.

## Core tables

- `all_patients.parquet` — consolidated patient records
- `all_dalycare_diagnoses.parquet` — DALY-CARE diagnoses
- `all_diagnoses_icd10.parquet` — consolidated ICD-10 diagnoses
- `all_death_dates.parquet` — death-date information
- `patient_data_overview.parquet` — available data by patient

## How to use the data

The `core/current/` folder contains curated tables produced from the source data. Use these for analysis-ready examples.

The source-specific `import/` folders contain the raw data after import, before curation and harmonization. Use these tables to test data processing, cleaning, harmonization, and linkage workflows.

The archive is approximately 188 KB compressed and 668 KB uncompressed.

## Important limitations

- The files are mock data and must not be used for clinical or epidemiological conclusions.
- The archive does not include a complete data dictionary.
- Confirm how the data were generated and de-identified before sharing them outside an approved environment.
- Table names and structures may differ from production DALY-CARE data.

For background, see the [DALY-CARE methods summary](../methods/daly-care-data-resource-methods.md).

## Data overview
Contains an overview of all the tables we have from the three data sources SP, SDS and RKKP/SundK.
 
To anonymize:
1. K-ANONYMITY (k=5):
- Any column whose number of distinct values is < 5 → reported as
"suppressed (<5 distinct)" instead of a real count.
- High-cardinality / near-unique columns (e.g. patientid, CPR-like
columns) are never reported with a real distinct-count; flagged as
"high-cardinality — suppressed".
2. NOISE (simple bounded random perturbation, NOT formal DP):
- Numeric min/max: perturbed by a random offset of up to ±10% of the
observed range (min pushed down, max pushed up -- so the reported
range is always >= true range, never narrower).
- Date min/max: reported as YEAR only, noised by ±1 year (again only
widening, never narrowing, the true range).
3. COUNTS ARE ROUNDED / BUCKETED:
- n_distinct_values (when >=5) is bucketed: "5-10","10-50","50-100",
"100-500","500-1000","1000-5000",">5000"
- missing % rounded to nearest 5%.
4. No actual example values, no row-level data, no free-text content is
ever included in the output.
 

