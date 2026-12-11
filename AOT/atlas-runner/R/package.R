atlas_public_hash <- function(path) {
  # Test actual readability: Windows sandbox ACL probes can report denial while
  # the authorized file handle is readable. Public assets have a hard byte cap.
  size<-file.info(path)$size
  if(length(size)!=1L||is.na(size)||size>67108864)stop('Public hash input missing or oversized',call.=FALSE)
  digest::digest(readBin(path,'raw',n=size),algo='sha256',serialize=FALSE)
}

atlas_package_preflight <- function() {
  if(!requireNamespace('zip',quietly=TRUE))stop(structure(list(message='Portable ZIP dependency unavailable',call=NULL,code='missing_dependency',resource='zip'),class=c('atlas_publication_error','error','condition')))
  invisible(TRUE)
}

atlas_publication_outcomes <- function(summary) {
  outcomes<-list(collection='unknown',interpretation='unknown',website='complete')
  for(phase in c('collection','interpretation')){values<-lapply(Filter(function(row)identical(row$metric,paste0(phase,'_status')),summary),function(row)row$value);if(length(values)==1L&&values[[1]]%in%c('complete','partial','failed','not_started','running'))outcomes[[phase]]<-values[[1]]}
  outcomes
}

atlas_validate_public_site <- function(site) {
  manifest<-jsonlite::fromJSON(file.path(site,'public-manifest.json'),simplifyVector=FALSE)
  names<-vapply(manifest$files,function(x)x$path,character(1))
  if(anyDuplicated(names)||any(!grepl('^[A-Za-z0-9_./-]+$',names))||any(grepl('^/|(^|/)[.][.](/|$)',names))||'public-manifest.json'%in%names)stop('Unsafe public asset name',call.=FALSE)
  for(item in manifest$files){path<-atlas_confined_path(site,item$path);link<-Sys.readlink(path);if(!is.na(link)&&nzchar(link))stop('Unsafe public linked asset',call.=FALSE)
    if(!file.exists(path)||file.info(path)$size!=item$bytes||atlas_public_hash(path)!=item$sha256)stop('Public asset checksum mismatch; rebuild from retained outputs',call.=FALSE)}
  if(!setequal(list.files(site,recursive=TRUE),c(names,'public-manifest.json')))stop('Unexpected public assets; rebuild from retained outputs',call.=FALSE)
  manifest
}

atlas_package_site <- function(site,destination=paste0(site,'.zip')) {
  atlas_package_preflight();manifest<-atlas_validate_public_site(site)
  destination<-file.path(normalizePath(dirname(destination),winslash='/',mustWork=TRUE),basename(destination))
  link<-Sys.readlink(destination);if(!is.na(link)&&nzchar(link))stop('Unsafe ZIP destination',call.=FALSE)
  stage<-tempfile('.atlas-zip-',tmpdir=dirname(destination),fileext='.zip');backup<-paste0(destination,'-previous-',manifest$build_id)
  check<-tempfile('.atlas-zip-check-',tmpdir=dirname(destination));dir.create(check)
  on.exit({if(file.exists(stage))unlink(stage);if(dir.exists(check))unlink(check,recursive=TRUE)},add=TRUE)
  names<-c(vapply(manifest$files,function(x)x$path,character(1)),'public-manifest.json')
  zip::zipr(stage,files=names,root=site,include_directories=FALSE,mode='mirror')
  entries<-zip::zip_list(stage)$filename
  if(anyDuplicated(entries)||!setequal(entries,names))stop('ZIP allowlist mismatch',call.=FALSE)
  zip::unzip(stage,exdir=check)
  for(name in names)if(atlas_public_hash(file.path(check,name))!=atlas_public_hash(file.path(site,name)))stop('ZIP checksum mismatch',call.=FALSE)
  moved<-FALSE
  if(file.exists(destination)){if(!file.rename(destination,backup))stop('Cannot preserve previous ZIP',call.=FALSE);moved<-TRUE}
  if(!file.rename(stage,destination)){if(moved)file.rename(backup,destination);stop('ZIP publication failed; previous ZIP retained',call.=FALSE)}
  if(moved)unlink(backup)
  destination
}

atlas_public_csv <- function(path,columns,rows) {
  quote_cell<-function(value){if(is.null(value)||!length(value)||is.na(value))return('""');if(is.logical(value))return(if(value)'true' else 'false');if(is.numeric(value))return(atlas_bundle_json(value));paste0('"',gsub('"','""',value,fixed=TRUE),'"')}
  lines<-c(paste(vapply(columns,quote_cell,character(1)),collapse=','),vapply(rows,function(row)paste(vapply(columns,function(k)quote_cell(row[[k]]),character(1)),collapse=','),character(1)))
  con<-file(path,'wb');on.exit(close(con));writeBin(charToRaw(enc2utf8(paste0(paste(lines,collapse='\n'),'\n'))),con)
}

