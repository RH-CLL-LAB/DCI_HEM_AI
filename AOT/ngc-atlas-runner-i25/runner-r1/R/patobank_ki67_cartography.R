patobank_ki67_empty_validation <- function() {
  empty_df(
    validation_id = character(),
    label = character(),
    status = character(),
    count_display = character(),
    denominator_display = character(),
    percent_display = character(),
    rejection_reason = character(),
    source_table = character(),
    source_column = character(),
    key_columns_used = character(),
    notes = character()
  )
}

patobank_ki67_empty_summary <- function() {
  empty_df(
    metric_id = character(),
    label = character(),
    value_display = character(),
    denominator_display = character(),
    percent_display = character(),
    count_kind = character(),
    status = character(),
    source_scope = character(),
    notes = character()
  )
}

patobank_ki67_empty_code_counts <- function() {
  empty_df(
    canonical_code = character(),
    parsed_percent = integer(),
    aggregate_count_display = character(),
    count_status = character(),
    validation_status = character(),
    notes = character()
  )
}

patobank_ki67_empty_denominator_counts <- function() {
  empty_df(
    denominator_id = character(),
    label = character(),
    numerator_display = character(),
    denominator_display = character(),
    percent_display = character(),
    key_status = character(),
    key_columns_used = character(),
    count_status = character(),
    notes = character()
  )
}

patobank_ki67_empty_outputs <- function() {
  list(
    validation = patobank_ki67_empty_validation(),
    summary = patobank_ki67_empty_summary(),
    code_counts = patobank_ki67_empty_code_counts(),
    denominator_counts = patobank_ki67_empty_denominator_counts(),
    query_templates = character()
  )
}

patobank_ki67_fail_closed_outputs <- function(reason_id,
                                              label,
                                              notes,
                                              source_table = "SDS_pato",
                                              source_column = "c_snomedkode",
                                              query_templates = character()) {
  reason_id <- as.character(reason_id %||% "patobank_ki67_not_computed")
  label <- as.character(label %||% "PATOBANK Ki-67 cartography")
  notes <- as.character(notes %||% "PATOBANK Ki-67 cartography was not computed in this build.")
  denominator_counts <- data.frame(
    denominator_id = c("patient", "investigation", "specimen"),
    label = c(
      "PATOBANK patient coverage",
      "PATOBANK investigation/requisition coverage",
      "PATOBANK specimen/material coverage"
    ),
    numerator_display = "",
    denominator_display = "",
    percent_display = "",
    key_status = reason_id,
    key_columns_used = "",
    count_status = "failed_closed",
    notes = notes,
    stringsAsFactors = FALSE
  )[names(patobank_ki67_empty_denominator_counts())]
  list(
    validation = data.frame(
      validation_id = reason_id,
      label = label,
      status = "failed_closed",
      count_display = "",
      denominator_display = "",
      percent_display = "",
      rejection_reason = "",
      source_table = source_table,
      source_column = source_column,
      key_columns_used = "",
      notes = notes,
      stringsAsFactors = FALSE
    )[names(patobank_ki67_empty_validation())],
    summary = data.frame(
      metric_id = "patobank_ki67_status",
      label = "PATOBANK coded Ki-67 percent evidence coverage",
      value_display = "not computed in this build",
      denominator_display = "",
      percent_display = "",
      count_kind = "not production count",
      status = "failed_closed",
      source_scope = "PATOBANK/SDS_pato coded pathology",
      notes = notes,
      stringsAsFactors = FALSE
    )[names(patobank_ki67_empty_summary())],
    code_counts = data.frame(
      canonical_code = reason_id,
      parsed_percent = NA_integer_,
      aggregate_count_display = "",
      count_status = "failed_closed",
      validation_status = reason_id,
      notes = notes,
      stringsAsFactors = FALSE
    )[names(patobank_ki67_empty_code_counts())],
    denominator_counts = denominator_counts,
    query_templates = query_templates %||% character()
  )
}

patobank_ki67_no_valid_code_counts_row <- function(notes = "PATOBANK source was scanned but no valid AEKI/AEKI-normalized numeric Ki-67 percent codes were found.") {
  data.frame(
    canonical_code = "no_valid_aeki_codes_found",
    parsed_percent = NA_integer_,
    aggregate_count_display = "0",
    count_status = "failed_closed",
    validation_status = "no_valid_aeki_codes_found",
    notes = notes,
    stringsAsFactors = FALSE
  )[names(patobank_ki67_empty_code_counts())]
}

patobank_ki67_required_components <- function() {
  c("validation", "summary", "code_counts", "denominator_counts")
}

