# Fictional records exercise the ordinary output guard used during collection
# and replay. No source connections or previously generated files are opened.
Sys.unsetenv(c("DALYCARE_METADATA_DEFINITIONS_FILE", "DALYCARE_DATE_FORMATS_FILE",
               "DALYCARE_REGISTRY_UNIT_EVIDENCE_FILE", "DALYCARE_REGISTRY_NUMERIC_POLICY_FILE",
               "DALYCARE_REGISTRY_PERSON_KEYS_FILE"))
Sys.setenv(DALYCARE_MIN_CELL_COUNT = "5", DALYCARE_ATLAS_DB_PROFILE = "FALSE")
source("tests/helper.R")
source_test_runtime()
source("R/metadata_export.R")
source("R/metadata_registry.R")

local({
  selectors <- c("column_name","source_column","feature","raw_column","value_column",
                 "code_column","date_column","name_col","value_col","year_column",
                 "diagnosis_column","atc_column","region_column")
  fields <- c("signal", "neighbor")
  selected <- function(field) {
    lapply(selectors, function(selector) {
      row <- list(table_name = "Sky", record_count = 20, pct_available = 80)
      row[[selector]] <- field
      row
    })
  }
  input <- list(
    sources = list(list(table_name = "Sky", load_status = "ok", profile_mode = "full", n_rows = 100)),
    column_rows = lapply(fields, function(field) list(table_name = "Sky", column_name = field,
      is_sensitive = FALSE, n_missing = 20, pct_missing = 20, n_distinct_capped = 6)),
    column_profile_rows = lapply(fields, function(field) list(table_name = "Sky", column_name = field,
      profile_kind = "categorical", is_sensitive = FALSE, n_available = 80, pct_available = 80,
      n_missing = 20, pct_missing = 20, n_rows = 100, n_distinct_capped = 6, sampling_complete = TRUE)),
    panels = list(
      diagnosis_icd_groups = list(list(table_name = "Sky", diagnosis_column = "signal",
                                       icd_group = "fiction", n = 20, pct_rows = 20)),
      medication_atc_groups = list(list(table_name = "Sky", atc_column = "signal",
                                        atc_group = "fiction", n = 20, pct_rows = 20)),
      atlas_spatial_region_counts = list(list(table_name = "Sky", region_column = "signal",
        region_name = "fiction", region_code = "fiction", count_basis = "person_supported_region_records",
        partition_complete = TRUE, person_support_safe = TRUE, outside_record_support_safe = TRUE,
        outside_person_support_safe = TRUE, support_k = 5, n_rows = 20, pct_rows = 20)),
      damyda_feature_coverage = list(list(table_name = "Sky", feature = "signal", n_available = 80, pct_available = 80)),
      checks = c(selected("signal"), selected("neighbor"))))
  meta <- atlas_metadata_context(input, ".")
  screen <- function(x) {
    safe <- atlas_screen_registry_authority(atlas_public_privacy(x, ".", 5, meta), ".")
    atlas_evidence_audit(safe, ".", 5, meta)
    safe
  }
  check <- function(x, keep_neighbor = TRUE) {
    result <- screen(x)
    for (out in list(result, screen(result))) {
      stopifnot(is.null(out$column_profile_rows[[1]]$n_available), is.null(out$column_rows[[1]]$n_missing),
        is.null(out$panels$diagnosis_icd_groups[[1]]$n), is.null(out$panels$medication_atc_groups[[1]]$n),
        is.null(out$panels$atlas_spatial_region_counts[[1]]$n_rows),
        is.null(out$panels$atlas_spatial_region_counts[[1]]$region_name),
        is.null(out$panels$damyda_feature_coverage[[1]]$n_available),
        is.null(out$column_profile_rows[[2]]$n_available) != keep_neighbor)
      for (i in seq_along(selectors)) {
        stopifnot(is.null(out$panels$checks[[i]]$record_count),
                  is.null(out$panels$checks[[i + length(selectors)]]$record_count) != keep_neighbor)
      }
      out$panels$diagnosis_icd_groups[[1]]$n <- 20
      stopifnot(inherits(try(atlas_evidence_audit(out, ".", 5, meta), silent = TRUE), "try-error"))
    }
  }
  x <- input
  x$column_rows[[1]]$is_sensitive <- TRUE
  check(x)
  x <- input
  x$column_profile_rows[[1]]$sampling_complete <- FALSE
  check(x)
  x$sources[[1]]$load_status <- "partial"
  check(x)
  x <- input
  x$column_profile_rows[[1]]$sampling_complete <- NULL
  x$column_profile_rows[[2]]$sampling_complete <- NA
  stopifnot(screen(x)$column_profile_rows[[1]]$n_available == 80, screen(x)$panels$checks[[1]]$record_count == 20)
  x$db_query_log <- list(list(table_name = "Sky", column_name = "signal", query_category = "column_stream", status = "error"))
  check(x)
  x$db_query_log[[1]]$query_category <- "unrelated_diagnostic"
  stopifnot(screen(x)$panels$checks[[1]]$record_count == 20)
  for (state in c("partial", "incomplete", "skipped", "failed")) {
    x$sources[[1]]$load_status <- state
    check(x, FALSE)
  }
  x <- input
  x$sources[[1]]$profile_mode <- "schema"
  check(x, FALSE)
  # Use actual registered public projections, restricting the fixture to
  # ordinary source/column/coverage inputs and no project data resources.
  registry <- atlas_output_registry(".")
  registry$artifacts <- Filter(function(spec) spec$id %in% c("sources", "columns", "column_profiles",
    "diagnosis_icd_groups", "medication_atc_groups", "atlas_spatial_region_counts", "damyda_feature_coverage"),
    registry$artifacts)
  collect <- atlas_output_evidence
  environment(collect) <- environment()
  atlas_output_registry <- function(...) registry
  x <- input
  x$column_profile_rows[[1]]$sampling_complete <- FALSE
  evidence <- collect(NULL, ".", x)
  ids <- vapply(evidence, function(spec) spec$id, character(1))
  stopifnot(length(ids) == 7L)
  for (i in seq_along(ids)) {
    rows <- evidence[[i]]$rows
    stopifnot(length(rows) >= 1L)
    if (ids[i] == "sources") next
    for (nm in intersect(names(rows[[1]]), c("n", "n_available", "n_missing", "n_rows", "pct_available", "pct_rows"))) {
      stopifnot(is.null(rows[[1]][[nm]]))
    }
    if (ids[i] == "column_profiles") stopifnot(rows[[2]]$n_available == 80)
  }
})
cat("PASS ordinary field projections, failed profile replay, partial source handling and repeated audit\n")
