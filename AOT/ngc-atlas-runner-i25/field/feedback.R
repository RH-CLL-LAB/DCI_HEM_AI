# Only emit a closed vocabulary of software states. Never paste incoming text.
i25_choice <- function(x, choices, fallback="unknown") {
  if(is.character(x) && length(x)==1L && !is.na(x)) {
    idx <- match(x,choices)
    if(!is.na(idx)) return(choices[[idx]])
  }
  fallback
}

i25_feedback <- function(result=NULL,stage=NULL,code=NULL,verified=FALSE) {
  phases <- c("collection","interpretation","website","packaging")
  statuses <- c("complete","partial","failed","not_started","running")
  codes <- c("invalid_configuration","invalid_source_map","invalid_policy","invalid_dictionary",
    "missing_dependency","missing_or_invalid_template","destination_invalid_or_not_writable",
    "publication_membership_invalid","publication_checksum_mismatch","publication_schema_invalid",
    "publication_byte_budget","publication_privacy_failed","publication_path_invalid",
    "package_validation_failed","publication_promotion_failed","package_failed","site_writer_failed",
    "source_integrity","verification_failed","unexpected_stage_error","session_or_settings","interrupted")
  probe <- isTRUE(result$preflight_only)
  bad <- !is.null(stage)
  state <- if(bad) "failed" else if(probe) "preflight_only" else
    i25_choice(result$overall_status,c("complete","partial"))
  lines <- c("DALY-CARE Atlas I25 field build 1",paste("result =",state))
  if(bad) lines <- c(lines,
      paste("stage =",i25_choice(stage,c("startup","preflight",phases,"verification"))),
      paste("category =",i25_choice(code,codes)))
  if(probe) {
    status <- result$readiness$status
    flag <- if(!length(status)) "unknown" else if(all(status %in% c("configured","keys_nonmissing")))
        "no_flags" else "review_needed"
    lines <- c(lines,paste("preflight checks =",flag))
  }
  for(k in phases) {
    value <- if(k %in% names(result$phase_outcomes)) result$phase_outcomes[[k]] else NULL
    lines <- c(lines,paste(k,"=",i25_choice(value,statuses)))
  }
  c(lines,paste("verification =",if(bad && identical(stage,"verification")) "failed" else
    if(!bad && !probe && isTRUE(verified)) "passed" else "not_run"))
}

i25_local_review <- function(x,minutes) {
  lines <- c("I25 | Internal review only | Keep this file inside DALY-CARE",
    sprintf("Elapsed time to this review  %.1f minutes",minutes))
  if(isTRUE(x$preflight_only))
    return(c(lines,"Read logs/clinical_readiness.csv. Check each exception with the data owner.",
      "This check created no site. Source RUN_DALYCARE_ATLAS_73_SOURCE.R for fresh collection."))
  summary <- x$completion$summary
  lines <- c(lines,"","Source inventory")
  for(k in c("expected_sources","profiled_sources","partial_sources","missing_sources","skipped_sources")) {
    n <- summary$value[summary$metric==k]
    if(length(n)==1L && !is.na(n) && grepl("^[0-9]+$",n))
      lines <- c(lines,paste(gsub("_"," ",k),"=",n))
  }
  issues <- c(key_issue_fields="Review person keys and their scope.",
    query_issue_fields="Check the access and query logs with the local operator.",
    budget_issue_fields="Review memory and query budgets before running another scan.",
    needs_unit_evidence_fields="Check reviewed stored units and numerical policies.",
    needs_mapping_fields="Check local definitions, units and field mappings.",
    field_unavailable_fields="Compare the requested fields with the approved source schema.",
    privacy_withheld_fields="Withheld results must stay hidden. Never estimate suppressed cells.",
    unassessed_fields="Check which fields were outside the requested profiling mode.")
  lines <- c(lines,"","Where to start")
  if(!identical(x$phase_outcomes[["collection"]],"complete"))
    lines <- c(lines,"Partial collection. Review outputs/atlas_source_resolution.csv and the access report first.")
  r <- x$completion$registries
  for(k in intersect(names(issues),names(r))) {
    if(any(suppressWarnings(as.numeric(as.character(r[[k]])))>0,na.rm=TRUE)) lines <- c(lines,issues[[k]])
  }
  c(lines,"Inspect outputs/atlas_completion_summary.csv and outputs/atlas_registry_completion.csv.",
    "Use logs/atlas_build_status.tsv to distinguish collection, interpretation, website and ZIP issues.",
    "Interpret schema-only, unavailable, withheld and unassessed results separately. None establishes absence.",
    "The expanded terminology pack and experimental event-level distributions are outside this build.",
    "","Researcher walkthrough | Use an authorised study question",
    "1. Start at the Atlas home page. Could you identify a usable source and a relevant field quickly?",
    "2. Check the source status and dates. Could you tell the difference between loaded and usable?",
    "3. Open Check codes & distributions. Can you distinguish a definition from an observation?",
    "4. Could you find the unit, denominator and any reason a result was withheld?",
    "5. Open a second tab and return. Was the original source or search still clear?",
    "Record locally which step was slow or confusing, the expected behaviour and what happened.",
    "For outside discussion use only allowed status categories and fictional examples.",
    "The site, this review, outputs, screenshots, settings and logs stay in DALY-CARE.")
}