patobank_ki67_validate_outputs <- function(outputs) {
  components <- patobank_ki67_required_components()
  rows <- lapply(components, function(component) {
    value <- outputs[[component]]
    n <- if (is.data.frame(value)) nrow(value) else 0L
    data.frame(
      component = component,
      n_rows = n,
      status = if (n > 0L) "ok" else "empty_output_error",
      notes = if (n > 0L) "" else "PATOBANK Ki-67 cartography failed: output file exists but contains no data rows and no fail-closed validation row.",
      stringsAsFactors = FALSE
    )
  })
  bind_rows_base(rows)
}

patobank_ki67_assert_outputs_valid <- function(outputs) {
  audit <- patobank_ki67_validate_outputs(outputs)
  bad <- audit[audit$status == "empty_output_error", , drop = FALSE]
  if (nrow(bad)) {
    stop(
      "PATOBANK Ki-67 cartography failed: output file exists but contains no data rows and no fail-closed validation row.",
      call. = FALSE
    )
  }
  invisible(audit)
}

patobank_ki67_validate_output_files <- function(output_dir) {
  required <- c(
    validation = "patobank_ki67_percent_validation.csv",
    summary = "patobank_ki67_percent_summary.csv",
    code_counts = "patobank_ki67_percent_code_counts.csv",
    denominator_counts = "patobank_ki67_percent_denominator_counts.csv"
  )
  rows <- lapply(names(required), function(component) {
    path <- file.path(output_dir, required[[component]])
    n <- if (file.exists(path)) {
      max(length(readLines(path, warn = FALSE, encoding = "UTF-8")) - 1L, 0L)
    } else {
      0L
    }
    data.frame(
      component = component,
      path = path,
      n_rows = n,
      status = if (n > 0L) "ok" else "empty_output_error",
      notes = if (n > 0L) "" else "PATOBANK Ki-67 cartography failed: output file exists but contains no data rows and no fail-closed validation row.",
      stringsAsFactors = FALSE
    )
  })
  bind_rows_base(rows)
}

patobank_ki67_mojibake_ae_variants <- function() {
  c(
    intToUtf8(c(0x00C3, 0x2020)),
    intToUtf8(c(0x00C3, 0x0192, 0x00E2, 0x20AC, 0x00A0)),
    intToUtf8(c(0x00C3, 0x0192, 0x00E2, 0x20AC, 0x00A0))
  )
}

patobank_ki67_normalize_code <- function(x) {
  out <- toupper(trimws(as.character(x %||% "")))
  out[is.na(out)] <- ""
  out <- gsub("\u00C6", "AE", out, fixed = TRUE)
  out <- gsub("\u00E6", "AE", out, fixed = TRUE)
  for (variant in patobank_ki67_mojibake_ae_variants()) {
    out <- gsub(variant, "AE", out, fixed = TRUE)
  }
  gsub("[^A-Z0-9]", "", out)
}

patobank_ki67_p16_codes <- function() {
  c("FY5015", "FY5016", "M0901K", "M0901L")
}

patobank_ki67_rejection_reason_levels <- function() {
  c(
    "percent_out_of_range",
    "qualitative_code",
    "p16_ki67_dual_stain_or_non_numeric",
    "malformed_encoding",
    "unmapped_candidate",
    "missing_code_value"
  )
}

patobank_ki67_parse_code <- function(x) {
  raw <- as.character(x %||% "")
  normalized <- patobank_ki67_normalize_code(raw)
  parsed <- rep(NA_integer_, length(normalized))
  reason <- rep("unmapped_candidate", length(normalized))
  is_blank <- !nzchar(trimws(raw)) | is.na(raw)
  reason[is_blank] <- "missing_code_value"
  p16 <- normalized %in% patobank_ki67_p16_codes()
  reason[p16] <- "p16_ki67_dual_stain_or_non_numeric"
  aeki_numeric <- grepl("^AEKI[0-9]{3}$", normalized)
  parsed[aeki_numeric] <- suppressWarnings(as.integer(sub("^AEKI", "", normalized[aeki_numeric])))
  reason[aeki_numeric & (is.na(parsed) | parsed < 0L | parsed > 100L)] <- "percent_out_of_range"
  reason[aeki_numeric & !is.na(parsed) & parsed >= 0L & parsed <= 100L] <- "valid_numeric_percent"
  malformed <- !aeki_numeric & grepl("^AEKI", normalized)
  reason[malformed] <- "malformed_encoding"
  qualitative <- !aeki_numeric & !p16 & grepl("KI67|MIB1|PROLIF", normalized)
  reason[qualitative] <- "qualitative_code"
  data.frame(
    raw_code = raw,
    canonical_code = ifelse(aeki_numeric, paste0("AEKI", sprintf("%03d", parsed)), normalized),
    parsed_percent = parsed,
    valid_numeric_percent = reason == "valid_numeric_percent",
    rejection_reason = ifelse(reason == "valid_numeric_percent", "", reason),
    stringsAsFactors = FALSE
  )
}

