`%||%` <- function(x, y) {
  if (is.null(x) || length(x) == 0 || all(is.na(x))) y else x
}

atlas_timestamp <- function() {
  format(Sys.time(), "%Y-%m-%dT%H:%M:%S%z")
}

dir_create <- function(path) {
  if (!dir.exists(path)) {
    dir.create(path, recursive = TRUE, showWarnings = FALSE)
  }
  invisible(path)
}

normalize_slashes <- function(path) {
  gsub("\\\\", "/", path)
}

relative_path <- function(path, root) {
  path <- normalize_slashes(normalizePath(path, winslash = "/", mustWork = FALSE))
  root <- normalize_slashes(normalizePath(root, winslash = "/", mustWork = FALSE))
  prefix <- paste0(sub("/$", "", root), "/")
  if (startsWith(path, prefix)) {
    return(substring(path, nchar(prefix) + 1L))
  }
  path
}

empty_df <- function(...) {
  out <- data.frame(..., stringsAsFactors = FALSE)
  out[0, , drop = FALSE]
}

bind_rows_base <- function(items) {
  items <- Filter(function(x) is.data.frame(x) && nrow(x) > 0, items)
  if (!length(items)) {
    return(data.frame(stringsAsFactors = FALSE))
  }
  names_all <- unique(unlist(lapply(items, names), use.names = FALSE))
  aligned <- lapply(items, function(x) {
    missing <- setdiff(names_all, names(x))
    for (nm in missing) x[[nm]] <- NA
    x[names_all]
  })
  do.call(rbind, aligned)
}

read_delimited_file <- function(path) {
  ext <- tolower(tools::file_ext(path))
  if (ext %in% c("tsv", "txt")) {
    utils::read.delim(path, stringsAsFactors = FALSE, check.names = FALSE, fileEncoding = "UTF-8-BOM")
  } else {
    utils::read.csv(path, stringsAsFactors = FALSE, check.names = FALSE, fileEncoding = "UTF-8-BOM")
  }
}

atlas_date_format_pattern <- function(format_rule = "iso") {
  switch(format_rule,
    iso = "^[0-9]{4}-[0-9]{2}-[0-9]{2}([T ][0-9]{2}:[0-9]{2}:[0-9]{2}([.][0-9]+)?(Z|[+-][0-9]{2}:[0-9]{2})?)?$",
    dmy_dash = "^[0-9]{2}-[0-9]{2}-[0-9]{4}$",
    dmy_slash = "^[0-9]{2}/[0-9]{2}/[0-9]{4}$",
    dmy_dot = "^[0-9]{2}[.][0-9]{2}[.][0-9]{4}$",
    ymd_compact = "^[0-9]{8}$", stop("Unsupported date format rule",call.=FALSE))
}

safe_as_date <- function(x, format_rule = "iso") {
  if (inherits(x, "Date")) return(x)
  if (inherits(x, "POSIXt")) return(as.Date(x, tz="UTC"))
  parsed <- rep(as.Date(NA), length(x))
  # Numeric values never get an epoch origin; only an explicit compact mapping
  # can match their string representation.
  x <- trimws(as.character(x))
  ok <- !is.na(x) & grepl(atlas_date_format_pattern(format_rule),x)
  value <- x
  if(format_rule %in% c("dmy_dash","dmy_slash","dmy_dot")) value <- paste0(substr(x,7,10),"-",substr(x,4,5),"-",substr(x,1,2))
  if(format_rule=="ymd_compact") value <- paste0(substr(x,1,4),"-",substr(x,5,6),"-",substr(x,7,8))
  year <- suppressWarnings(as.integer(substr(value,1,4)))
  month <- suppressWarnings(as.integer(substr(value,6,7)))
  day <- suppressWarnings(as.integer(substr(value,9,10)))
  leap <- year %% 4 == 0 & (year %% 100 != 0 | year %% 400 == 0)
  days <- c(31L,28L,31L,30L,31L,30L,31L,31L,30L,31L,30L,31L)[pmax(1L,pmin(12L,month))]
  days[!is.na(month) & month==2L & !is.na(leap) & leap] <- 29L
  ok <- ok & !is.na(year) & year>=1L & month>=1L & month<=12L & day>=1L & day<=days
  if(format_rule=="iso") {
    timed <- nchar(x)>10L & !is.na(x)
    clock_ok <- suppressWarnings(as.integer(substr(x,12,13)))<=23L & suppressWarnings(as.integer(substr(x,15,16)))<=59L & suppressWarnings(as.integer(substr(x,18,19)))<=59L
    offset <- grepl("[+-][0-9]{2}:[0-9]{2}$",x)
    tail <- substring(x,pmax(1,nchar(x)-5))
    offset_ok <- suppressWarnings(as.integer(substr(tail,2,3)))<=23L & suppressWarnings(as.integer(substr(tail,5,6)))<=59L
    ok[timed] <- ok[timed] & clock_ok[timed]
    ok[offset] <- ok[offset] & offset_ok[offset]
  }
  ok[is.na(ok)] <- FALSE
  parsed[ok] <- as.Date(substr(value[ok],1,10),format="%Y-%m-%d")
  parsed
}

safe_pct <- function(n, denom) {
  if (is.na(denom) || denom <= 0) return(NA_real_)
  pmin(100, pmax(0, 100 * n / denom))
}

column_missingness <- function(x) {
  if (!length(x)) return(NA_real_)
  mean(is.na(x) | trimws(as.character(x)) == "")
}

count_distinct_capped <- function(x, cap = 100000L) {
  x <- x[!(is.na(x) | trimws(as.character(x)) == "")]
  if (!length(x)) return(0L)
  sample_x <- head(x, cap)
  length(unique(sample_x))
}

class_scalar <- function(x) {
  paste(class(x), collapse = "/")
}

