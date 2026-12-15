normalize_atlas_logical <- function(x, default = FALSE) {
  x <- tolower(trimws(as.character(x[[1]] %||% "")))
  if (x %in% c("true", "t", "yes", "y", "1")) return(TRUE)
  if (x %in% c("false", "f", "no", "n", "0")) return(FALSE)
  default
}

normalize_positive_integer <- function(x, default) {
  out <- suppressWarnings(as.integer(x[[1]] %||% default))
  if (is.na(out) || out <= 0L) return(default)
  out
}

source_record_value <- function(record, name, default = "") {
  if (!name %in% names(record)) return(default)
  value <- record[[name]][[1]] %||% default
  value <- trimws(as.character(value))
  if (!nzchar(value) || is.na(value)) return(default)
  value
}

source_record_logical <- function(record, name, default = FALSE) {
  if (!name %in% names(record)) return(default)
  normalize_atlas_logical(record[[name]][[1]], default = default)
}

source_record_integer <- function(record, name, default) {
  if (!name %in% names(record)) return(default)
  normalize_positive_integer(record[[name]][[1]], default = default)
}

empty_source_resolution_tables <- function() {
  empty_df(db_name = character(), schema = character(), table = character())
}

new_db_budget_context <- function(table_name, row_count) {
  query_log <- list()
  budget_actions <- list()
  action_keys <- character()
  add_log <- function(column_name = "", query_category = "", status = "ok",
                      budget_decision = "executed", message = "", elapsed_ms = NA_real_,
                      strategy = "sql_aggregate", chunks_fetched = NA_integer_) {
    query_log[[length(query_log) + 1L]] <<- data.frame(
      table_name = table_name %||% "",
      column_name = column_name %||% "",
      query_category = query_category %||% "",
      strategy = strategy %||% "",
      estimated_rows = suppressWarnings(as.numeric(row_count %||% NA_real_)),
      chunks_fetched = suppressWarnings(as.integer(chunks_fetched %||% NA_integer_)),
      status = status %||% "",
      budget_decision = budget_decision %||% "",
      elapsed_ms = suppressWarnings(as.numeric(elapsed_ms %||% NA_real_)),
      message = message %||% "",
      stringsAsFactors = FALSE
    )
  }
  add_action <- function(column_name = "", query_category = "", reason = "",
                         current_behavior = "Exact aggregate skipped by DB budget.",
                         recommended_action = "Review the configured query budget before requesting an exact run.") {
    key <- paste(table_name, query_category, column_name, sep = "\r")
    if (key %in% action_keys) return(invisible(FALSE))
    action_keys <<- c(action_keys, key)
    budget_actions[[length(budget_actions) + 1L]] <<- data.frame(
      severity = "warning",
      category = "DB budget",
      action_id = "db_budget_skipped",
      table_name = table_name %||% "",
      column_name = column_name %||% "",
      query_category = query_category %||% "",
      estimated_rows = suppressWarnings(as.numeric(row_count %||% NA_real_)),
      reason = reason %||% "",
      current_behavior = current_behavior,
      recommended_action = recommended_action,
      stringsAsFactors = FALSE
    )
    invisible(TRUE)
  }
  should_skip <- function(query_category, row_limit, column_name = "", reason = "") {
    n <- suppressWarnings(as.numeric(row_count %||% NA_real_))
    if (!atlas_db_budget_mode() || is.na(n) || n <= row_limit) return(FALSE)
    msg <- if (nzchar(reason)) reason else paste0("estimated_rows=", n, " exceeds budget_rows=", row_limit)
    add_log(column_name, query_category, "budget_skipped", "skipped_by_row_budget", msg)
    add_action(column_name, query_category, msg)
    TRUE
  }
  list(
    table_name = table_name,
    row_count = row_count,
    add_log = add_log,
    add_action = add_action,
    should_skip = should_skip,
    query_log = function() bind_rows_base(query_log),
    budget_actions = function() bind_rows_base(budget_actions)
  )
}

