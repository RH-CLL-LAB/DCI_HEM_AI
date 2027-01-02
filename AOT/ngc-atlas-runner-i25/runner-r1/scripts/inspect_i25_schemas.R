# Inspect only names, types and protection flags from a verified fictional
# catalogue. Neither pass receives observations, callbacks or database handles.
source("R/i25_terminology.R")
source("R/i25_curation.R")
source("scripts/verify_metadata.R")
i25_schema_scan <- function(sources,fields) {
  names_in <- vapply(sources,function(s)s[["table_name"]],character(1))
  vars <- vapply(fields,function(f)f[["column_name"]],character(1))
  tables <- vapply(fields,function(f)f[["table_name"]],character(1))
  i25_require(all(tables %in% names_in),"Field outside the selected source list")
  schema <- split(vars,tables)
  scan <- i25_discover_fields(schema,names_in)
  ids <- i25_key(tables,vars)
  i25_require(!anyDuplicated(ids),"Duplicate catalogue identity")
  pos <- match(i25_key(scan$source,scan$field),ids)
  eligible <- vapply(fields,function(f)isTRUE(f[["source_listed"]]) &&
                       identical(f[["protection"]],"schema_only"),logical(1))
  limited <- !is.na(pos) & !eligible[pos]
  scan$status[limited] <- "identity_only"
  scan$role[limited] <- ""
  i25_require(setequal(scan$source,names_in),"Source lost during structural discovery")
  scan
}
i25_field_screen <- function(sources,fields) {
  # Enumerate even non-matching fields. Numeric storage cannot establish a
  # reviewed measurement, and text can contain signed or censored readings.
  scan <- i25_schema_scan(sources,fields)
  source <- vapply(fields,function(f)f[["table_name"]],character(1))
  field <- vapply(fields,function(f)f[["column_name"]],character(1))
  types <- vapply(fields,function(f)f[["column_type"]],character(1))
  ok <- vapply(fields,function(f)isTRUE(f[["source_listed"]]) &&
                 identical(f[["protection"]],"schema_only"),logical(1))
  key <- i25_key(source,field)
  j <- match(key,i25_key(scan$source,scan$field))
  kind <- rep("unclassified",length(field))
  numeric <- tolower(types) %in% c("integer","integer64","double","numeric","decimal","real","float","bigint")
  kind[numeric] <- "numeric_storage_only"
  tokens <- tolower(gsub("([a-z0-9])([A-Z])","\\1_\\2",field,perl=TRUE))
  possible <- grepl("(^|_)(result|resultat|value|numericvalue|vaerdi|reading|measurement)(_|$)",tokens)
  kind[possible] <- "possible_measurement"
  kind[!is.na(j)] <- "possible_code"
  # In particular, do not nominate identifiers, timestamps or flags as measurements.
  omit <- grepl("(^|_)(id|key|subject|patient|person|cpr|record|sequence|flag|date|dato|year|time|timestamp|dob)(_|$)|^(person|patient|record|event|subject)id$",tokens)
  kind[omit] <- "requires_role_review"
  kind[!ok] <- "identity_only"
  role <- rep("",length(field))
  match_code <- which(kind=="possible_code")
  role[match_code] <- scan$role[j[match_code]]
  type_hint <- ifelse(ok,types,"")
  x <- data.frame(source,field,type_hint,kind,role,collection_authorised=rep(FALSE,length(field)),
                  observation=rep("not_collected",length(field)),stringsAsFactors=FALSE)
  x <- x[order(key,method="radix"),,drop=FALSE]
  rownames(x) <- NULL
  x
}
i25_inspect_synthetic <- function(site,destination) {
  i25_require(!file.exists(destination) && dir.exists(dirname(destination)),
              "Use a new private review directory")
  root <- normalizePath(site,winslash="/",mustWork=TRUE)
  parent <- normalizePath(dirname(destination),winslash="/",mustWork=TRUE)
  i25_require(!startsWith(paste0(tolower(parent),"/"),paste0(tolower(root),"/")),
    "Review files cannot enter a screened site")
  x <- verify_atlas_metadata(root)
  i25_require(isTRUE(x$synthetic_validation) && identical(x$runner_release,"I25"),
              "Fictional I25 inputs only")
  projected <- lapply(x$dictionary$fields,function(f)
    f[c("table_name","column_name","column_type","source_listed","protection")])
  result <- i25_schema_scan(x$dictionary$sources,projected)
  again <- i25_schema_scan(rev(x$dictionary$sources),rev(projected))
  i25_require(identical(result,again),"Discovery changed with column order")
  screen <- i25_field_screen(x$dictionary$sources,projected)
  i25_require(identical(screen,i25_field_screen(rev(x$dictionary$sources),rev(projected))) &&
    nrow(screen)==length(projected) && !any(screen$collection_authorised),"Incomplete field screen")
  i25_require(dir.create(destination),"Review destination unavailable")
  path <- file.path(destination,"field-inventory.csv")
  i25_sheet(result,path)
  all_fields <- file.path(destination,"field-screen.csv")
  i25_sheet(screen,all_fields)
  jsonlite::write_json(list(synthetic_only=TRUE,run_id=x$run_id,build_id=x$build_id,
    catalog_sha256=i25_sha(file.path(root,"metadata","catalog.json")),inventory_sha256=i25_sha(path),
    sources=length(unique(result$source)),candidates=sum(result$status=="unassessed"),
    fields=nrow(screen),field_screen_sha256=i25_sha(all_fields),
    screening=as.list(table(screen$kind)),
    field_bindings_granted=0L,collection_authorized=FALSE),file.path(destination,"scope.json"),
    pretty=TRUE,auto_unbox=TRUE)
  invisible(result)
}
if(sys.nframe()==0L) {
  args <- commandArgs(trailingOnly=TRUE)
  i25_require(length(args)==2L,"Supply a synthetic site and new private review directory")
  result <- i25_inspect_synthetic(args[1],args[2])
  cat("Verified schema-only selection covering",length(unique(result$source)),"fictional sources.\n")
}
