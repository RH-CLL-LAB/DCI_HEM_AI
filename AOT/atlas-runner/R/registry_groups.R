registry_summary_recognise <- function(values,table_name,source_column,mappings) {
  out <- rep(NA_character_,length(values))
  exact <- Filter(function(m) identical(m$table_name,table_name)&&identical(m$source_column,source_column),mappings)
  for(m in exact) {
    matched <- !is.na(values)&(if(m$normalisation=='exact') values==m$raw_token else toupper(trimws(values,whitespace='[ ]'))==toupper(trimws(m$raw_token,whitespace='[ ]')))
    out[matched] <- m$canonical_token
  }
  out
}

registry_summary_completed_status <- function(parts) {
  required <- c('valid','missing','invalid','conflicting')
  if(!is.numeric(parts)||length(parts)!=4L||anyDuplicated(names(parts))||!setequal(names(parts),required)||anyNA(parts)||any(!is.finite(parts)|parts<0|parts!=floor(parts))) return(NA_character_)
  if(sum(parts)==0) return('empty_source')
  if(parts[['valid']]>0) return('usable_values')
  if(parts[['missing']]==sum(parts)) return('all_missing')
  if(parts[['invalid']]==sum(parts)) return('all_unrecognised')
  if(parts[['conflicting']]==sum(parts)) return('all_conflicting')
  'no_usable_values'
}

registry_read_person_key <- function(path, table_name) {
  unavailable <- list(key=NULL,reviewed=FALSE)
  if (!is.character(path) || length(path)!=1L || is.na(path) || !file.exists(path) ||
      dir.exists(path) || !is.character(table_name) || length(table_name)!=1L ||
      is.na(table_name) || !nzchar(table_name)) return(unavailable)
  mapping <- tryCatch(read.csv(path, colClasses="character", check.names=FALSE, stringsAsFactors=FALSE), error=function(e) NULL)
  if (is.null(mapping) || anyDuplicated(names(mapping)) ||
      !all(c("table_name", "person_key", "reviewed") %in% names(mapping))) return(unavailable)
  mapping <- mapping[!is.na(mapping$table_name) & mapping$table_name == table_name, , drop=FALSE]
  if (nrow(mapping) != 1 || is.na(mapping$reviewed[1]) || !tolower(mapping$reviewed[1]) %in% c('true','false') ||
      is.na(mapping$person_key[1]) || !nzchar(trimws(mapping$person_key[1]))) return(unavailable)
  list(key=mapping$person_key[1],reviewed=tolower(mapping$reviewed[1])=='true')
}

registry_summary_person_key <- function(table_name, column_names, project_root=NULL) {
  config <- registry_summary_person_key_config(table_name, project_root)
  if(!isTRUE(config$reviewed))return(list(status="needs_person_key",key=NULL))
  key <- config$key
  if (!key %in% column_names) return(list(status="missing_person_key", key=NULL))
  list(status="ok", key=key)
}

registry_summary_weighted_quantile <- function(values, counts, p) {
  ord <- order(values); values <- values[ord]; counts <- counts[ord]
  n <- sum(counts); position <- 1 + (n-1)*p
  lo <- floor(position); hi <- ceiling(position); cumulative <- cumsum(counts)
  low <- values[which(cumulative >= lo)[1]]; high <- values[which(cumulative >= hi)[1]]
  low + (high-low)*(position-lo)
}

registry_summary_input_text <- function(x) {
  # Base as.character(double) rounds before grouping; retain all representable digits.
  # integer64 must use its own character conversion rather than a lossy as.double.
  if (is.double(x) && !inherits(x,c("integer64","Date","POSIXt","difftime"))) {
    out <- sprintf("%.17g",x)
    out[is.na(x) & !is.nan(x)] <- NA_character_
    return(out)
  }
  as.character(x)
}

registry_summary_db_dialect <- function(conn) {
  cls <- class(conn)
  if (any(grepl("SQLite",cls,fixed=TRUE))) return("sqlite")
  if (any(grepl("PqConnection|PostgreSQLConnection",cls))) return("postgres")
  "unsupported"
}