normalize_table_locations <- function(tables) {
  if (!is.data.frame(tables) || !nrow(tables)) return(empty_source_resolution_tables())
  aliases <- list(
    db_name = c("db_name", "database", "database_name", "dbname"),
    schema = c("schema", "table_schema", "schema_name"),
    table = c("table", "table_name", "relation", "name")
  )
  out <- data.frame(.row = seq_len(nrow(tables)), stringsAsFactors = FALSE)
  for (nm in names(aliases)) {
    hit <- intersect(aliases[[nm]], names(tables))[1] %||% NA_character_
    out[[nm]] <- if (is.na(hit)) rep("", nrow(tables)) else trimws(as.character(tables[[hit]]))
  }
  out$.row <- NULL
  out <- out[nzchar(out$table), , drop = FALSE]
  rownames(out) <- NULL
  out
}

format_table_locations <- function(locations, limit = 10L) {
  if (!is.data.frame(locations) || nrow(locations) == 0) return("")
  keep <- seq_len(min(nrow(locations), limit))
  out <- paste(locations$db_name[keep], locations$schema[keep], locations$table[keep], sep = ".")
  if (nrow(locations) > limit) out <- c(out, paste0("+", nrow(locations) - limit, " more"))
  paste(out, collapse = "; ")
}

format_table_row_counts <- function(db_adapter, locations, limit = 10L) {
  if (!is.data.frame(locations) || nrow(locations) == 0) return("")
  keep <- seq_len(min(nrow(locations), limit))
  out <- vapply(keep, function(i) {
    n <- adapter_table_row_count(db_adapter, locations$db_name[[i]], locations$schema[[i]], locations$table[[i]])
    count <- if (is.na(n)) "unavailable" else as.character(format(n, scientific = FALSE, trim = TRUE))
    paste0(locations$db_name[[i]], ".", locations$schema[[i]], ".", locations$table[[i]], "=", count)
  }, character(1))
  if (nrow(locations) > limit) out <- c(out, paste0("+", nrow(locations) - limit, " more"))
  paste(out, collapse = "; ")
}

rank_table_candidates <- function(candidates, tables, limit = 5L) {
  candidate_keys <- normalized_table_key(candidates)
  candidate_keys <- candidate_keys[nzchar(candidate_keys)]
  if (!length(candidate_keys)) return(tables[0, , drop = FALSE])
  table_keys <- normalized_table_key(tables$table)
  scores <- vapply(seq_along(table_keys), function(i) {
    key <- table_keys[[i]]
    if (!nzchar(key)) return(Inf)
    overlaps <- vapply(candidate_keys, function(candidate_key) {
      grepl(key, candidate_key, fixed = TRUE) || grepl(candidate_key, key, fixed = TRUE)
    }, logical(1))
    if (any(overlaps)) {
      return(0)
    }
    min(as.numeric(adist(key, candidate_keys, partial = TRUE)))
  }, numeric(1))
  order_ix <- order(scores, tables$db_name, tables$schema, tables$table)
  order_ix <- order_ix[is.finite(scores[order_ix])]
  if (!length(order_ix)) return(tables[0, , drop = FALSE])
  tables[head(order_ix, limit), , drop = FALSE]
}

normalized_table_key <- function(x) {
  x <- as.character(x)
  x <- gsub("\u00c3\u00b8|\u00f8|\u00d8", "oe", x)
  x <- gsub("\u00c3\u00a6|\u00e6|\u00c6", "ae", x)
  x <- gsub("\u00c3\u00a5|\u00e5|\u00c5", "aa", x)
  folded <- suppressWarnings(iconv(x, from = "", to = "ASCII//TRANSLIT", sub = ""))
  folded[is.na(folded)] <- x[is.na(folded)]
  gsub("[^a-z0-9]", "", tolower(folded))
}

