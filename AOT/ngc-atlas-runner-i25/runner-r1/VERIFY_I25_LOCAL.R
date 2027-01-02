# Revision 1 read-only consistency check. Source from runner-r1 in a fresh session.
# No source adapter, credential lookup, browser, model or external connection.
if(exists("i25_verified_local",inherits=FALSE))rm(i25_verified_local)
i25_verified_local <- local({
  require_ok <- function(ok) if(!isTRUE(ok))
    stop("R1 evidence is incomplete or changed. Keep I25 on hold.",call.=FALSE)
  hash <- function(path) digest::digest(file=path,algo="sha256")
  path <- file.path("..","local-validation-r1","r1-receipt.json")
  pin <- "1588d76eecf11dab02bb4f67c25f3623e61622f1b03a310af3277f966dbd892f"
  require_ok(identical(hash(path),pin))
  record <- jsonlite::read_json(path)
  require_ok(identical(hash(path),pin) && identical(record$version,"i25.local.r1") &&
    identical(record$status,"HOLD") && identical(record$synthetic_only,TRUE) &&
    setequal(names(record$permissions),c("collection","live","release","transfer","deployment")) &&
    all(vapply(record$permissions,identical,logical(1),FALSE)) &&
    identical(unlist(record$decisions,use.names=FALSE),c("D2","D7","D8","D10")))
  check_inventory <- function(files) {
    require_ok(length(files)>0L && !anyDuplicated(names(files)))
    for(k in names(files)) require_ok(identical(hash(file.path("..",k)),files[[k]]))
  }
  check_inventory(record$source)
  check_inventory(record$evidence)
  require_ok(identical(hash(file.path("..","local-validation","rehearsal-core.json")),record$prior))
  # Unrecognised modules must not enter a signed directory through enumeration.
  for(folder in c("R","inst","config","scripts")) {
    actual <- list.files(folder,recursive=TRUE,full.names=TRUE,all.files=TRUE,no..=TRUE)
    actual <- gsub("\\\\","/",actual)
    actual <- actual[!grepl("(^|/)__pycache__/.*[.]pyc$",actual)]
    prefix <- paste0("runner-r1/",folder,"/")
    require_ok(setequal(paste0("runner-r1/",actual),
      names(record$source)[startsWith(names(record$source),prefix)]))
  }
  source("RUN_I25_READINESS.R",encoding="UTF-8",local=TRUE)
  require_ok(identical(i25_local_readiness$ngc_status,"HOLD") &&
     identical(i25_local_readiness$collection_authorised,FALSE) &&
     identical(i25_local_readiness$live_access,FALSE) &&
     identical(i25_local_readiness$transfer_authorised,FALSE) &&
     identical(i25_local_readiness$release_authorised,FALSE))
  for(m in c("i25_terminology","i25_review_fixture","i25_curation","i25_pilot"))
    source(paste0("R/",m,".R"),local=TRUE,encoding="UTF-8")
  pilot <- file.path("..","local-validation-r1","fictional-pilot")
  receipt <- jsonlite::read_json(file.path(pilot,"receipt.json"))
  catalog <- i25_pilot_verify(file.path(pilot,"site"),receipt$manifest_sha256,receipt$run_id,receipt$build_id)
  batch <- i25_pilot_batch()
  require_ok(identical(batch$batch_id,receipt$batch_id) &&
    nrow(batch$sheet)<=10L && sum(batch$sheet$check=="quality sample")<=5L &&
    nrow(i25_display_revision(batch)$labels)==0L && catalog$tables[[1L]]$rows==0L)
  require_ok(identical(hash(path),pin))
  message("R1 verified. ",length(record$source)," source files, ",length(record$evidence),
    " evidence files and one fictional reader. No live authority.")
  list(version=record$version,ngc_status=record$status,permissions=record$permissions,
       recorded_tests=record$checks,receipt_sha256=pin)
})
