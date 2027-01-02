# Fictional fixtures only. No connection is opened and no deployment settings
# or private key mappings are read.
Sys.unsetenv(c("DALYCARE_REGISTRY_PERSON_KEYS_FILE", "DALYCARE_DATE_FORMATS_FILE"))
Sys.setenv(DALYCARE_ATLAS_PROGRESS = "FALSE", DALYCARE_ATLAS_DB_PROFILE = "TRUE", DALYCARE_MIN_CELL_COUNT = "5")
source("tests/helper.R")
source_test_runtime()
fails <- function(expr) inherits(try(expr, silent = TRUE), "try-error")

local({
  map <- data.frame(table_name = "SDS_pato", source = "SDS_pato", source_type = "dataset",
                    priority = 1L, profile_mode = "summary")
  path <- tempfile(fileext = ".csv")
  on.exit(unlink(path))
  for (bad in list("summry", "", "  ", NA_character_)) {
    invalid <- map
    invalid$profile_mode <- bad
    write.csv(invalid, path, row.names = FALSE)
    stopifnot(fails(read_source_map(path)), fails(validate_source_map(invalid)), fails(normalize_profile_mode(bad)))
  }
  stopifnot(fails(normalize_profile_mode(NULL)), fails(normalize_profile_mode(c("schema", "full"))))
  for (good in c("schema", "summary", "full")) {
    valid <- map
    valid$profile_mode <- paste0(" ", toupper(good), " ")
    write.csv(valid, path, row.names = FALSE)
    stopifnot(identical(read_source_map(path)$profile_mode, good))
  }

  identity <- data.frame(db_name = "fixture", schema = "demo", table = "SDS_pato", resolution_status = "resolved")
  resolution <- cbind(map, identity, source_index = 1L, n_matches = 1L, row_count = 30)
  loaded <- cbind(map, identity, chosen_strategy = "db_aggregate", load_status = "ok", n_rows = 30)
  visits <- character()
  fake <- list(
    patobank_ki67_source_frame = data.frame(c_snomedkode = rep("AEKI050", 10), patientid = seq_len(10)),
    table_schema = function(db_name, schema, table) {
      visits <<- c(visits, "schema")
      stopifnot(db_name == "fixture", schema == "demo", table == "SDS_pato")
      data.frame(column_name = c("c_snomedkode", "patientid", "k_inst", "k_rekvnr", "k_matnr"))
    },
    patobank_ki67_query = function(sql, db_name) {
      stopifnot(db_name == "fixture", grepl('from "demo"."SDS_pato" p', sql, fixed = TRUE))
      if (grepl("missing_key_rows", sql, fixed = TRUE)) {
        visits <<- c(visits, "patient")
        return(patient)
      }
      stopifnot(grepl("count(distinct person_key)", sql, fixed = TRUE))
      if (grepl("rejection_reason", sql, fixed = TRUE)) {
        visits <<- c(visits, "rejections")
        return(rejected)
      }
      visits <<- c(visits, "codes")
      if (is.null(codes)) stop("fictional raw error text")
      codes
    })
  build <- function(m = map, r = resolution, s = loaded, a = fake) {
    patobank_ki67_build_outputs(db_adapter = a, source_resolution = r, sources = s, source_map = m)
  }
  denied <- function(x) {
    stopifnot(all(x$summary$status == "failed_closed"), !length(x$query_templates),
              all(x$denominator_counts$count_status == "failed_closed"),
              all(x$code_counts$aggregate_count_display == ""), !any(grepl("fictional raw", unlist(x))))
  }
  denied(build(m = NULL))
  denied(build(m = rbind(map, map)))
  denied(build(r = NULL))
  denied(build(s = NULL))
  denied(build(s = rbind(loaded, loaded)))
  denied(build(m = transform(map, load_strategy = "skip")))
  denied(build(m = transform(map, source_type = "file")))
  denied(build(m = transform(map, profile_mode = "schema"), s = transform(loaded, profile_mode = "schema")))
  denied(build(m = transform(map, profile_mode = "mistyped")))
  denied(build(m = transform(map, db_name = "elsewhere")))
  denied(build(m = transform(map, schema = "other")))
  denied(build(m = transform(map, table = "nearby")))
  denied(build(r = transform(resolution, source_index = 2L)))
  denied(build(r = transform(resolution, n_matches = 2L)))
  denied(build(r = transform(resolution, resolution_status = "ambiguous")))
  denied(build(r = transform(resolution, table_name = "SDS_pato_other", candidate_locations = "SDS_pato")))
  denied(build(r = transform(resolution, table = "SDS_pato_other"),
               s = transform(loaded, table = "SDS_pato_other")))
  denied(build(s = transform(loaded, source = "something_else")))
  denied(build(s = transform(loaded, load_status = "partial")))
  denied(build(s = transform(loaded, chosen_strategy = "dataset_full_load_fallback")))
  denied(build(a = c(fake, list(connections = list(unrelated = 1)))))
  denied(build(a = c(fake, list(connections = list(fixture = 1, fixture = 2)))))
  Sys.setenv(DALYCARE_ATLAS_DB_PROFILE = "FALSE")
  denied(build())
  Sys.setenv(DALYCARE_ATLAS_DB_PROFILE = "TRUE")
  stopifnot(!length(visits), fails(patobank_ki67_query(list(connections = list(other = 1)), "", "fixture")))
  missing_key <- fake
  missing_key$table_schema <- function(...) data.frame(column_name = c("c_snomedkode", "person_id"))
  denied(build(a = missing_key))
  stopifnot(!length(visits))
  write.csv(data.frame(table_name = "SDS_pato", person_key = "patientid", reviewed = "false"), path, row.names = FALSE)
  Sys.setenv(DALYCARE_REGISTRY_PERSON_KEYS_FILE = path)
  denied(build())
  Sys.unsetenv("DALYCARE_REGISTRY_PERSON_KEYS_FILE")
  stopifnot(identical(visits, "schema"))

  # Two equal-sized code groups must contribute twice to the total.
  patient <- data.frame(denominator_id = "patient", source_rows = 30, missing_key_rows = 0,
                        denominator_count = 30, numerator_count = 20)
  codes <- data.frame(canonical_code = c("AEKI020", "AEKI040"), parsed_percent = c(20, 40),
                      aggregate_count = c(10, 10), person_count = c(10, 10))
  rejected <- data.frame(rejection_reason = "unmapped_candidate", aggregate_count = 10, person_count = 10)
  visits <- character()
  out <- build()
  stopifnot(identical(visits, c("schema", "patient", "codes", "rejections")),
            out$summary$value_display[out$summary$metric_id == "valid_code_rows"] == "20",
            out$validation$count_display[out$validation$validation_id == "valid_numeric_percent_rows"] == "20",
            out$denominator_counts$denominator_display[1] == "30",
            all(out$denominator_counts$count_status[2:3] == "failed_closed"),
            !grepl("k_rekvnr", out$query_templates, fixed = TRUE),
            !atlas_query_template_context(list(patobank_ki67_percent = out))$empty)
  patient$missing_key_rows <- 1
  denied(build())
  patient$missing_key_rows <- 0
  original <- codes
  for (bad in list(NULL, data.frame(), codes[0, ], transform(codes, aggregate_count = "<5"),
                   transform(codes, parsed_percent = c(20, 30)), transform(codes, aggregate_count = c(10, NA)),
                   transform(codes, aggregate_count = c(10, 9)), transform(codes, person_count = c(1, 10)))) {
    codes <- bad
    denied(build())
  }
  codes <- original
  patient$numerator_count <- 14
  codes$person_count <- c(4, 10)
  denied(build())
  codes <- original[0, ]
  patient$numerator_count <- 0
  rejected$person_count <- rejected$aggregate_count <- 30
  empty <- build()
  denied(empty)
  stopifnot(empty$validation$validation_id == "no_valid_aeki_codes_found")
  fixture <- fake$patobank_ki67_source_frame
  stopifnot(patobank_ki67_outputs_from_frame(fixture)$summary$value_display[2] == "10")
  fixture$patientid <- 1L
  denied(patobank_ki67_outputs_from_frame(fixture))
  fixture$patientid <- 1:10
  fixture$c_snomedkode <- "not coded"
  denied(patobank_ki67_outputs_from_frame(fixture))
})

