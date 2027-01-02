# Local evidence checks for I25. No source map loader, bootstrap or database.
i25_require_project_review <- function(review) {
  round <- file.path(review,"round-03")
  receipt <- file.path(round,"receipt.json")
  pin <- "75d89d3c944313413bb9c140c0d3d2cae3d38b4e51de0ac53e4627e318bb7f69"
  i25_require(dir.exists(round) && file.access(review,4L)==0L &&
              identical(i25_sha(receipt),pin),"Unverified project review receipt")
  meta <- jsonlite::fromJSON(receipt)
  files <- c("review-items.csv"="review_sha256","pending.csv"="pending_sha256",
             "decisions-template.csv"="form_sha256")
  i25_require(identical(meta$pack,i25_project_pin()) && meta$pending==0L &&
              meta$quality_samples==5L && meta$external_conflicts==1L &&
              all(vapply(names(files),function(k)
                identical(i25_sha(file.path(round,k)),meta[[files[[k]]]]),logical(1))) &&
              identical(i25_sha(receipt),pin),"Changed quality round")
  # Include hidden response directories. No new build may skip reconciliation.
  dirs <- list.dirs(review,recursive=TRUE,full.names=TRUE)
  i25_require(length(dirs)>0 && all(file.access(dirs,4L)==0L) &&
    !length(list.files(review,pattern="^next-build[.]json$",recursive=TRUE,
                       all.files=TRUE,ignore.case=TRUE)),"Reconcile review feedback before rebuilding.")
  invisible(TRUE)
}

i25_readiness <- function(root=".",review=file.path(root,"..","reference-work","review")) {
  # Keep the existing environment's minimum in force. Test internal results and
  # default withholding without printing diagnostics, exact statistics or paths.
  checks <- character()
  check <- function(key,condition) {
    i25_require(isTRUE(condition),paste("Local check failed",key))
    checks <<- c(checks,key)
  }
  check("Review receipt and rebuild controls",i25_require_project_review(review))
  pack <- i25_open_project(root)
  check("Project reference and parent editions",pack$manifest$eligible==46359L &&
    pack$manifest$held==0L && pack$manifest$external_conflicts==1L)
  pat <- function(code,day=NULL)
    pack$lookup("DK-PATO",pack$manifest$editions[["DK-PATO"]],code,day)
  lab <- function(code,day=NULL)
    pack$lookup("IFCC-NPU",pack$manifest$editions[["IFCC-NPU"]],code,day)
  pair <- pat(c("FE14K0","FE13M0"),"2027-01-01")
  check("Dated pathology, distinct markers and interval gaps",
    identical(pair$label,c("CSF1R mutation ikke p\u00e5vist","CEBPA mutation ikke p\u00e5vist")) &&
    pair$full[1]=="" && pair$warning[1]=="project_confirmed_short_text" &&
    pat("FE14K0")$state=="date_required" && pat("M48820","1980-12-18")$state=="outside_interval")
  check("Current NPU, retirement and historical abstention",lab("NPU26944")$state=="defined" &&
        lab("NPU63013")$state=="retired_in_labterm" &&
        lab("NPU26944","2024-01-01")$state=="snapshot_only")
  # The schemas are fabricated here. This verifies selection, not source access.
  selected <- sprintf("FICT-%03d",1:73)
  schemas <- setNames(rep(list(c("analysisCode","candidate_code","batchid")),71),selected[1:71])
  schemas[[selected[72]]] <- "other"
  scan <- i25_plan_reference_fields(schemas,selected,"2027-01-01")
  check("All selected sources, including unavailable schemas",
    setequal(scan$source,selected) && sum(scan$status=="schema_unavailable")==1L &&
    sum(scan$status=="no_candidate")==1L && sum(scan$status=="unassessed")==142L &&
    all(scan$observation=="not_collected") && !any(scan$collection_authorised))
  code <- i25_code_pilot()
  check("Complete records, distinct people and direct union",
    code$status=="complete" && code$internal$combined$records==1000 &&
    code$internal$combined$people==300 && identical(code$internal$inventory$people,c(100,250)) &&
    is.null(code$researcher$inventory))
  z <- i25_measurement_pilot()
  q <- z$internal
  check("Verified units, quartiles and both weights by year",z$status=="complete" &&
    nrow(q)==6L && all(q$iqr==q$q3-q$q1) && setequal(q$period,c("overall","2023","2024")) &&
    q$median[q$period=="overall" & q$basis=="reading"]==40 &&
    q$median[q$period=="overall" & q$basis=="person_median"]==10 &&
    z$researcher$status=="withheld")
  policy <- i25_code_release()
  policy$min_cell <- 301L
  blocked <- i25_measurement_pilot(i25_measurement_pilot_release("joint",301L))
  check("Stricter thresholds withhold both outputs",
    is.null(i25_code_pilot(policy)$researcher$inventory) && blocked$researcher$status=="withheld")
  check("Review receipt still current",i25_require_project_review(review))
  list(schema="i25.local-readiness.1",local_checks=checks,pack=i25_project_pin(),
       live_access=FALSE,collection_authorised=FALSE,transfer_authorised=FALSE,
       release_authorised=FALSE,ngc_status="HOLD",
       outstanding=c("Approved terminology editions and permitted uses",
                     "Reviewed source fields, event dates, record keys and person keys",
                     "Unit, method, specimen and conversion approvals",
                     "Joint disclosure policy for counts, periods and distributions",
                     "Target adapter validation and operational approval"))
}