patobank_ki67_suppress_display <- function(n, min_cell_count = 5L) {
  n_num <- suppressWarnings(as.numeric(n))
  if (is.na(n_num)) return("")
  if (n_num > 0 && n_num < min_cell_count) return(paste0("<", min_cell_count))
  format(n_num, scientific = FALSE, trim = TRUE)
}

patobank_ki67_percent_display <- function(n, denom, min_cell_count = 5L) {
  n_num <- suppressWarnings(as.numeric(n))
  d_num <- suppressWarnings(as.numeric(denom))
  if (is.na(n_num) || is.na(d_num) || d_num <= 0) return("")
  if (n_num > 0 && n_num < min_cell_count) {
    return(paste0("<", round(100 * min_cell_count / d_num, 1), "%"))
  }
  paste0(round(100 * n_num / d_num, 1), "%")
}

# Column names alone do not prove a deduplication key. The registry resolver
# honours explicit disabled or invalid reviews. There is no equivalent reviewed
# contract for investigation or specimen keys in this runner.
patobank_ki67_key_columns <- function(df) {
  columns <- if (is.data.frame(df)) names(df) else as.character(df)
  keys <- list(patient = character(), investigation = character(), specimen = character())
  if (anyDuplicated(columns) || !exists("registry_summary_person_key", mode = "function")) return(keys)
  reviewed <- registry_summary_person_key("SDS_pato", columns)
  if (identical(reviewed$status, "ok") && length(reviewed$key) == 1L &&
      !identical(reviewed$key, "c_snomedkode") && grepl("^[A-Za-z_][A-Za-z0-9_]*$", reviewed$key)) {
    keys$patient <- reviewed$key
  }
  keys
}

# In-memory fixture helper only. The collection path never accepts an adapter
# data frame in lieu of an authorised database relation.
patobank_ki67_outputs_from_frame <- function(df, source_table = "SDS_pato",
                                             source_column = "c_snomedkode",
                                             min_cell_count = 5L) {
  if (!is.data.frame(df) || !nrow(df) || !identical(source_table, "SDS_pato") ||
      !identical(source_column, "c_snomedkode") || !source_column %in% names(df)) {
    return(patobank_ki67_unavailable("source_rows_not_available"))
  }
  keys <- patobank_ki67_key_columns(df)
  if (!length(keys$patient)) return(patobank_ki67_unavailable("needs_person_key"))
  person <- as.character(df[[keys$patient]])
  if (anyNA(person) || any(!nzchar(trimws(person)))) return(patobank_ki67_unavailable("incomplete_person_key"))
  parsed <- patobank_ki67_parse_code(df[[source_column]])
  valid <- parsed$valid_numeric_percent %in% TRUE
  tally <- function(x, keep, label) {
    groups <- split(which(keep), x[keep])
    counts <- data.frame(value = as.character(names(groups)), aggregate_count = lengths(groups),
      person_count = vapply(groups, function(i) length(unique(person[i])), integer(1)),
      stringsAsFactors = FALSE, row.names = NULL)
    names(counts)[1] <- label
    counts
  }
  codes <- tally(parsed$canonical_code, valid, "canonical_code")
  codes$parsed_percent <- as.integer(substring(codes$canonical_code, 5))
  rejected <- tally(parsed$rejection_reason, !valid, "rejection_reason")
  patient <- data.frame(denominator_id = "patient", source_rows = nrow(df), missing_key_rows = 0,
    denominator_count = length(unique(person)), numerator_count = length(unique(person[valid])))
  patobank_ki67_release(codes, rejected, patient, keys, source_table, nrow(df), min_cell_count)
}

patobank_ki67_sql_ident <- function(x) {
  paste0('"', gsub('"', '""', as.character(x %||% "")), '"')
}

patobank_ki67_sql_table <- function(schema, table) {
  paste(patobank_ki67_sql_ident(schema %||% "public"), patobank_ki67_sql_ident(table), sep = ".")
}

patobank_ki67_normalized_sql <- function(alias = "p", column = "c_snomedkode") {
  col <- paste0(alias, ".", patobank_ki67_sql_ident(column))
  paste0(
    "upper(regexp_replace(replace(replace(replace(", col, "::text, ",
    "'\u00C6', 'AE'), '", intToUtf8(c(0x00C3, 0x2020)), "', 'AE'), '",
    intToUtf8(c(0x00C3, 0x0192, 0x00E2, 0x20AC, 0x00A0)), "', 'AE'), ",
    "'[^A-Za-z0-9]', '', 'g'))"
  )
}

