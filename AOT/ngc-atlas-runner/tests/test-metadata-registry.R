# All evidence below is synthetic. The test only supplies grouped partitions.
source("tests/helper.R")
source("R/registry_summary_privacy.R")
source("R/metadata_schema.R")
source("R/metadata_export.R")
source("tests/registry-v2-fixture.R")
Sys.setenv(DALYCARE_MIN_CELL_COUNT = "5")
work <- registry_v2_test_setup(tempdir())
resource <- registry_v2_public_resource(".")
fields <- registry_v2_fields(".")
field <- function(table, column) {
  Filter(function(f) identical(f$table_name, table) && identical(f$source_column, column), fields)[[1]]
}
dam <- "RKKP_DaMyDa"
lyfo <- "RKKP_LYFO"
hb <- field(dam, "Reg_Haemoglobin")
cr <- field(dam, "Reg_Creatinin_mikmoll")
stage <- field(lyfo, "Reg_Stadium")
chemo <- field(lyfo, "Beh_ErDerForetagetKemo")
group <- function(status, n, value = "") data.frame(status, value, n, stringsAsFactors = FALSE)
published <- registry_v2_from_groups(hb, group("valid", c(4, 6, 10), c("b0_1", "b1_2", "b2_3")), 5)
configured <- list(table_name = dam, source_column = "Reg_Haemoglobin", unit = "mmol/L")
canonical <- list(
  registry_field_summaries = list(
    published, registry_v2_row(cr, "needs_unit_evidence", 5),
    registry_v2_row(field(lyfo, "Reg_Haemoglobin"), "field_absent", 5),
    registry_v2_from_groups(stage, group("missing", 20), 5),
    registry_v2_from_groups(chemo, group("valid", c(10, 10), c("Y", "N")), 5)
  ),
  damyda_numeric_fields = list(configured, list(table_name = dam, source_column = cr$source_column, unit = "umol/L")),
  npu_reference_search = list(list(code = hb$source_column, unit = "REFERENCE_ONLY"))
)
expect_true(atlas_registry_summary_audit(canonical$registry_field_summaries, ".")$ok)
if (file.exists("R/metadata_registry.R")) source("R/metadata_registry.R")
expect_true(exists("atlas_metadata_registry", mode = "function"), "No passive registry assessment available")
# This test isolates registry policy validation under explicit, non-sensitive
# synthetic field classifications. Missing and protected cases have a separate matrix.
dictionary_fields <- lapply(canonical$registry_field_summaries, function(r)
  list(table_name = r$table_name, column_name = r$source_column, protection = "schema_only"))
result <- atlas_metadata_registry(canonical, resource, dictionary_fields)
wire <- registry_v2_json(result)
parsed <- jsonlite::fromJSON(wire, simplifyVector = FALSE)
atlas_meta_validate(parsed, atlas_meta_schema()$properties$registry)
assessments <- parsed$assessments
expect_equal(vapply(assessments, function(a) a$evidence_scope, character(1)),
             c("distribution", "unavailable", "unavailable", "assessed_counts_only", "distribution"))
expect_equal(assessments[[1]]$verified_unit, "synthetic-unit")
expect_equal(assessments[[1]]$configured_unit, "mmol/L")
expect_equal(assessments[[2]]$configured_unit, "umol/L")
expect_true(is.null(assessments[[2]]$verified_unit))
expect_true(is.null(assessments[[3]]$configured_unit) && is.null(assessments[[3]]$verified_unit))
expect_equal(length(parsed$policies), 1L)
policy <- parsed$policies[[1]]
expect_equal(assessments[[1]]$numeric_policy_checksum, policy$numeric_policy_checksum)
expect_equal(policy$numeric_policy_version, "registry-numeric-policy-v1")
expect_equal(policy$band_level, "1")
expect_equal(policy$bands, list(list(band_id = "b0_2", lower = 0L, upper = 20L),
                                list(band_id = "b2_3", lower = 20L, upper = 40L),
                                list(band_id = "b3_4", lower = 40L, upper = NULL)))
expect_equal(policy$levels[[2]], list(0L, 2L, 3L, 4L))
expect_equal(policy$edges, list(0L, 10L, 20L, 40L, NULL))
expect_false(grepl("REFERENCE_ONLY|evidence_source|evidence_revision|raw_token|evidence_id|denominator_n|n_valid|n_missing|groups_json|counts_json|approximate_mean", wire))

# Completed, safe zero-usable partitions have evidence even without a distribution.
for (status in c("missing", "conflicting", "invalid", "empty", "mixed", "suppressed")) {
  g <- switch(status, empty = group("missing", 20)[FALSE, ],
              mixed = group(c("missing", "invalid"), c(10, 10)),
              suppressed = group("missing", 4), group(status, 20))
  row <- registry_v2_from_groups(stage, g, 5)
  a <- atlas_metadata_registry(list(registry_field_summaries = list(row)), resource, dictionary_fields)$assessments[[1]]
  expect_equal(a$summary_status, row$summary_status)
  expect_equal(a$evidence_scope, if (status == "suppressed") "unavailable" else "assessed_counts_only")
}
legacy <- atlas_registry_privacy_canonical(stage, 5, "no_values")
old <- atlas_metadata_registry(list(registry_field_summaries = list(legacy)), resource, dictionary_fields)$assessments[[1]]
expect_equal(old$evidence_scope, "unavailable")
expect_true("data_status" %in% names(old) && is.null(old$data_status))
expect_equal(atlas_metadata_registry(list(), resource), list(assessments = list(), policies = list()))
duplicates <- canonical
duplicates$registry_field_summaries <- list(published, published)
expect_true(inherits(try(atlas_metadata_registry(duplicates, resource, dictionary_fields), silent = TRUE), "try-error"))
ambiguous <- canonical
ambiguous$damyda_numeric_fields <- list(configured, modifyList(configured, list(unit = "other")))
expect_true(is.null(atlas_metadata_registry(ambiguous, resource, dictionary_fields)$assessments[[1]]$configured_unit))

# No orphaned, cross-field or stale numeric policy can authorize interpretation.
index <- which(vapply(resource$fields, function(f)
  f$table_name == dam && f$source_column == "Reg_Haemoglobin", logical(1)))
for (case in c("missing", "checksum", "unit", "field", "evidence", "binding", "registry", "band", "threshold")) {
  current <- resource
  inputs <- canonical
  b <- current$fields[[index]]$binding
  if (case == "checksum") b$policy$checksum <- strrep("c", 64)
  if (case == "unit") b$policy$unit_code <- "mmol/L"
  if (case == "field") b$policy$table_name <- lyfo
  if (case == "evidence") b$evidence$evidence_checksum <- strrep("c", 64)
  if (case == "binding") b$evidence$binding_checksum <- strrep("c", 64)
  if (case == "registry") current$checksum <- strrep("c", 64)
  if (case == "band") inputs$registry_field_summaries[[1]]$band_level <- 42
  if (case == "threshold") inputs$registry_field_summaries[[1]]$minimum_cell_count <- 1
  current$fields[[index]]$binding <- if (case == "missing") NULL else b
  rejected <- atlas_metadata_registry(inputs, current, dictionary_fields)
  expect_equal(rejected$policies, list(), case)
  expect_equal(rejected$assessments[[1]]$evidence_scope, "unavailable", case)
  expect_true(is.null(rejected$assessments[[1]]$verified_unit))
}
cat("PASS registry assessment scopes, unit authority, approved bands and stale binding rejection\n")
