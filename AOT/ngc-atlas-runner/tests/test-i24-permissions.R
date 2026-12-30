# Fictional registry partitions only. A passing row guard must never override
# the dictionary's exact field protection, even for an assessed zero.
source("tests/helper.R")
source("R/registry_summary_privacy.R")
source("R/metadata_registry.R")
source("R/metadata_export.R")
source("tests/registry-v2-fixture.R")
Sys.setenv(DALYCARE_MIN_CELL_COUNT = "5")
work <- registry_v2_test_setup(tempdir())
resource <- registry_v2_public_resource(".")
fields <- registry_v2_fields(".")
spec <- function(column, table = "RKKP_LYFO") {
  Filter(function(f) identical(f$table_name, table) && identical(f$source_column, column), fields)[[1]]
}
partition <- function(status, n, value = "") data.frame(status, value, n, stringsAsFactors = FALSE)
hb <- spec("Reg_Haemoglobin", "RKKP_DaMyDa")
stage <- spec("Reg_Stadium")
chemo <- spec("Beh_ErDerForetagetKemo")
rows <- list(
  registry_v2_from_groups(chemo, partition("valid", c(10, 10), c("Y", "N")), 5),
  registry_v2_from_groups(stage, partition("missing", 20), 5),
  registry_v2_row(spec("Reg_Haemoglobin"), "field_absent", 5),
  registry_v2_from_groups(hb, partition("valid", c(4, 6, 10), c("b0_1", "b1_2", "b2_3")), 5)
)
pairs <- lapply(rows, function(r) list(r$table_name, r$source_column))
descriptor <- list(shards = list(list(fields = pairs[1:3]), list(fields = pairs[4])))
cols <- lapply(rows, function(r) list(table_name = r$table_name, column_name = r$source_column, is_sensitive = FALSE))
input <- list(sources = list(list(table_name = "RKKP_LYFO"), list(table_name = "RKKP_DaMyDa")),
              column_profile_rows = cols, column_rows = cols, panels = list(registry_field_summaries = rows))
canonical <- list(registry_field_summaries = rows)
expect_true(atlas_registry_summary_audit(rows, ".")$ok)
expect_true(exists("atlas_registry_decision", mode = "function"), "No effective citation decision")
scopes <- c("distribution", "assessed_counts_only", "unavailable", "distribution")
permitted <- c("cite_grouped", "cite_assessed_counts", "abstain", "cite_grouped")
for (protection in c("schema_only", "protected_field", "unknown")) {
  safe <- input
  if (protection == "protected_field") {
    safe$column_rows[[1]]$is_sensitive <- TRUE
    safe$column_profile_rows[[2]]$value_privacy_status <- "protected_field"
    safe$column_profile_rows[[3]]$is_sensitive <- TRUE
    safe$column_rows[[4]]$value_privacy_status <- "protected_field"
  }
  if (protection == "unknown") safe$column_profile_rows <- NULL
  approved <- identical(protection, "schema_only")
  dictionary <- atlas_meta_graph(list(sources = safe$sources, columns = safe$column_rows,
                                     column_profiles = safe$column_profile_rows))$fields
  screened <- atlas_screen_registry_authority(safe, ".")
  expect_equal(atlas_screen_registry_authority(screened, "."), screened)
  screened_rows <- screened$panels$registry_field_summaries
  expect_true(atlas_registry_summary_audit(screened_rows, ".")$ok)
  table <- atlas_registry_descriptor_decisions(descriptor, screened_rows, screened, resource)
  before <- atlas_metadata_registry(canonical, resource, dictionary)
  after <- atlas_metadata_registry(screened$panels, resource, dictionary)
  expect_equal(length(after$policies), if (approved) 1L else 0L)
  for (i in seq_along(rows)) {
    a <- after$assessments[[i]]
    expect_equal(a$field_protection, protection)
    expect_equal(a$effective_action, if (approved) permitted[i] else "abstain")
    expect_equal(a$evidence_scope, if (approved) scopes[i] else "unavailable")
    expect_true(nzchar(a$decision_reason))
    decision <- table$authority[[table$decision_indices[[i]] + 1L]]
    expect_equal(a[names(decision)], decision)
    expect_equal(before$assessments[[i]][names(decision)], decision)
    if (approved) expect_equal(screened_rows[[i]], rows[[i]]) else {
      r <- screened_rows[[i]]
      expect_true(is.null(r$denominator_n) && is.null(r$n_valid) && is.null(r$n_missing))
      expect_equal(r$category_counts_json, "[]")
      expect_equal(r$numeric_groups_json, "[]")
      expect_true(is.null(a$verified_unit) && is.null(a$numeric_policy_id))
      expect_equal(r$summary_status, if (i == 3L) "field_absent" else "withheld_privacy")
    }
  }
}
# A shared name does not authorize another registry. Missing dictionaries,
# protection or scope must never unlock a count.
input$column_rows[[3]]$is_sensitive <- TRUE
checked <- atlas_screen_registry_authority(input, ".")
expect_equal(checked$panels$registry_field_summaries[[4]], rows[[4]])
# Suppressing a registry partition must not leave the same field's profile,
# inventory or clinical panel offering an alternative denominator.
for (kind in c("protected_field", "unknown")) {
  copied <- input
  for (j in 3:4) {
    copied$column_rows[[j]]$n_missing <- 81
    copied$column_profile_rows[[j]]$n_available <- 91
    copied$panels$damyda_numeric_fields[[j - 2L]] <- list(
      table_name = rows[[j]]$table_name, source_column = rows[[j]]$source_column, n_available = 91)
  }
  if (kind == "unknown") copied$column_rows[[3]]$is_sensitive <- NULL
  held <- atlas_screen_registry_authority(copied, ".")
  expect_true(is.null(held$column_rows[[3]]$n_missing) && is.null(held$column_profile_rows[[3]]$n_available))
  expect_true(is.null(held$panels$damyda_numeric_fields[[1]]$n_available))
  expect_equal(held$column_rows[[4]]$n_missing, 81)
  expect_equal(held$column_profile_rows[[4]]$n_available, 91)
  expect_equal(held$panels$damyda_numeric_fields[[2]]$n_available, 91)
}
for (absent in list("column_rows", "column_profile_rows", c("sources", "column_rows", "column_profile_rows"))) {
  closed <- atlas_screen_registry_authority(input[setdiff(names(input), absent)], ".")
  expect_true(all(vapply(closed$panels$registry_field_summaries, function(r) is.null(r$denominator_n), logical(1))))
}
expect_equal(atlas_screen_registry_authority(list(), "."), list())
expect_equal(atlas_metadata_registry(canonical, resource)$assessments[[1]]$effective_action, "abstain")
for (missing in list(NULL, "", NA_character_, "invented")) {
  expect_equal(atlas_registry_decision("schema_only", missing)$effective_action, "abstain")
  expect_equal(atlas_registry_decision(missing, "distribution")$effective_action, "abstain")
}
cat("PASS field authority by qualified name, all protections and registry scopes, typed rows and browser decisions\n")