patobank_ki67_valid_predicate_sql <- function(norm_expr) {
  paste0("(", norm_expr, " ~ '^AEKI(0[0-9]{2}|100)$')")
}

patobank_ki67_code_counts_sql <- function(schema = "public", table = "SDS_pato", source_column = "c_snomedkode",
                                         person_key = character()) {
  if (length(person_key) != 1L) return("-- NOT EXECUTABLE: reviewed patient key unavailable")
  ref <- patobank_ki67_sql_table(schema, table)
  norm <- patobank_ki67_normalized_sql("p", source_column)
  paste0(
    "with coded as (\n",
    "  select ", norm, " as canonical_code, p.", patobank_ki67_sql_ident(person_key), " as person_key\n",
    "  from ", ref, " p\n",
    "), valid_codes as (\n",
    "  select canonical_code, person_key, substring(canonical_code from 5 for 3)::integer as parsed_percent\n",
    "  from coded\n",
    "  where ", patobank_ki67_valid_predicate_sql("canonical_code"), "\n",
    ")\n",
    "select canonical_code, parsed_percent, count(*) as aggregate_count, count(distinct person_key) as person_count\n",
    "from valid_codes\n",
    "group by canonical_code, parsed_percent\n",
    "order by parsed_percent, canonical_code;"
  )
}

patobank_ki67_rejection_counts_sql <- function(schema = "public", table = "SDS_pato", source_column = "c_snomedkode",
                                               person_key = character()) {
  if (length(person_key) != 1L) return("-- NOT EXECUTABLE: reviewed patient key unavailable")
  ref <- patobank_ki67_sql_table(schema, table)
  norm <- patobank_ki67_normalized_sql("p", source_column)
  raw_col <- paste0("p.", patobank_ki67_sql_ident(source_column))
  p16_sql <- paste0("'", paste(patobank_ki67_p16_codes(), collapse = "', '"), "'")
  paste0(
    "with coded as (\n",
    "  select ", raw_col, "::text as raw_code, ", norm, " as canonical_code, p.", patobank_ki67_sql_ident(person_key), " as person_key\n",
    "  from ", ref, " p\n",
    "), classified as (\n",
    "  select person_key, case\n",
    "    when raw_code is null or btrim(raw_code) = '' then 'missing_code_value'\n",
    "    when canonical_code in (", p16_sql, ") then 'p16_ki67_dual_stain_or_non_numeric'\n",
    "    when ", patobank_ki67_valid_predicate_sql("canonical_code"), " then 'valid_numeric_percent'\n",
    "    when canonical_code ~ '^AEKI[0-9]{3}$' then 'percent_out_of_range'\n",
    "    when canonical_code ~ '^AEKI' then 'malformed_encoding'\n",
    "    when canonical_code ~ '(KI67|MIB1|PROLIF)' then 'qualitative_code'\n",
    "    else 'unmapped_candidate'\n",
    "  end as rejection_reason\n",
    "  from coded\n",
    ")\n",
    "select rejection_reason, count(*) as aggregate_count, count(distinct person_key) as person_count\n",
    "from classified\n",
    "where rejection_reason <> 'valid_numeric_percent'\n",
    "group by rejection_reason\n",
    "order by rejection_reason;"
  )
}

patobank_ki67_denominator_sql <- function(schema = "public", table = "SDS_pato", source_column = "c_snomedkode",
                                          key_columns = character(), denominator_id = "patient") {
  if (length(key_columns) != 1L || !identical(denominator_id, "patient")) return("")
  ref <- patobank_ki67_sql_table(schema, table)
  norm <- patobank_ki67_normalized_sql("p", source_column)
  key_expr <- paste0("p.", patobank_ki67_sql_ident(key_columns))
  key_not_null <- paste0("(", key_expr, " is not null and btrim(", key_expr, "::text, E' \\t\\r\\n') <> '')")
  valid <- patobank_ki67_valid_predicate_sql(norm)
  paste0(
    "select '", denominator_id, "' as denominator_id,\n",
    "       count(*) as source_rows, count(*) filter (where not ", key_not_null, ") as missing_key_rows,\n",
    "       count(distinct ", key_expr, ") filter (where ", key_not_null, ") as denominator_count,\n",
    "       count(distinct ", key_expr, ") filter (where ", key_not_null, " and ", valid, ") as numerator_count\n",
    "from ", ref, " p;"
  )
}