adapter_table_row_count <- function(db_adapter, db_name, schema, table) {
  if (is.null(db_adapter) || !is.function(db_adapter$table_row_count)) return(NA_real_)
  value <- tryCatch(db_adapter$table_row_count(db_name, schema, table), error = function(e) NA_real_)
  suppressWarnings(as.numeric(value[[1]] %||% NA_real_))
}

dbi_list_tables <- function(connections, known) {
  rows <- lapply(names(connections), function(db_name) {
    conn <- connections[[db_name]]
    schemas <- unique(known$schema[known$db_name == db_name])
    if (!length(schemas)) schemas <- unique(known$schema)
    schema_sql <- paste(as.character(DBI::dbQuoteString(conn, schemas)), collapse = ", ")
    sql <- paste(
      "select current_database() as db_name, table_schema as schema, table_name as table",
      "from information_schema.tables",
      "where table_schema in (", schema_sql, ")",
      "and table_type in ('BASE TABLE', 'VIEW')"
    )
    out <- tryCatch(DBI::dbGetQuery(conn, sql), error = function(e) empty_source_resolution_tables())
    if (!"db_name" %in% names(out)) out$db_name <- db_name
    out
  })
  normalize_table_locations(bind_rows_base(rows))
}

dbi_connection_for <- function(connections, db_name) {
  if (db_name %in% names(connections)) return(connections[[db_name]])
  if (length(connections) == 1L) return(connections[[1]])
  stop("No DB connection found for database: ", db_name, call. = FALSE)
}

dbi_table_schema <- function(connections, db_name, schema, table) {
  conn <- dbi_connection_for(connections, db_name)
  sql <- paste0(
    "select column_name, data_type, udt_name, ordinal_position ",
    "from information_schema.columns where table_schema = ",
    DBI::dbQuoteString(conn, schema),
    " and table_name = ",
    DBI::dbQuoteString(conn, table),
    " order by ordinal_position"
  )
  DBI::dbGetQuery(conn, sql)
}

dbi_table_ref <- function(conn, schema, table) {
  if (!nzchar(schema %||% "")) return(as.character(DBI::dbQuoteIdentifier(conn, table)))
  paste(DBI::dbQuoteIdentifier(conn, schema), DBI::dbQuoteIdentifier(conn, table), sep = ".")
}

dbi_table_row_count <- function(connections, db_name, schema, table, in_snapshot=FALSE) {
  conn <- dbi_connection_for(connections, db_name)
  out <- dbi_source_query(conn, paste0("select count(*) as n_rows from ", dbi_table_ref(conn, schema, table)), in_snapshot)
  n <- suppressWarnings(as.numeric(out$n_rows))
  if (length(n)!=1L || !is.finite(n) || n<0 || n!=floor(n) || n>2^53-1)
    stop("Invalid row count from data source",call.=FALSE)
  n
}

# The caller explicitly declares whether this connection is in its existing
# read-only snapshot. Never begin or commit a transaction on its behalf.
dbi_source_query <- function(conn,sql,in_snapshot=FALSE,fallback) {
  if (!is.logical(in_snapshot) || length(in_snapshot)!=1L || is.na(in_snapshot))
    stop("Invalid snapshot setting",call.=FALSE)
  if (in_snapshot) {
    # Savepoint control errors must escape, even for an optional metric.
    result <- atlas_bounded_snapshot_query(conn,sql)
    if (identical(result$status,"ok")) return(result$groups)
  } else {
    result <- tryCatch(DBI::dbGetQuery(conn,sql),error=function(e)NULL)
    if (is.data.frame(result)) return(result)
  }
  if (missing(fallback)) stop("Unable to read required aggregate",call.=FALSE)
  fallback
}

