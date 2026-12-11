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