patobank_ki67_query_templates_for_columns <- function(schema = "public", table = "SDS_pato",
                                                      source_column = "c_snomedkode",
                                                      key_columns = list(patient = character(), investigation = character(), specimen = character())) {
  if (length(key_columns$patient) != 1L) return(character())
  parts <- c(
    "-- query_id: patobank_ki67_percent_code_counts\n-- Aggregate valid AEKI000-AEKI100 code counts; no identifiers, dates, text, snippets, or raw rows emitted.",
    patobank_ki67_code_counts_sql(schema, table, source_column, key_columns$patient),
    "-- query_id: patobank_ki67_rejected_candidate_counts\n-- Aggregate rejected Ki-67-like/pathology code validation metadata by reason; no identifiers, dates, text, snippets, or raw rows emitted.",
    patobank_ki67_rejection_counts_sql(schema, table, source_column, key_columns$patient)
  )
  for (denom in c("patient", "investigation", "specimen")) {
    cols <- key_columns[[denom]] %||% character()
    sql <- patobank_ki67_denominator_sql(schema, table, source_column, cols, denom)
    parts <- c(
      parts,
      paste0("-- query_id: patobank_ki67_", denom, "_coverage\n-- Aggregate ", denom, " denominator; key values are used only inside count(distinct ...) and are not emitted."),
      if (nzchar(sql)) sql else paste0("-- NOT EXECUTABLE: ", denom, " key unavailable")
    )
  }
  paste(parts, collapse = "\n\n")
}

patobank_ki67_source_location <- function(source_resolution = NULL, sources = NULL, source_map = NULL) {
  # Only the selected, successfully profiled DB source can authorise this
  # extra pass. Candidate lists and near matches are never authority.
  if (!isTRUE(atlas_db_profile_enabled())) return(NULL)
  inputs <- list(source_map, source_resolution, sources)
  if (!all(vapply(inputs, function(x) is.data.frame(x) && !anyDuplicated(names(x)) &&
      all(c("table_name", "source", "source_type") %in% names(x)), logical(1)))) return(NULL)
  index <- lapply(inputs, function(x) which(x$table_name == "SDS_pato"))
  if (any(lengths(index) != 1L)) return(NULL)
  rows <- Map(function(x, i) x[i, , drop = FALSE], inputs, index)
  selected <- rows[[1]]
  resolved <- rows[[2]]
  loaded <- rows[[3]]
  if (!all(vapply(rows, function(x) isTRUE(x$source_type == "dataset" &&
      x$source == selected$source), logical(1)))) return(NULL)
  if (!all(c("source_index", "resolution_status", "n_matches", "db_name", "schema", "table") %in% names(resolved)) ||
      !all(c("load_status", "resolution_status", "chosen_strategy", "profile_mode", "db_name", "schema",
             "table", "n_rows") %in% names(loaded)) || !"profile_mode" %in% names(selected)) return(NULL)
  aliases <- c("SDS_pato", "pato")
  requested <- source_record_value(selected, "load_strategy", "auto")
  if (!isTRUE(selected$source %in% aliases && requested %in% c("auto", "db_aggregate", "db_chunked") &&
      selected$profile_mode %in% c("summary", "full") && loaded$profile_mode == selected$profile_mode &&
      resolved$source_index == index[[1]] && sum(source_resolution$source_index == index[[1]]) == 1L &&
      resolved$resolution_status == "resolved" && resolved$n_matches == 1L &&
      loaded$resolution_status == "resolved" && loaded$load_status == "ok" &&
      loaded$chosen_strategy %in% c("db_aggregate", "db_chunked") && resolved$table %in% aliases)) return(NULL)
  if ("load_strategy" %in% names(resolved) && !isTRUE(resolved$load_strategy == requested)) return(NULL)
  if ("memory_status" %in% names(loaded) && !isTRUE(loaded$memory_status == "ok")) return(NULL)
  for (field in c("db_name", "schema", "table")) {
    actual <- as.character(resolved[[field]])
    if (!isTRUE(!is.na(actual) && nzchar(trimws(actual)) && !grepl('[[:cntrl:]";]', actual) &&
        loaded[[field]] == actual && source_record_value(selected, field, actual) == actual)) return(NULL)
  }
  n <- suppressWarnings(as.numeric(loaded$n_rows))
  if (!isTRUE(is.finite(n) && n >= 0 && n == floor(n))) return(NULL)
  if ("row_count" %in% names(resolved) && !is.na(resolved$row_count) && !isTRUE(resolved$row_count == n)) return(NULL)
  list(db_name = as.character(resolved$db_name), schema = as.character(resolved$schema),
       table = as.character(resolved$table), n_rows = n)
}

patobank_ki67_has_adapter <- function(db_adapter, db_name) {
  if (is.null(db_adapter) || length(db_name) != 1L || is.na(db_name) || !nzchar(trimws(db_name))) return(FALSE)
  connections <- db_adapter$connections
  if (is.null(connections)) return(is.function(db_adapter$patobank_ki67_query))
  is.list(connections) && sum(names(connections) %in% db_name) == 1L && !is.null(connections[[db_name]])
}

