# Dataset callers hold the same read-only snapshot as the rest of the build.
atlas_registry_query_groups <- function(connection, reference, key, spec, tokens=character(), seconds=15) {
  sql <- registry_summary_sql(connection,reference,key,spec,"postgres",5000L,tokens)
  atlas_bounded_snapshot_query(connection,sql,seconds)
}

atlas_collect_configured_registry <- function(config_directory,registry,map,connection,k,approved_fields,review=NULL) {
  if (is.null(registry)) return(NULL)
  required <- c("scope","reference","policy","mappings","person_keys")
  allowed <- c(required,"numeric_policy","units")
  if (!is.list(registry) || anyDuplicated(names(registry)) || !all(required %in% names(registry)) ||
      !all(names(registry) %in% allowed)) stop("Invalid registry configuration paths",call.=FALSE)
  paths <- lapply(registry,function(path) {
    if (!is.character(path) || length(path)!=1L || is.na(path) || !nzchar(path))
      stop("Registry configuration needs a local file",call.=FALSE)
    target <- atlas_confined_path(config_directory,path)
    if (!file.exists(target) || dir.exists(target)) stop("Missing registry configuration file",call.=FALSE)
    target
  })
  optional <- function(path) if(is.null(path)) "" else path
  specs <- registry_configured_fields(paths$scope,paths$reference,paths$policy,paths$mappings,
                                      optional(paths$numeric_policy),optional(paths$units))
  if (!length(specs)) stop("Registry field definitions disagree with the configured scope",call.=FALSE)
  if (!is.numeric(k)||length(k)!=1L||!is.finite(k)||k<5||k!=floor(k)||k>9007199254740991)
    stop("Invalid registry disclosure threshold",call.=FALSE)
  authorized <- function(s) s$table_name %in% map$table_name &&
    s$source_column %in% unlist(approved_fields[[s$table_name]],use.names=FALSE)
  if (anyDuplicated(map$table_name)||!all(vapply(specs,authorized,logical(1))))
    stop("Registry references a field outside the approved directory",call.=FALSE)
  specs <- registry_bind_reviews(specs,review)
  diagnostics <- list()
  rows <- list()
  for (table_name in unique(vapply(specs,`[[`,character(1),"table_name"))) {
    row <- map[map$table_name==table_name,,drop=FALSE]
    key <- registry_read_person_key(paths$person_keys,table_name)
    is_file <- identical(row$source_type[[1]],"file")
    if (is_file) {
      input <- atlas_confined_path(config_directory,row$source[[1]])
      size <- file.info(input)$size
      if (is.na(size)||size>67108864) stop("Missing or oversized local registry source",call.=FALSE)
      delim <- if (tolower(tools::file_ext(input)) %in% c("tsv","txt")) "\t" else ","
      values <- utils::read.table(input,header=TRUE,sep=delim,quote='"',comment.char="",
        colClasses="character",na.strings=character(),check.names=FALSE,fileEncoding="UTF-8-BOM")
      columns <- names(values)
    } else {
      if (!identical(row$source_type[[1]],"dataset")||is.null(connection)||
          registry_summary_db_dialect(connection)!="postgres"||!all(c("schema","table") %in% names(row)))
        stop("Registry dataset needs an exact PostgreSQL table",call.=FALSE)
      if ("db_name" %in% names(row) && !is.na(row$db_name) && nzchar(row$db_name)) {
        database <- DBI::dbGetQuery(connection,"SELECT current_database() AS database_name")$database_name
        if (!identical(as.character(database),as.character(row$db_name)))
          stop("Registry source belongs to a different database",call.=FALSE)
      }
      schema <- dbi_table_schema(list(default=connection),"default",row$schema,row$table)
      columns <- schema$column_name
      reference <- dbi_table_ref(connection,row$schema,row$table)
    }
    if (anyDuplicated(columns)) stop("Ambiguous registry source schema",call.=FALSE)
    for (spec in Filter(function(s) identical(s$table_name,table_name),specs)) {
      groups <- NULL
      probe <- function(tokens=character(),seconds=15) {
        if (is_file) return(list(status="ok",groups=registry_v2_group_data(values,key$key,spec,tokens)))
        atlas_registry_query_groups(connection,reference,key$key,spec,tokens,seconds)
      }
      result <- if (!spec$source_column %in% columns) registry_v2_row(spec,"field_absent",k)
        else if (!isTRUE(key$reviewed)) registry_v2_row(spec,"needs_person_key",k)
        else if (!key$key %in% columns) registry_v2_row(spec,"missing_person_key",k)
        else {
          query <- probe()
          if (!identical(query$status,"ok")) registry_v2_row(spec,query$status,k)
          else if (nrow(query$groups)>5000L) registry_v2_row(spec,"resource_limit",k)
          else {
            groups <- query$groups
            registry_v2_from_groups(spec,groups,k)
          }
        }
      checked <- registry_v2_validate(result,spec,k)
      if (is.null(checked)) stop("Registry release did not pass validation",call.=FALSE)
      rows[[length(rows)+1L]] <- checked
      if (!is.null(spec$missing_review)) {
        d <- registry_v2_diagnostic(spec,checked,groups)
        diagnostics[[length(diagnostics)+1L]] <- registry_sentinel_diagnostic(d,spec,checked,function() {
          probe(spec$missing_review$tokens,spec$missing_review$query_limit)
        })
      }
    }
  }
  published <- registry_v2_frame(rows)
  if (!is.null(review)) review$receive(do.call(rbind,diagnostics))
  withheld <- published$publication_status!="published"
  published[withheld,c("category_counts_json","numeric_groups_json")] <- NA_character_
  published[c("table_name","source_column","kind","collection_status","data_status","publication_status",
    "summary_status","unit_status","unit_code","minimum_cell_count",registry_v2_counts,
    "category_counts_json","numeric_groups_json")]
}
