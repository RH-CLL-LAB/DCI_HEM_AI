# Run only from a new extraction with the fictional generator alongside, outside the ZIP.
args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args)==2L, args[[2]] %in% c("six","full","partial","probe","error"))
dev <- normalizePath(args[[1]], winslash="/",mustWork=TRUE)
stopifnot(!any(nzchar(Sys.getenv(c("DALYCARE_BOOTSTRAP_PATH","DALYCARE_ATLAS_DBNAME",
                                   "DALYCARE_ATLAS_SOURCE_MAP","DALYCARE_ATLAS_OUTPUT_ROOT")))))
Sys.setenv(DALYCARE_TEST_MAP_73=if(args[[2]]=="full")"TRUE" else "FALSE",
           DALYCARE_ATLAS_DB_PROFILE="FALSE",DALYCARE_ATLAS_PREFLIGHT_ONLY=if(args[[2]]=="probe")"TRUE" else "FALSE")
root <- normalizePath(".",winslash="/")
for(f in c("helper.R","registry-v2-fixture.R")) {
  if(!dir.exists("tests")) dir.create("tests")
  stopifnot(file.copy(file.path(dev,"tests",f),file.path("tests",f)))
}
gen <- readLines(file.path(dev,"i25/runner-r1/tests/generate-production-site.R"),warn=FALSE,encoding="UTF-8")
cut <- grep("^timing<-system.time",gen)
stopifnot(length(cut)==1)
eval(parse(text=gen[seq_len(cut-1L)]),envir=.GlobalEnv)
if(args[[2]]=="error") {
  # File tampering must stop before collection, with no raw diagnostic text.
  cat("DO_NOT_ECHO_CANARY",file=path,append=TRUE)
}
if(args[[2]]=="partial") {
  # One well-formed file with an unreadable CSV header, counted as failed.
  writeBin(raw(),map$source[[3]])
  fixture$files[[3]] <- sha(map$source[[3]])
  options(dalycare.i25.generated_fixture=fixture)
}
if(args[[2]]=="probe") {
  Sys.unsetenv("DALYCARE_ATLAS_PREFLIGHT_ONLY")
  source("RUN_I25_PREFLIGHT.R",encoding="UTF-8")
  stopifnot(!nzchar(Sys.getenv("DALYCARE_ATLAS_PREFLIGHT_ONLY")))
} else source("RUN_DALYCARE_ATLAS_73_SOURCE.R",encoding="UTF-8")
if(args[[2]]=="error") {
  stopifnot(isTRUE(dalycare_atlas_failed),!exists("dalycare_atlas_result"),
            !any(grepl("CANARY",dalycare_i25_feedback)))
} else {
  stopifnot(identical(dalycare_atlas_failed,FALSE))
  x <- dalycare_atlas_result
  run <- x$run_dir
  note <- file.path(run,"logs","I25-feedback.txt")
  stopifnot(file.exists(note),identical(readLines(note),dalycare_i25_feedback))
  if(args[[2]]=="probe") {
    stopifnot(isTRUE(x$preflight_only),file.exists(x$readiness_file),!file.exists(file.path(run,"site/DALYCARE_atlas.html")))
  } else {
    stopifnot(file.exists(x$html),file.exists(file.path(run,"site.zip")),isTRUE(x$i25_verified))
    site <- file.path(run,"site")
    m <- jsonlite::fromJSON(file.path(site,"public-manifest.json"))
    stopifnot(identical(m$run_id,basename(run)),identical(m$build_origin,"collection"),
              identical(m$build_id,x$i25_build),all(c("I25_evidence.html","i25-evidence.js","i25-evidence.css") %in% m$files$path),
              !any(grepl("I25-feedback|logs/|recovery|reviewer/|answer-key",m$files$path)))
    stopifnot(identical(m$outcomes$collection,if(args[[2]]=="partial")"partial" else "complete"))
    keys <- setNames(x$completion$summary$value,x$completion$summary$metric)
    stopifnot(as.integer(keys[["expected_sources"]])==if(args[[2]]=="full")73L else 6L)
    save <- file.path(run,"logs","I25-local-review.txt")
    stopifnot(file.exists(save))
    cat("PASS verified screened reader, fresh run, phase and zip\n")
  }
}
cat("PASS field case",args[[2]],"\n")