dbi_column_profile_bundle <- function(conn, table_ref, schema_info, table_name, row_count, profile_mode,
                                      profile_strategy = "sql_aggregate", top_n = 10L,
                                      min_cell_count = atlas_min_cell_count(),
                                      budget_context = new_db_budget_context(table_name, row_count)) {
  profile_strategy <- profile_strategy %||% "sql_aggregate"
  if (identical(profile_strategy, "schema_metadata")) {
    return(list(
      column_profiles = dbi_schema_column_profiles(schema_info, table_name, row_count),
      column_top_values = empty_column_top_values(),
      categorical_counts = list(),
      date_year_counts = list()
    ))
  }
  if (identical(profile_strategy, "stream_column")) {
    return(dbi_stream_column_profiles(
      conn = conn,
      table_ref = table_ref,
      schema_info = schema_info,
      table_name = table_name,
      row_count = row_count,
      profile_mode = profile_mode,
      top_n = top_n,
      min_cell_count = min_cell_count,
      budget_context = budget_context
    ))
  }
  list(
    column_profiles = dbi_column_profiles(conn, table_ref, schema_info, table_name, row_count, profile_mode),
    column_top_values = NULL,
    categorical_counts = list(),
    date_year_counts = list()
  )
}

dbi_schema_column_profiles <- function(schema_info, table_name, row_count) {
  if (!nrow(schema_info)) return(empty_column_profiles())
  rows <- lapply(seq_len(nrow(schema_info)), function(i) {
    info <- schema_info[i, , drop = FALSE]
    column_name <- as.character(info$column_name[[1]])
    column_type <- as.character(info$data_type[[1]] %||% "")
    column_class <- as.character(info$udt_name[[1]] %||% column_type)
    is_sensitive <- is_sensitive_column(column_name)
    date_rule <- atlas_date_rule(table_name,column_name)
    is_sql_date <- sql_type_is_date(column_type, column_class)
    is_text_date <- !is_sql_date && (likely_text_date_column(column_name, column_type, column_class) || date_rule$evidence_status=="reviewed_mapping")
    is_date_like <- (is_sql_date || is_text_date) && !is_sensitive
    is_numeric_like <- sql_type_is_numeric(column_type, column_class) && !is_sensitive && !is_date_like
    data.frame(
      table_name = table_name,
      column_name = column_name,
      column_type = column_type,
      column_class = column_class,
      profile_kind = if (is_sensitive) "sensitive" else if (is_date_like) "date" else if (is_numeric_like) "numeric" else "categorical",
      n_rows = row_count,
      n_available = NA_real_,
      pct_available = NA_real_,
      n_missing = NA_real_,
      pct_missing = NA_real_,
      n_distinct_capped = NA_real_,
      is_sensitive = is_sensitive,
      is_date_like = is_date_like,
      is_numeric_like = is_numeric_like,
      min = NA_real_,
      mean = NA_real_,
      median = NA_real_,
      p25 = NA_real_,
      p75 = NA_real_,
      max = NA_real_,
      min_date = NA_character_,
      max_date = NA_character_,
      sampling_method=NA_character_,sample_size=NA_real_,eligible_n=NA_real_,sampling_complete=NA,
      stringsAsFactors = FALSE
    )
  })
  bind_rows_base(rows)
}

dbi_skip_distinct_count <- function(column_type, column_class, row_count) {
  if (is.na(row_count)) return(FALSE)
  is_text <- sql_type_is_text(column_type, column_class)
  isTRUE(is_text) && suppressWarnings(as.numeric(row_count)) > atlas_max_text_distinct_rows()
}

sql_type_is_text <- function(column_type, column_class) {
  values <- tolower(c(column_type %||% "", column_class %||% ""))
  any(values %in% c("text", "varchar", "bpchar", "char", "character varying", "character"))
}

dbi_column_counts <- function(conn, table_ref, qcol, include_distinct = TRUE, in_snapshot=FALSE) {
  distinct_sql <- if (isTRUE(include_distinct)) {
    paste0("count(distinct ", qcol, ")")
  } else {
    "cast(null as double precision)"
  }
  sql <- paste0(
    "select ",
    "sum(case when ", qcol, " is null or btrim(", qcol, "::text) = '' then 1 else 0 end) as n_missing, ",
    distinct_sql, " as n_distinct ",
    "from ", table_ref
  )
  dbi_source_query(conn, sql, in_snapshot, data.frame(n_missing = NA_real_, n_distinct = NA_real_))
}

