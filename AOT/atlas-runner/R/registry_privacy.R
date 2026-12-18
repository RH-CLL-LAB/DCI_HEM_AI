atlas_registry_privacy_metadata <- c('table_name','source_column','kind','topic','phase','label')

atlas_registry_privacy_number <- function(x) {
  if(is.null(x)||length(x)!=1L||is.logical(x)||!is.atomic(x)) return(NA_real_)
  value <- suppressWarnings(as.numeric(x))
  if(is.na(value)||!is.finite(value)||value<0) NA_real_ else value
}

atlas_registry_privacy_integer <- function(x) {
  value <- atlas_registry_privacy_number(x)
  if(is.na(value)||value!=floor(value)||value>9007199254740991) NA_real_ else value
}

atlas_registry_privacy_floor <- function(x) {
  value <- atlas_registry_privacy_integer(x); if(is.na(value)) 5 else max(5,value)
}

atlas_registry_privacy_requested_threshold <- function(x) {
  value <- atlas_registry_privacy_number(x)
  if(is.na(value)||value<1||value>9007199254740991) stop('Invalid explicit privacy threshold',call.=FALSE)
  max(5,ceiling(value))
}

atlas_registry_privacy_identity <- function(row) {
  if(!is.list(row)||is.null(names(row))) return('')
  a <- row$table_name; b <- row$source_column
  if(!is.character(a)||length(a)!=1L||is.na(a)||!is.character(b)||length(b)!=1L||is.na(b)) return('')
  # JSON preserves exact identity even if a supplied identifier contains a separator.
  as.character(jsonlite::toJSON(list(a,b),auto_unbox=TRUE))
}

atlas_registry_read_fields <- function(path, scope) {
  if(is.null(scope)) return(list())
  policy <- registry_v2_read(path)
  if(!is.list(policy)||!setequal(names(policy),c('version','fields'))||!identical(policy$version,'registry-summary-v1')||!is.list(policy$fields)) return(list())
  out <- list()
  for(field in policy$fields) {
    if(!is.list(field)||!setequal(names(field),c(atlas_registry_privacy_metadata,'categories'))||length(names(field))!=7L) return(list())
    if(!all(vapply(atlas_registry_privacy_metadata,function(key) is.character(field[[key]])&&length(field[[key]])==1L&&!is.na(field[[key]]),logical(1)))) return(list())
    if(!field$table_name %in% scope$sources||!field$kind %in% c('numeric','categorical')||!field$topic %in% scope$topics) return(list())
    categories <- field$categories
    if(!is.list(categories)||length(categories)>1000L||!all(vapply(categories,function(x) is.character(x)&&length(x)==1L&&!is.na(x)&&nzchar(x)&&nchar(x)<=128L,logical(1)))) return(list())
    codes <- unlist(categories,use.names=FALSE)
    if(anyDuplicated(codes)||(field$kind=='numeric'&&length(codes))) return(list())
    id <- atlas_registry_privacy_identity(field)
    if(!nzchar(id)||!is.null(out[[id]])) return(list())
    out[[id]] <- field
  }
  out
}