patobank_ki67_query <- function(db_adapter, sql, db_name = "") {
  if (!patobank_ki67_has_adapter(db_adapter, db_name)) stop("No exact PATOBANK database binding.", call. = FALSE)
  if (is.function(db_adapter$patobank_ki67_query)) return(db_adapter$patobank_ki67_query(sql = sql, db_name = db_name))
  DBI::dbGetQuery(db_adapter$connections[[db_name]], sql)
}

patobank_ki67_unavailable <- function(reason) {
  notes <- switch(reason,
    source_relation_not_found = "No eligible, uniquely resolved and profiled PATOBANK database source.",
    required_code_column_missing = "The exact pathology code field could not be verified.",
    needs_person_key = "A reviewed, present person key is required.",
    incomplete_person_key = "Person linkage is incomplete.",
    no_valid_aeki_codes_found = "No valid coded Ki-67 percent rows were found.",
    withheld_privacy = "Coverage withheld under the disclosure rules.",
    "Aggregate results were unavailable or inconsistent.")
  patobank_ki67_fail_closed_outputs(reason, "PATOBANK coded Ki-67 percent coverage", notes)
}

patobank_ki67_build_outputs <- function(project_root = ".", db_adapter = NULL, source_resolution = NULL,
                                        sources = NULL, min_cell_count = atlas_min_cell_count(), source_map = NULL) {
  loc <- patobank_ki67_source_location(source_resolution, sources, source_map)
  if (is.null(loc) || !patobank_ki67_has_adapter(db_adapter, loc$db_name) || !is.function(db_adapter$table_schema)) {
    return(patobank_ki67_unavailable("source_relation_not_found"))
  }
  schema <- tryCatch(db_adapter$table_schema(loc$db_name, loc$schema, loc$table), error = function(e) NULL)
  if (!is.data.frame(schema) || !"column_name" %in% names(schema) ||
      !"c_snomedkode" %in% schema$column_name || anyDuplicated(schema$column_name)) {
    return(patobank_ki67_unavailable("required_code_column_missing"))
  }
  keys <- patobank_ki67_key_columns(schema$column_name)
  if (!length(keys$patient)) return(patobank_ki67_unavailable("needs_person_key"))
  query <- function(sql) tryCatch(patobank_ki67_query(db_adapter, sql, loc$db_name), error = function(e) NULL)
  patient <- query(patobank_ki67_denominator_sql(loc$schema, loc$table, "c_snomedkode", keys$patient))
  if (!patobank_ki67_valid_denominator(patient, loc$n_rows)) return(patobank_ki67_unavailable("aggregate_query_failed"))
  if (patient$missing_key_rows != 0) return(patobank_ki67_unavailable("incomplete_person_key"))
  codes <- query(patobank_ki67_code_counts_sql(loc$schema, loc$table, "c_snomedkode", keys$patient))
  if (!is.data.frame(codes)) return(patobank_ki67_unavailable("aggregate_query_failed"))
  rejected <- query(patobank_ki67_rejection_counts_sql(loc$schema, loc$table, "c_snomedkode", keys$patient))
  out <- patobank_ki67_release(codes, rejected, patient, keys, paste(loc$db_name, loc$schema, loc$table, sep = "."),
                               loc$n_rows, min_cell_count)
  if (any(out$summary$status == "valid_numeric_percent_evidence_found")) {
    out$query_templates <- patobank_ki67_query_templates_for_columns(loc$schema, loc$table, "c_snomedkode", keys)
  }
  out
}

patobank_ki67_whole_counts <- function(x) {
  is.numeric(x) && all(is.finite(x) & x >= 0 & x <= 2^53 - 1 & x == floor(x))
}

patobank_ki67_valid_denominator <- function(patient, source_rows) {
  metrics <- c("source_rows", "missing_key_rows", "numerator_count", "denominator_count")
  is.data.frame(patient) && nrow(patient) == 1L && !anyDuplicated(names(patient)) &&
    all(c("denominator_id", metrics) %in% names(patient)) && isTRUE(patient$denominator_id == "patient") &&
    all(vapply(patient[metrics], patobank_ki67_whole_counts, logical(1))) &&
    isTRUE(patient$source_rows == source_rows && patient$missing_key_rows <= source_rows &&
      patient$numerator_count <= patient$denominator_count && patient$denominator_count <= source_rows)
}