local({
  source <- data.frame(table_name = "fixture_treatment", n_rows = 20)
  rules <- data.frame(code_system = "fixture", family = "group", match_type = c("prefix", "exact"),
                      code = c("F", "F1"), label = "fictional")
  counts <- list(categorical_counts = list(atc = c(F1 = 10L, OTHER = 10L), code = c(F1 = 10L)))
  summary <- function(fields) {
    rows <- dbi_mm_treatment_code_counts_from_stream(data.frame(column_name = fields), source, rules, counts)
    dbi_mm_treatment_source_summary_from_stream(rows, source)
  }
  one <- summary("atc")
  stopifnot(nrow(one) == 1L, one$matched_rows == 10L, one$pct_rows_matched == 50,
            nrow(summary(c("atc", "code"))) == 0L)
})

# A local DBI test double exercises the actual send, fetch, completion and
# cleanup loop. No RSQLite driver or database credentials are required.
suppressPackageStartupMessages(library(DBI))
setClass("I25FixtureConnection", contains = "DBIConnection", slots = c(state = "environment"))
setClass("I25FixtureResult", contains = "DBIResult", slots = c(state = "environment"))
setMethod("dbQuoteIdentifier", c("I25FixtureConnection", "character"), function(conn, x, ...) SQL(paste0('"', x, '"')))
setMethod("dbSendQuery", c("I25FixtureConnection", "character"), function(conn, statement, ...) {
  s <- conn@state
  s$i <- 0L
  s$cleared <- FALSE
  if (s$mode == "open_error") stop("fixture open error")
  new("I25FixtureResult", state = s)
})
setMethod("dbFetch", "I25FixtureResult", function(res, n = -1, ...) {
  s <- res@state
  s$i <- s$i + 1L
  if (s$mode == "fetch_error" && s$i == 2L) stop("fixture fetch error")
  if (s$i == 1L) data.frame(value = s$values) else data.frame(value = s$values[0])
})
setMethod("dbHasCompleted", "I25FixtureResult", function(res, ...) res@state$mode != "incomplete")
setMethod("dbClearResult", "I25FixtureResult", function(res, ...) {
  s <- res@state
  s$cleared <- TRUE
  TRUE
})
setMethod("dbGetQuery", c("I25FixtureConnection", "character"), function(conn, statement, ...) {
  s <- conn@state
  s$queries <- c(s$queries, statement)
  if (s$mode == "query_error") stop("fictional query failure")
  s$answer
})
local({
  s <- new.env()
  conn <- new("I25FixtureConnection", state = s)
  info <- data.frame(column_name = "fixture_group", data_type = "text", udt_name = "text")
  s$values <- rep("fixture", 10L)
  for (mode in c("open_error", "fetch_error", "incomplete", "short", "excess", "ok")) {
    s$mode <- mode
    expected <- switch(mode, short = 11L, excess = 9L, 10L)
    budget <- new_db_budget_context("fixture", expected)
    prof <- dbi_stream_column_profile(conn, "fixture", info, "fixture", expected, "full", budget_context = budget)
    log <- budget$query_log()
    if (mode != "open_error") stopifnot(s$cleared)
    if (mode == "ok") {
      stopifnot(prof$profile$sampling_complete, prof$profile$n_available == 10, prof$profile$pct_available == 100,
                length(prof$categorical_counts) == 1L, log$status == "ok")
    } else {
      stopifnot(!prof$profile$sampling_complete, is.na(prof$profile$n_available), is.na(prof$profile$pct_available),
                is.na(prof$profile$n_missing), is.na(prof$profile$n_rows), !nrow(prof$top_values),
                !length(prof$categorical_counts), !length(prof$date_year_counts), log$status == "error",
                log$budget_decision == "stream_failed", !grepl("fixture", log$message))
    }
  }
  s$mode <- "fetch_error"
  for (kind in c("date", "numeric")) {
    s$values <- if (kind == "date") rep("2020-01-01", 10L) else 1:10
    field <- transform(info, data_type = kind, udt_name = kind)
    prof <- dbi_stream_column_profile(conn, "fixture", field, "fixture", 10L, "summary")
    stopifnot(!prof$profile$sampling_complete, !length(prof$date_year_counts), is.na(prof$profile$mean),
              is.na(prof$profile$median), is.na(prof$profile$min_date))
  }
  # Even a custom adapter returning partial values cannot mark them complete.
  partial <- transform(prof$profile, n_available = 10, mean = 5, pct_available = 100)
  out <- normalize_profile_result(list(source = data.frame(table_name = "fixture", load_status = "ok"),
    column_profiles = partial, columns = dbi_columns_from_profiles(partial),
    column_top_values = data.frame(n = 10L), value_frequencies = data.frame(n = 10L), panels = list(fake = 1)))
  stopifnot(out$source$load_status == "partial", !nrow(out$column_top_values), !nrow(out$value_frequencies),
            !length(out$panels), is.na(out$column_profiles$mean), is.na(out$column_profiles$pct_available),
            "column_stream_incomplete" %in% out$checks$check_id)
  s$mode <- "ok"
  Sys.setenv(DALYCARE_ATLAS_MAX_TRACKED_CATEGORIES = "1")
  s$values <- rep(c("F1", "F2"), 5L)
  for (field_name in c("c_snomedkode", "npu_code")) {
    prof <- dbi_stream_column_profile(conn, "fixture", transform(info, column_name = field_name), "fixture", 10L, "full")
    stopifnot(!prof$profile$sampling_complete, is.na(prof$profile$n_available), !length(prof$categorical_counts))
  }
  Sys.unsetenv("DALYCARE_ATLAS_MAX_TRACKED_CATEGORIES")
  s$answer <- data.frame(npu_code = "NPU0123", n_observed = 10, expected_groups = 1, year = 2024L)
  stopifnot(dbi_npu_code_counts(conn, "fixture", "npu_code", "fixture", 10L)$n_observed == 10L)
  stopifnot(dbi_npu_source_year_counts(conn, "fixture", "npu_code", "fixture_year", 10L)$year == 2024L)
  stopifnot(length(s$queries) == 2L, all(grepl("^(NPU[0-9]{4,5}|DNK[0-9]{5})$", s$queries, fixed = TRUE)),
            all(grepl("upper(btrim(", s$queries, fixed = TRUE)), !any(grepl("regexp_match", s$queries)),
            all(grepl("count(*) over () as expected_groups", s$queries, fixed = TRUE)))
  incomplete <- function(expr) tryCatch({force(expr); FALSE}, atlas_incomplete_code_counts = function(e) TRUE)
  s$answer$expected_groups <- 2L
  stopifnot(incomplete(dbi_npu_code_counts(conn, "fixture", "npu_code", "fixture", 10L)))
  s$answer$expected_groups <- 1L
  s$answer$n_observed <- 2^31
  stopifnot(incomplete(dbi_npu_source_year_counts(conn, "fixture", "npu_code", "fixture_year", 2^31)))
  s$mode <- "query_error"
  stopifnot(incomplete(dbi_npu_code_counts(conn, "fixture", "npu_code", "fixture", 10L)))
  too_many <- list(categorical_counts = list(npu_code = c(NPU0123 = 2^31)))
  stopifnot(incomplete(stream_npu_counts_from_bundle(too_many, "npu_code", 2^31)))
  fake <- list(categorical_counts = list(npu_code = c(" dnk00001 " = 5L, "npu0123" = 5L, "npu-0123" = 5L,
                                                       "NPU0123 text" = 5L, "NPU123" = 5L)))
  tokens <- stream_npu_counts_from_bundle(fake, npu_code_column_from_names("npu_code"), 25L)
  stopifnot(nrow(tokens) == 2L, setequal(tokens$npu_code, c("DNK00001", "NPU0123")), sum(tokens$n_observed) == 10L)
})
local({
  stopifnot(identical(atlas_run_mode("strict"), "strict"), identical(atlas_run_mode("report"), "report"))
  for (bad in list("s", "rep", "", NA_character_, NULL, c("strict", "report"))) stopifnot(fails(atlas_run_mode(bad)))
  duplicate <- data.frame(table_name = "demo", source_type = "dataset", source = "demo", priority = 1L,
                          profile_mode = "schema", profile_mode = "full", check.names = FALSE)
  stopifnot(fails(validate_source_map(duplicate)))
  path <- tempfile(fileext = ".csv")
  tab <- tempfile(fileext = ".tsv")
  on.exit(unlink(c(path, tab)))
  writeLines(c('"group, name",event_date,patientid', 'broken "record that must never be parsed'), path)
  writeLines(c("group\tevent_date\tpatientid", "unread"), tab)
  file_map <- data.frame(table_name = "demo", source_type = "file", source = path, priority = 1L, profile_mode = "schema")
  calls <- character()
  fake <- list(
    list_tables = function() {
      calls <<- c(calls, "catalogue")
      data.frame(db_name = "fixture", schema = "demo", table = "SDS_pato")
    },
    table_row_count = function(...) { calls <<- c(calls, "count"); 12 },
    table_schema = function(...) { calls <<- c(calls, "schema"); data.frame(column_name = c("patientid", "c_snomedkode")) },
    profile_table = function(...) { calls <<- c(calls, "profile"); stop("unexpected value profile") }
  )
  plan <- function(m) memory_plan_for_sources(m, resolve_dalycare_sources(m, fake))
  file_data <- atlas_profile_schema(file_map)
  stopifnot(identical(atlas_file_header(tab)$column_name, c("group", "event_date", "patientid")),
            identical(file_data$column_profiles$column_name, c("group, name", "event_date", "patientid")),
            all(is.na(file_data$column_profiles$n_available)), all(is.na(file_data$columns$n_missing)),
            all(is.na(file_data$column_profiles$n_distinct_capped)), is.na(file_data$source$n_rows),
            is.na(file_data$source$min_date), !length(file_data$panels), plan(file_map)$chosen_strategy == "file_schema")
  for (header in c('id,"unfinished', "id,id", "id,,value", "")) {
    writeLines(c(header, 'second line should never complete a header"'), path)
    stopifnot(fails(atlas_profile_schema(file_map)))
  }
  for (ext in c("rds", "rdata", "rda")) {
    unsupported <- transform(file_map, source = paste0("fictional.", ext))
    result <- plan(unsupported)
    stopifnot(result$chosen_strategy == "skipped_risky_full_load", grepl("unavailable", result$message),
              fails(atlas_profile_schema(unsupported)))
  }
  skip_file <- transform(file_map, profile_mode = "full", load_strategy = "skip")
  stopifnot(plan(skip_file)$chosen_strategy == "skipped_risky_full_load", !length(calls))
  frame <- data.frame(event_date = as.Date("2024-01-01"), x = 1:10)
  shape <- profile_source(frame, "demo", profile_mode = "schema")
  stopifnot(is.na(shape$source$n_rows), is.na(shape$source$min_date), all(is.na(shape$column_profiles$n_available)),
            all(is.na(profile_column_profiles(frame, "demo", profile_mode = "schema")$mean)))

  map <- data.frame(table_name = "SDS_pato", source = "SDS_pato", source_type = "dataset",
                    priority = 1L, profile_mode = "schema")
  skipped <- transform(map, profile_mode = "full", load_strategy = "skip", allow_full_load = TRUE)
  stopifnot(!atlas_db_requested(skipped), plan(skipped)$chosen_strategy == "skipped_risky_full_load", !length(calls))
  access <- dalycare_access_report
  environment(access) <- environment()
  dalycare_resolve_bootstrap_path <- function(...) stop("unexpected bootstrap")
  read_dalycare_db_access <- function(...) stop("unexpected connection settings")
  stopifnot(access(source_map = skipped, db_adapter = fake)$check_id == "db_access_not_requested",
            access(source_map = file_map)$check_id == "db_access_not_requested",
            access(source_map = map, db_adapter = fake)$check_id == "db_adapter_available", !length(calls))
  resolved <- resolve_dalycare_sources(map, fake)
  stopifnot(identical(calls, "catalogue"), is.na(resolved$row_count),
            memory_plan_for_sources(map, resolved)$chosen_strategy == "db_schema")
  shape <- profile_db_source(map, resolved, fake)
  stopifnot(is.na(shape$source$n_rows), all(is.na(shape$column_profiles$n_missing)),
            identical(calls, c("catalogue", "schema")), fails(profile_db_source(map, resolved, fake, "full")),
            fails(profile_db_source(skipped, resolved, fake)))
  Sys.setenv(DALYCARE_ATLAS_DB_PROFILE = "FALSE")
  stopifnot(plan(transform(map, allow_full_load = TRUE))$chosen_strategy == "skipped_risky_full_load",
            fails(atlas_profile_schema(map, resolved, fake)))
  Sys.setenv(DALYCARE_ATLAS_DB_PROFILE = "TRUE")
  stopifnot(fails(dbi_connection_for(list(other = 1), "fixture")),
            fails(dbi_connection_for(list(fixture = 1, fixture = 2), "fixture")))

  # Isolate all clinical configuration and database probes. The positive
  # control reaches the fake connection only in a selected value mode.
  root <- tempfile()
  preflight <- atlas_clinical_preflight
  environment(preflight) <- environment()
  registry_v2_fields <- function(...) list()
  dbi_connection_for <- function(...) { calls <<- c(calls, "probe"); NULL }
  calls <- character()
  invisible(capture.output(preflight(skipped, fake, root, root, probe = TRUE, resolution = resolved)))
  stopifnot(!length(calls))
  invisible(capture.output(preflight(map, fake, root, root, probe = TRUE, resolution = resolved)))
  stopifnot(identical(calls, "schema"))
  calls <- character()
  invisible(capture.output(preflight(transform(map, profile_mode = "summary"), fake, root, root, probe = TRUE,
                                    resolution = resolved)))
  stopifnot(identical(calls, c("schema", "probe")))
  calls <- character()
  stopifnot(fails(preflight(transform(map, profile_mode = "typo"), fake, root, root, probe = TRUE)),
            !length(calls))
  source <- transform(map, load_status = "partial", resolution_status = "resolved", n_rows = 10,
                      profiled_in_current_run = "TRUE", activation_status = "profiled_current_run")
  status <- normalize_special_manual_run_statuses(sources = source)$sources
  stopifnot(status$profiled_in_current_run == "FALSE", status$activation_status == "incomplete_profile")
  report <- atlas_completion_report
  environment(report) <- environment()
  registry_summary_policy <- function(...) list()
  completion <- report(transform(map, profile_mode = "full"), transform(source, profile_mode = "full"), NULL,
                       root, "fixture", "complete")$summary
  result <- setNames(completion$value, completion$metric)
  stopifnot(result["partial_sources"] == "1", result["profiled_sources"] == "0",
            result["missing_sources"] == "0", result["collection_status"] == "partial",
            result["overall_status"] == "partial")
})
cat("PASS I25 source authority, reviewed keys, aggregate evidence, incomplete streams, treatment unions, exact lab codes, schema-only access and preflight\n")
