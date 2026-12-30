atlas_confined_path <- function(root, relative) {
  relative <- gsub('\\\\','/',relative)
  if (length(relative)!=1L || is.na(relative) || grepl('^/|:|(^|/)\\.\\.(/|$)',relative)) stop('Output path escapes selected run',call.=FALSE)
  root <- normalizePath(root,winslash='/',mustWork=TRUE)
  path <- normalizePath(file.path(root,relative),winslash='/',mustWork=FALSE)
  # Resolve existing ancestors as well, so links cannot escape through missing leaves.
  parent <- dirname(path)
  if (dir.exists(parent)) path <- file.path(normalizePath(parent,winslash='/',mustWork=TRUE),basename(path))
  if (!startsWith(tolower(path),paste0(tolower(root),'/'))) stop('Output path escapes selected run',call.=FALSE)
  path
}

atlas_read_registered_csv <- function(path, spec, max_bytes=67108864) {
  if (!file.exists(path) || is.na(file.info(path)$size) || file.info(path)$size > max_bytes) stop('Required input missing or exceeds pre-read limit',call.=FALSE)
  sep <- if (grepl('\\.tsv$',path)) '\t' else ','
  fail <- function(...) stop('Malformed or schema-incompatible registered input: ',basename(path),call.=FALSE)
  withCallingHandlers({
    widths <- count.fields(path,sep=sep,quote='"',comment.char='',blank.lines.skip=FALSE)
    if (!length(widths)) fail()
    # count.fields reports NA for physical continuation lines inside quoted fields.
    widths <- widths[!is.na(widths)]
    if (length(widths) && any(widths != widths[1])) fail()
    x <- utils::read.table(path,header=TRUE,sep=sep,quote='"',comment.char='',fill=FALSE,
                           colClasses='character',check.names=FALSE,stringsAsFactors=FALSE,
                           na.strings='',fileEncoding='UTF-8',blank.lines.skip=FALSE)
    if (identical(names(x),'')) x <- data.frame()
    schemas <- Filter(function(s) length(s)==ncol(x) && setequal(names(s),names(x)),spec$schemas)
    if (!length(schemas) || anyDuplicated(names(x))) fail()
    schema <- schemas[[1]]
    for (key in names(schema)) {
      value <- x[[key]]
      if (schema[[key]] == 'number') {
        numeric <- suppressWarnings(as.numeric(value))
        if (any(!is.na(value) & (is.na(numeric) | !is.finite(numeric)))) fail()
        x[[key]] <- numeric
      } else if (schema[[key]] == 'boolean') {
        if (any(!is.na(value) & !toupper(value) %in% c('TRUE','FALSE'))) fail()
        x[[key]] <- as.logical(toupper(value))
      }
    }
    if(identical(spec$id,'registry_field_summaries')&&length(spec$schemas)>2&&setequal(names(x),names(spec$schemas[[3]]))) {
      records<-lapply(seq_len(nrow(x)),function(i) {
        row<-lapply(as.list(x[i,,drop=FALSE]),function(v)if(is.na(v))NULL else v)
        selected<-if(identical(row$contract_version,'registry-summary-v2'))spec$schemas[[1]] else if(identical(row$contract_version,'registry-summary-v1'))spec$schemas[[2]] else fail()
        if(any(vapply(setdiff(names(row),names(selected)),function(k)!is.null(row[[k]]),logical(1))))fail()
        row[names(selected)]
      })
      x<-registry_contract_frame(records)
    }
    x
  },warning=function(w) fail())
}

