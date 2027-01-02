# From runner/ with Rscript --vanilla, using only the bundled fictional cases.
for(m in c("npu_dictionary","i25_terminology","i25_curation","i25_review_fixture",
           "i25_codes","i25_measurements","i25_pilot")) source(paste0("R/",m,".R"),encoding="UTF-8")
i25_pilot_rebuild <- function(parent,destination,receipt_sha256) {
  base <- normalizePath(parent,winslash="/",mustWork=TRUE)
  target <- normalizePath(dirname(destination),winslash="/",mustWork=TRUE)
  i25_require(!startsWith(paste0(tolower(target),"/"),paste0(tolower(base),"/")),
    "Keep the new build outside its parent")
  path <- file.path(parent,"receipt.json")
  i25_require(identical(i25_sha(path),receipt_sha256),"Untrusted parent receipt")
  x <- jsonlite::read_json(path)
  i25_pilot_verify(file.path(parent,"site"),x$manifest_sha256,x$run_id,x$build_id)
  p <- function(k) file.path(parent,"review",k)
  i25_require(identical(i25_sha(p("review-history.rds")),x$history_sha256) &&
    identical(i25_sha(p("build-history.csv")),x$usage_sha256),"Unverified history")
  history <- readRDS(p("review-history.rds"))
  previous <- unlist(lapply(history,function(h)h$covered),use.names=FALSE)
  suspended <- unlist(lapply(history,function(h)h$suspended),use.names=FALSE)
  current <- i25_pilot_batch(previous=previous,suspended=suspended)
  i25_require(identical(current$batch_id,x$batch_id),"Review requires fresh evidence")
  if(nrow(current$form)) {
    entry <- i25_import(current,i25_read_text(p("review-items.csv")),i25_read_text(p("decisions.csv")),
                        current,prior=previous)
    history <- c(history,list(entry))
  }
  i25_write_pilot(destination,history=history,parent=x$build_id,prior_usage=i25_read_text(p("build-history.csv")))
}
if(sys.nframe()==0L) {
  args <- commandArgs(trailingOnly=TRUE)
  i25_require(length(args) %in% c(1L,3L),"Supply new destination [parent trusted_parent_receipt_sha256]")
  if(length(args)==1L) i25_write_pilot(args[1]) else i25_pilot_rebuild(args[2],args[1],args[3])
  cat("Verified fictional I25 pilot. Keep this receipt hash independently for the next local review.\n",
      i25_sha(file.path(args[1],"receipt.json")),"\n")
}
