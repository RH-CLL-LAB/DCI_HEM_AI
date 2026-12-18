normalize_profile_mode <- function(profile_mode) {
  profile_mode <- tolower(trimws(as.character(profile_mode %||% "full")))
  profile_mode[profile_mode == ""] <- "full"
  if (!profile_mode[[1]] %in% valid_profile_modes()) return("full")
  profile_mode[[1]]
}

normalize_min_cell_count <- function(x) {
  out <- suppressWarnings(as.integer(x[[1]] %||% 5L))
  if (is.na(out) || out < 1L) return(5L)
  max(5L, out)
}

profile_columns <- function(data, table_name) {
  if (!ncol(data)) {
    return(empty_df(
      table_name = character(), column_name = character(), column_type = character(),
      column_class = character(), n_missing = integer(), pct_missing = numeric(),
      n_distinct_capped = integer(), is_sensitive = logical(), is_date_like = logical(),
      is_numeric_like = logical()
    ))
  }
  rows <- lapply(names(data), function(nm) {
    x <- data[[nm]]
    missing <- is.na(x) | trimws(as.character(x)) == ""
    is_sensitive <- safe_sensitive_column(nm, x)
    is_numeric_like <- is_numeric_like_vector(x)
    data.frame(
      table_name = table_name,
      column_name = nm,
      column_type = typeof(x),
      column_class = class_scalar(x),
      n_missing = sum(missing),
      pct_missing = safe_pct(sum(missing), length(x)),
      n_distinct_capped = count_distinct_capped(x),
      is_sensitive = is_sensitive,
      is_date_like = is_date_like_column(nm, x),
      is_numeric_like = is_numeric_like,
      stringsAsFactors = FALSE
    )
  })
  bind_rows_base(rows)
}

empty_column_profiles <- function() {
  empty_df(
    table_name = character(), column_name = character(), column_type = character(),
    column_class = character(), profile_kind = character(), n_rows = integer(),
    n_available = integer(), pct_available = numeric(), n_missing = integer(),
    pct_missing = numeric(), n_distinct_capped = integer(), is_sensitive = logical(),
    is_date_like = logical(), is_numeric_like = logical(), min = numeric(),
    mean = numeric(), median = numeric(), p25 = numeric(), p75 = numeric(),
    max = numeric(), min_date = character(), max_date = character(),
    sampling_method=character(),sample_size=numeric(),eligible_n=numeric(),sampling_complete=logical()
  )
}

profile_column_profiles <- function(data, table_name, profile_mode = "full") {
  if (!ncol(data)) return(empty_column_profiles())
  profile_mode <- normalize_profile_mode(profile_mode)
  rows <- lapply(names(data), function(nm) {
    x <- data[[nm]]
    missing <- is.na(x) | trimws(as.character(x)) == ""
    n_available <- sum(!missing)
    is_sensitive <- safe_sensitive_column(nm, x)
    is_date_like <- is_date_like_column(nm, x) || identical(atlas_date_rule(table_name,nm)$evidence_status,"reviewed_mapping")
    is_numeric_like <- is_numeric_like_vector(x)
    profile_kind <- if (is_sensitive) {
      "sensitive"
    } else if (is_date_like) {
      "date"
    } else if (is_numeric_like) {
      "numeric"
    } else {
      "categorical"
    }
    numeric_stats <- column_numeric_stats(x, enabled = !is_sensitive && is_numeric_like && !identical(profile_mode, "schema"))
    date_stats <- column_date_stats(x, enabled = !is_sensitive && is_date_like && !identical(profile_mode, "schema"), format_rule=atlas_date_rule(table_name,nm)$format_rule)
    data.frame(
      table_name = table_name,
      column_name = nm,
      column_type = typeof(x),
      column_class = class_scalar(x),
      profile_kind = profile_kind,
      n_rows = length(x),
      n_available = n_available,
      pct_available = safe_pct(n_available, length(x)),
      n_missing = sum(missing),
      pct_missing = safe_pct(sum(missing), length(x)),
      n_distinct_capped = count_distinct_capped(x),
      is_sensitive = is_sensitive,
      is_date_like = is_date_like,
      is_numeric_like = is_numeric_like,
      min = numeric_stats$min,
      mean = numeric_stats$mean,
      median = numeric_stats$median,
      p25 = numeric_stats$p25,
      p75 = numeric_stats$p75,
      max = numeric_stats$max,
      min_date = as.character(date_stats$min_date),
      max_date = as.character(date_stats$max_date),
      sampling_method=if(is_numeric_like && !is_sensitive && profile_mode!="schema") "exact_in_memory" else NA_character_,
      sample_size=NA_real_,eligible_n=NA_real_,sampling_complete=NA,
      stringsAsFactors = FALSE
    )
  })
  out <- bind_rows_base(rows)
  if (!nrow(out)) return(empty_column_profiles())
  out
}

column_numeric_stats <- function(x, enabled = TRUE) {
  empty <- list(min = NA_real_, mean = NA_real_, median = NA_real_, p25 = NA_real_, p75 = NA_real_, max = NA_real_)
  if (!isTRUE(enabled)) return(empty)
  values <- suppressWarnings(as.numeric(as.character(x)))
  values <- values[!is.na(values)]
  if (!length(values)) return(empty)
  list(
    min = min(values),
    mean = mean(values),
    median = stats::median(values),
    p25 = as.numeric(stats::quantile(values, 0.25, na.rm = TRUE, names = FALSE)),
    p75 = as.numeric(stats::quantile(values, 0.75, na.rm = TRUE, names = FALSE)),
    max = max(values)
  )
}

column_date_stats <- function(x, enabled = TRUE, format_rule="iso") {
  empty <- list(min_date = NA_character_, max_date = NA_character_)
  if (!isTRUE(enabled)) return(empty)
  values <- safe_as_date(x,format_rule)
  values <- values[!is.na(values)]
  if (!length(values)) return(empty)
  list(min_date = as.character(min(values)), max_date = as.character(max(values)))
}

empty_column_top_values <- function() {
  empty_df(table_name = character(), column_name = character(), value = character(), n = integer(), pct_rows = numeric())
}

is_numeric_like_vector <- function(x) {
  if (is.numeric(x)) return(TRUE)
  nonmissing <- !(is.na(x) | trimws(as.character(x)) == "")
  if (!any(nonmissing)) return(FALSE)
  mean(!is.na(suppressWarnings(as.numeric(as.character(x[nonmissing]))))) >= 0.8
}