# Release only complete raw aggregates. Display strings and unavailable status
# rows never enter the calculation, even when a query returns no groups.
patobank_ki67_release <- function(codes, rejected, patient, key_columns, source_table, source_rows, min_cell_count) {
  k <- normalize_min_cell_count(min_cell_count)
  failed <- function() patobank_ki67_unavailable("aggregate_query_failed")
  valid_groups <- function(x, fields) {
    is.data.frame(x) && !anyDuplicated(names(x)) &&
      all(c(fields, "aggregate_count", "person_count") %in% names(x)) &&
      patobank_ki67_whole_counts(x$aggregate_count) && patobank_ki67_whole_counts(x$person_count) &&
      all(x$person_count > 0 & x$person_count <= x$aggregate_count)
  }
  if (!patobank_ki67_valid_denominator(patient, source_rows) ||
      !valid_groups(codes, c("canonical_code", "parsed_percent")) ||
      !valid_groups(rejected, "rejection_reason") || patient$missing_key_rows != 0) return(failed())
  n <- as.numeric(patient$numerator_count)
  d <- as.numeric(patient$denominator_count)
  valid_total <- sum(as.numeric(codes$aggregate_count))
  reason_levels <- patobank_ki67_rejection_reason_levels()
  if (anyDuplicated(codes$canonical_code) || anyDuplicated(rejected$rejection_reason) ||
      any(!rejected$rejection_reason %in% reason_levels) ||
      !patobank_ki67_whole_counts(codes$parsed_percent) ||
      any(codes$parsed_percent > 100) ||
      !isTRUE(all(as.character(codes$canonical_code) == sprintf("AEKI%03d", as.integer(codes$parsed_percent)))) ||
      valid_total + sum(as.numeric(rejected$aggregate_count)) != source_rows ||
      any(codes$person_count > n) || n > sum(as.numeric(codes$person_count)) ||
      any(rejected$person_count > d) || d - n > sum(as.numeric(rejected$person_count))) return(failed())
  if (valid_total == 0) return(patobank_ki67_unavailable("no_valid_aeki_codes_found"))
  small <- function(counts) any(counts > 0 & counts < k)
  people <- as.numeric(codes$person_count)
  if (small(c(n, d, d - n, source_rows - valid_total, people, n - people, d - people))) {
    return(patobank_ki67_unavailable("withheld_privacy"))
  }
  code_counts <- data.frame(
    canonical_code = as.character(codes$canonical_code),
    parsed_percent = as.integer(codes$parsed_percent),
    aggregate_count_display = vapply(as.numeric(codes$aggregate_count), patobank_ki67_suppress_display, character(1), min_cell_count = k),
    count_status = "aggregate_count_available", validation_status = "valid_numeric_percent_code",
    notes = "Verified aggregate count of coded rows.", stringsAsFactors = FALSE
  )[names(patobank_ki67_empty_code_counts())]
  denominator_counts <- patobank_ki67_unavailable("needs_person_key")$denominator_counts
  denominator_counts$key_status <- "reviewed_key_unavailable"
  denominator_counts$notes <- "No reviewed key definition for this denominator."
  denominator_counts[1, ] <- data.frame(
    denominator_id = "patient", label = "PATOBANK patient coverage",
    numerator_display = patobank_ki67_suppress_display(n, k),
    denominator_display = patobank_ki67_suppress_display(d, k),
    percent_display = patobank_ki67_percent_display(n, d, k),
    key_status = "validated_aggregate_key_available", key_columns_used = key_columns$patient,
    count_status = "aggregate_count_available", notes = "Distinct people with complete reviewed linkage.",
    stringsAsFactors = FALSE
  )[names(patobank_ki67_empty_denominator_counts())]
  reason_counts <- stats::setNames(numeric(length(reason_levels)), reason_levels)
  reason_counts[as.character(rejected$rejection_reason)] <- as.numeric(rejected$aggregate_count)
  rejected_people <- as.numeric(rejected$person_count)
  if (small(c(rejected_people, d - rejected_people))) reason_counts[] <- NA_real_
  validation_reasons <- data.frame(
    validation_id = paste0("rejected_", reason_levels),
    label = paste("Rejected candidate:", reason_levels),
    status = ifelse(!is.na(reason_counts) & reason_counts > 0, "rejected_candidate_observed",
      ifelse(is.na(reason_counts), "withheld_privacy", "no_rejected_candidate_observed")
    ),
    count_display = ifelse(
      is.na(reason_counts),
      "",
      vapply(reason_counts, patobank_ki67_suppress_display, character(1), min_cell_count = min_cell_count)
    ),
    denominator_display = "",
    percent_display = "",
    rejection_reason = reason_levels,
    source_table = source_table,
    source_column = "c_snomedkode",
    key_columns_used = "",
    notes = "Aggregate validation metadata only; not valid numeric Ki-67 percent evidence.",
    stringsAsFactors = FALSE
  )[names(patobank_ki67_empty_validation())]
  validation <- bind_rows_base(list(
    data.frame(
      validation_id = "source_relation",
      label = "PATOBANK/SDS_pato source relation",
      status = "source_rows_available",
      count_display = "",
      denominator_display = "",
      percent_display = "",
      rejection_reason = "",
      source_table = source_table,
      source_column = "c_snomedkode",
      key_columns_used = "",
      notes = "Counts reconciled to the source with complete reviewed linkage.",
      stringsAsFactors = FALSE
    ),
    data.frame(
      validation_id = "valid_numeric_percent_rows",
      label = "Valid AEKI/AEKI-normalized Ki-67 percent code rows",
      status = "valid_numeric_percent_evidence_found",
      count_display = patobank_ki67_suppress_display(valid_total, k),
      denominator_display = "",
      percent_display = "",
      rejection_reason = "",
      source_table = source_table,
      source_column = "c_snomedkode",
      key_columns_used = "",
      notes = "Valid code rows are source-coverage evidence only.",
      stringsAsFactors = FALSE
    ),
    validation_reasons
  ))
  summary <- data.frame(
    metric_id = c("source_scope", "valid_code_rows", paste0(denominator_counts$denominator_id, "_coverage")),
    label = c(
      "PATOBANK/SDS_pato source denominator",
      "Valid coded Ki-67 percent rows",
      denominator_counts$label
    ),
    value_display = c(
      "PATOBANK source coverage, not disease-specific completeness",
      patobank_ki67_suppress_display(valid_total, k),
      denominator_counts$numerator_display
    ),
    denominator_display = c("", "", denominator_counts$denominator_display),
    percent_display = c("", "", denominator_counts$percent_display),
    count_kind = c("source scope", "aggregate evidence rows", denominator_counts$denominator_id),
    status = c("source_coverage_cartography", "valid_numeric_percent_evidence_found", denominator_counts$count_status),
    source_scope = "PATOBANK/SDS_pato coded pathology",
    notes = c(
      "Denominator is PATOBANK/SDS_pato source coverage, not disease-specific clinical completeness.",
      "Valid AEKI/AEKI-normalized code rows only; raw pathology text is not emitted.",
      denominator_counts$notes
    ),
    stringsAsFactors = FALSE
  )[names(patobank_ki67_empty_summary())]
  list(
    validation = validation[names(patobank_ki67_empty_validation())],
    summary = summary,
    code_counts = code_counts,
    denominator_counts = denominator_counts,
    query_templates = character()
  )
}