atlas_snapshot_control <- function(connection,statement) {
  tryCatch(DBI::dbExecute(connection,statement),error=function(e) {
    stop(structure(list(message="Read-only snapshot could not be preserved",call=NULL),
                   class=c("atlas_snapshot_error","error","condition")))
  })
}

atlas_bounded_snapshot_query <- function(connection,sql,seconds=15) {
  if (!is.numeric(seconds) || length(seconds)!=1L || !is.finite(seconds) || seconds<0.001 || seconds>1200)
    return(list(status="resource_limit",groups=NULL))
  atlas_snapshot_control(connection,"SAVEPOINT atlas_bounded_probe")
  # Every probe is read-only. Rolling back on success also restores the
  # parent timeout and numeric settings without an extra session-wide SET.
  on.exit({
    atlas_snapshot_control(connection,"ROLLBACK TO SAVEPOINT atlas_bounded_probe")
    atlas_snapshot_control(connection,"RELEASE SAVEPOINT atlas_bounded_probe")
  },add=TRUE)
  tryCatch(registry_bounded_query(connection,sql,"postgres",seconds,local_settings=TRUE),
           error=function(e) list(status="query_failed",groups=NULL))
}

registry_bounded_query <- function(conn, sql, dialect, seconds=600, local_settings=FALSE) {
  if (!is.numeric(seconds) || length(seconds)!=1L || !is.finite(seconds) || seconds<0.001 || seconds>1200)
    return(list(status="resource_limit",groups=NULL))
  if (dialect == "postgres") {
    settings <- tryCatch(DBI::dbGetQuery(conn,"SELECT current_setting('statement_timeout') AS timeout, current_setting('extra_float_digits') AS precision"), error=function(e) NULL)
    if (is.null(settings) || nrow(settings) != 1 || !all(c("timeout","precision") %in% names(settings))) return(list(status="query_failed",groups=NULL))
    old <- settings$timeout[1]
    old_precision <- settings$precision[1]
    command <- if (local_settings) "SET LOCAL " else "SET "
    precision_set <- tryCatch({DBI::dbExecute(conn,paste0(command,"extra_float_digits TO 3")); TRUE},error=function(e) FALSE)
    if (!precision_set) return(list(status="query_failed",groups=NULL))
    if (!local_settings) on.exit(try(DBI::dbExecute(conn,paste0("SET extra_float_digits TO ",as.character(DBI::dbQuoteString(conn,old_precision)))),silent=TRUE),add=TRUE)
    if (is.na(old) || !grepl("^[0-9]+(ms|s|min|h|d)?$",old)) return(list(status="query_failed",groups=NULL))
    previous <- suppressWarnings(as.numeric(sub("[a-z]+$","",old)))
    scale <- if (grepl("ms$",old)) 1 else if (grepl("min$",old)) 60000 else if (grepl("h$",old)) 3600000 else if (grepl("s$",old)) 1000 else if (grepl("d$",old)) 86400000 else 1
    milliseconds <- floor(seconds*1000)
    if (is.finite(previous) && previous > 0) milliseconds <- min(milliseconds,previous*scale)
    setting <- tryCatch({DBI::dbExecute(conn,paste0(command,"statement_timeout TO ",as.character(DBI::dbQuoteString(conn,paste0(as.integer(milliseconds),"ms"))))); TRUE},error=function(e) FALSE)
    if (!setting) return(list(status="query_failed",groups=NULL))
    if (!local_settings) on.exit(try(DBI::dbExecute(conn,paste0("SET statement_timeout TO ",as.character(DBI::dbQuoteString(conn,old)))),silent=TRUE),add=TRUE)
  }
  setTimeLimit(elapsed=seconds,transient=TRUE)
  on.exit(setTimeLimit(cpu=Inf,elapsed=Inf,transient=FALSE),add=TRUE)
  tryCatch(list(status="ok",groups=DBI::dbGetQuery(conn,sql)),error=function(e) {
    timed_out <- grepl("time limit|statement timeout|canceling statement|interrupted",conditionMessage(e),ignore.case=TRUE)
    list(status=if(timed_out) "resource_limit" else "query_failed",groups=NULL)
  })
}

