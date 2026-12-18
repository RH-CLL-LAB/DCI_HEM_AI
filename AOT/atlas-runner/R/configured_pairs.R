# Collect only named, reviewed pairs on this connection. The caller supplies
# a private run directory for the bounded receipt consumed by the site writer.
atlas_collect_configured_pairs <- function(runtime, config_directory, run_dir, run_id, map, connection, k,
                                           in_snapshot=FALSE) {
  if (is.null(connection) || registry_summary_db_dialect(connection)!="postgres") return(invisible(NULL))
  sources <- map[map$source_type=="dataset", , drop=FALSE]
  if (!nrow(sources) || !file.exists(file.path(config_directory,"resource-relationships.json"))) return(invisible(NULL))
  if (!all(c("table_name","schema","table") %in% names(sources))) stop("Incomplete database source bindings",call.=FALSE)
  keys <- atlas_confined_path(config_directory,"registry-person-keys.csv")
  lookup <- function(source) registry_read_person_key(keys,source)
  probe <- function(conn,sql,remaining) atlas_bounded_snapshot_query(conn,sql,min(remaining,15))
  dir.create(file.path(run_dir,"logs"),showWarnings=FALSE)
  measure <- function() {
    database <- DBI::dbGetQuery(connection,"SELECT current_database() AS database_name")$database_name
    if (length(database)!=1L || is.na(database) || !nzchar(database)) stop("Unable to resolve database",call.=FALSE)
    if ("db_name" %in% names(sources)) {
      declared <- sources$db_name
      sources <- sources[is.na(declared) | declared=="" | declared==database, , drop=FALSE]
    }
    resolution <- sources[c("table_name","schema","table")]
    resolution$db_name <- rep(database,nrow(sources))
    resolution$resolution_status <- rep("resolved",nrow(sources))
    adapter <- list(connections=setNames(list(connection),database))
    atlas_collect_relationships(runtime,run_dir,run_id,resolution,adapter,k,config_directory,lookup,probe)
  }
  if (isTRUE(in_snapshot)) {
    settings <- DBI::dbGetQuery(connection,paste(
      "SELECT current_setting('transaction_isolation') AS isolation,",
      "current_setting('transaction_read_only') AS read_only"))
    if (!identical(settings$isolation,"repeatable read") || !identical(settings$read_only,"on"))
      stop("Pair collection requires a read-only repeatable-read snapshot",call.=FALSE)
    return(measure())
  }
  DBI::dbWithTransaction(connection, {
    DBI::dbExecute(connection,"SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
    measure()
  })
}
