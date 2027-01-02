# I25 field build. Run in a clean RStudio session from the extracted directory.
# A previous result must never look like the result of a failed attempt.
if(exists("dalycare_atlas_result",envir=.GlobalEnv,inherits=FALSE))
  rm("dalycare_atlas_result",envir=.GlobalEnv)
assign("dalycare_atlas_failed",TRUE,envir=.GlobalEnv)
assign("dalycare_atlas_last_error",NULL,envir=.GlobalEnv)
assign("dalycare_i25_feedback",c("result = failed","stage = startup"),envir=.GlobalEnv)
options(dalycare.atlas.active_run_dir=NULL,dalycare.atlas.failure_diagnostics=NULL)

(function() {
  root <- normalizePath(".",winslash="/",mustWork=TRUE)
  started <- proc.time()[["elapsed"]]
  launch <- environment()
  stage <- "startup"
  code <- "source_integrity"
  x <- NULL
  cat("DALY-CARE Atlas I25 | Field build 1\n")
  # Compare every packaged dependency before opening a source. The ZIP hash
  # must also be compared with the independently supplied digest on arrival.
  check <- function() {
    if(any(file.exists(c("_legacy_cartography_inspect","DALYCARE_atlas_AOT_V33.html",
                         "config/cartography-reference")))) stop()
    pin <- readLines("I25-SHA256.txt",warn=FALSE,encoding="UTF-8")
    if(!length(pin) || !all(grepl("^[0-9a-f]{64}  [A-Za-z0-9_./-]+$",pin))) stop()
    names <- substring(pin,67L)
    if(anyDuplicated(names) || any(grepl("^/|(^|/)[.]|//",names)) ||
       !all(c("i25/field/engine.R","i25/field/feedback.R","R/run_atlas.R",
         "config/source-map.dalycare73.tsv","inst/templates/I25_evidence.html") %in% names)) stop()
    for(i in seq_along(names)) {
      p <- normalizePath(names[i],winslash="/",mustWork=TRUE)
      if(!startsWith(p,paste0(root,"/")) ||
         !identical(digest::digest(file=p,algo="sha256"),substr(pin[[i]],1L,64L))) stop()
    }
  }
  handle <- function(e) {
    diag <- getOption("dalycare.atlas.failure_diagnostics")
    if(inherits(e,"atlas_build_error")) {
      stage <- e$stage
      code <- e$code
    }
    if(inherits(e,"interrupt")) code <- "interrupted"
    if(is.null(x) && is.character(diag) && length(diag)==1L && file.exists(diag)) {
      x <- tryCatch({
        info <- utils::read.delim(diag,colClasses="character",stringsAsFactors=FALSE)
        phases <- c("collection","interpretation","website","packaging")
        list(phase_outcomes=setNames(info$value[match(paste0(phases,"_status"),info$metric)],phases))
      },error=function(e)NULL)
    }
    note <- if(exists("i25_feedback",envir=launch,mode="function",inherits=FALSE)) i25_feedback(x,stage,code) else
      c("DALY-CARE Atlas I25 field build 1","result = failed","stage = startup",
        if(identical(code,"missing_dependency")) "category = missing_dependency" else "category = source_integrity")
    assign("dalycare_i25_feedback",note,envir=.GlobalEnv)
    assign("dalycare_atlas_last_error",list(feedback=note,diagnostics=diag),envir=.GlobalEnv)
    cat(paste(note,collapse="\n"),"\n")
    if(length(diag)==1L && file.exists(diag)) {
      cat("Internal diagnostics ",diag,"\n")
      try(writeLines(note,file.path(dirname(diag),"I25-feedback.txt")),silent=TRUE)
    }
    cat("Do not use a site from this attempt. See START-HERE.txt for recovery.\n")
    invisible(FALSE)
  }
  tryCatch({
    if(!requireNamespace("digest",quietly=TRUE)) {
      code <- "missing_dependency"
      stop()
    }
    check()
    source("i25/field/feedback.R",local=TRUE,encoding="UTF-8")
    source("i25/field/engine.R",local=TRUE,encoding="UTF-8")
    code <- "session_or_settings"
    probe <- toupper(Sys.getenv("DALYCARE_ATLAS_PREFLIGHT_ONLY","FALSE"))
    if(!probe %in% c("TRUE","FALSE")) stop()
    cat(if(probe=="TRUE") "Preflight only. No site will be built.\n" else "Starting a fresh collection.\n")
    x <- i25_field_run(root,Sys.getenv("DALYCARE_ATLAS_SOURCE_MAP","config/source-map.dalycare73.tsv"),
                       Sys.getenv("DALYCARE_ATLAS_OUTPUT_ROOT","atlas_runs"),Sys.getenv("DALYCARE_ATLAS_MODE","report"))
    stage <- "verification"
    code <- "verification_failed"
    stopifnot(identical(isTRUE(x$preflight_only),probe=="TRUE"))
    if(!isTRUE(x$preflight_only)) {
      site <- file.path(x$run_dir,"site")
      source("scripts/verify_metadata.R",local=TRUE,encoding="UTF-8")
      catalog <- verify_atlas_metadata(site,root)
      stopifnot(identical(catalog$runner_release,"I25"),identical(catalog$build_origin,"collection"),
        identical(catalog$run_id,basename(x$run_dir)),identical(catalog$run_id,x$run_id),
        identical(catalog$synthetic_validation,identical(Sys.getenv("DALYCARE_SYNTHETIC_VALIDATION"),"TRUE")),
        file.exists(x$html),file.exists(file.path(x$run_dir,"site.zip")))
      for(key in c("collection","interpretation","website"))
        stopifnot(identical(catalog$outcomes[[key]],x$phase_outcomes[[key]]))
      for(f in c("I25_evidence.html","i25-evidence.js","i25-evidence.css","atlas-workspace.js","atlas-workspace.css"))
        stopifnot(identical(digest::digest(file=file.path(site,f),algo="sha256"),
                            digest::digest(file=file.path("inst/templates",f),algo="sha256")))
      x$i25_verified <- TRUE
      x$i25_build <- catalog$build_id
    } else stopifnot(file.exists(x$readiness_file))
    note <- i25_feedback(x,verified=isTRUE(x$i25_verified))
    assign("dalycare_i25_feedback",note,envir=.GlobalEnv)
    cat(paste(note,collapse="\n"),"\n")
    logs <- file.path(x$run_dir,"logs")
    review <- file.path(logs,"I25-local-review.txt")
    tryCatch({
      writeLines(note,file.path(logs,"I25-feedback.txt"))
      writeLines(i25_local_review(x,(proc.time()[["elapsed"]]-started)/60),review)
      cat("Internal review ",review,"\n")
    },error=function(e) cat("Review file unavailable. Use the phase summary and internal completion reports.\n"))
    assign("dalycare_atlas_result",x,envir=.GlobalEnv)
    assign("dalycare_atlas_failed",FALSE,envir=.GlobalEnv)
    if(isTRUE(x$preflight_only)) cat("Review before collection ",x$readiness_file,"\n") else {
      cat("Open ",x$html,"\n")
      cat("Check source coverage ",x$completion_summary,"\n")
      if(!identical(x$overall_status,"complete")) cat("PARTIAL BUILD. Review coverage and limitations before use.\n")
    }
    cat("Keep the run and its diagnostics inside DALY-CARE.\n")
    invisible(TRUE)
  },error=handle,interrupt=handle)
})()
if(sys.nframe()==0L && isTRUE(dalycare_atlas_failed)) stop("I25 run failed.",call.=FALSE)