dbi_numeric_stats <- function(conn, table_ref, qcol, enabled = TRUE, in_snapshot=FALSE) {
  empty <- list(min = NA_real_, mean = NA_real_, median = NA_real_, p25 = NA_real_, p75 = NA_real_, max = NA_real_)
  if (!isTRUE(enabled)) return(empty)
  sql <- paste0(
    "select min(", qcol, "::double precision) as min, ",
    "avg(", qcol, "::double precision) as mean, ",
    "percentile_cont(0.5) within group (order by ", qcol, "::double precision) as median, ",
    "percentile_cont(0.25) within group (order by ", qcol, "::double precision) as p25, ",
    "percentile_cont(0.75) within group (order by ", qcol, "::double precision) as p75, ",
    "max(", qcol, "::double precision) as max ",
    "from ", table_ref, " where ", qcol, " is not null"
  )
  out <- dbi_source_query(conn,sql,in_snapshot,NULL)
  if (is.null(out) || !nrow(out)) return(empty)
  list(
    min = suppressWarnings(as.numeric(out$min[[1]])),
    mean = suppressWarnings(as.numeric(out$mean[[1]])),
    median = suppressWarnings(as.numeric(out$median[[1]])),
    p25 = suppressWarnings(as.numeric(out$p25[[1]])),
    p75 = suppressWarnings(as.numeric(out$p75[[1]])),
    max = suppressWarnings(as.numeric(out$max[[1]]))
  )
}

dbi_date_stats <- function(conn, table_ref, qcol, enabled = TRUE,column_type="date",column_class="date",in_snapshot=FALSE) {
  empty <- list(min_date = NA_character_, max_date = NA_character_)
  if (!isTRUE(enabled)) return(empty)
  date_value <- dbi_typed_date_expression(qcol,column_type,column_class)
  sql <- paste0(
    "select min(", date_value, ") as min_date, max(", date_value, ") as max_date ",
    "from ", table_ref, " where ", qcol, " is not null"
  )
  out <- dbi_source_query(conn,sql,in_snapshot,NULL)
  if (is.null(out) || !nrow(out)) return(empty)
  list(min_date = as.character(out$min_date[[1]] %||% NA_character_), max_date = as.character(out$max_date[[1]] %||% NA_character_))
}

sql_type_is_numeric <- function(column_type, column_class = "") {
  grepl("smallint|integer|bigint|decimal|numeric|real|double|float|int[248]|float[48]", paste(column_type, column_class), ignore.case = TRUE)
}

sql_type_is_date <- function(column_type, column_class = "") {
  grepl("date|timestamp|time without time zone|time with time zone", paste(column_type, column_class), ignore.case = TRUE)
}

dbi_typed_date_expression <- function(qcol,column_type="date",column_class="date") {
  if(grepl("timestamp with time zone|timestamptz",paste(column_type,column_class),ignore.case=TRUE))paste0("(",qcol," at time zone 'UTC')::date") else paste0(qcol,"::date")
}

dbi_columns_from_profiles <- function(column_profiles) {
  if (!nrow(column_profiles)) return(profile_columns(data.frame(), ""))
  data.frame(
    table_name = column_profiles$table_name,
    column_name = column_profiles$column_name,
    column_type = column_profiles$column_type,
    column_class = column_profiles$column_class,
    n_missing = column_profiles$n_missing,
    pct_missing = column_profiles$pct_missing,
    n_distinct_capped = column_profiles$n_distinct_capped,
    is_sensitive = column_profiles$is_sensitive,
    is_date_like = column_profiles$is_date_like,
    is_numeric_like = column_profiles$is_numeric_like,
    stringsAsFactors = FALSE
  )
}

dbi_schema_signature <- function(schema_info) {
  if (!nrow(schema_info)) return(NA_character_)
  paste(paste(schema_info$column_name, schema_info$data_type, schema_info$udt_name, sep = ":"), collapse = "|")
}