patobank_ki67_write_outputs <- function(outputs, output_dir) {
  dir_create(output_dir)
  patobank_ki67_assert_outputs_valid(outputs)
  paths <- list(
    validation = write_csv(outputs$validation %||% patobank_ki67_empty_validation(), file.path(output_dir, "patobank_ki67_percent_validation.csv")),
    summary = write_csv(outputs$summary %||% patobank_ki67_empty_summary(), file.path(output_dir, "patobank_ki67_percent_summary.csv")),
    code_counts = write_csv(outputs$code_counts %||% patobank_ki67_empty_code_counts(), file.path(output_dir, "patobank_ki67_percent_code_counts.csv")),
    denominator_counts = write_csv(outputs$denominator_counts %||% patobank_ki67_empty_denominator_counts(), file.path(output_dir, "patobank_ki67_percent_denominator_counts.csv"))
  )
  query_path <- file.path(output_dir, "patobank_ki67_percent_query_templates.sql")
  writeLines(outputs$query_templates %||% character(), query_path, useBytes = TRUE)
  paths$query_templates <- query_path
  file_audit <- patobank_ki67_validate_output_files(output_dir)
  if (any(file_audit$status == "empty_output_error")) {
    stop(
      "PATOBANK Ki-67 cartography failed: output file exists but contains no data rows and no fail-closed validation row.",
      call. = FALSE
    )
  }
  paths
}

patobank_ki67_read_outputs <- function(output_dir) {
  read_or_empty <- function(name, empty) {
    path <- file.path(output_dir, name)
    if (file.exists(path)) read_delimited_file(path) else empty
  }
  list(
    validation = read_or_empty("patobank_ki67_percent_validation.csv", patobank_ki67_empty_validation()),
    summary = read_or_empty("patobank_ki67_percent_summary.csv", patobank_ki67_empty_summary()),
    code_counts = read_or_empty("patobank_ki67_percent_code_counts.csv", patobank_ki67_empty_code_counts()),
    denominator_counts = read_or_empty("patobank_ki67_percent_denominator_counts.csv", patobank_ki67_empty_denominator_counts()),
    query_templates = if (file.exists(file.path(output_dir, "patobank_ki67_percent_query_templates.sql"))) {
      paste(readLines(file.path(output_dir, "patobank_ki67_percent_query_templates.sql"), warn = FALSE), collapse = "\n")
    } else {
      ""
    }
  )
}
