# Local control for validate-codes.mjs. Only screened aggregate rows are emitted.
options(warn=2, warnPartialMatchDollar=TRUE, digits=17, scipen=999)
if (!requireNamespace("digest",quietly=TRUE) || !requireNamespace("jsonlite",quietly=TRUE))
  stop("Set R_LIBS_USER to the offline R library with digest and jsonlite.")
for(name in c("i25_terminology","i25_review_fixture","i25_codes"))
  source(paste0("../runner-r1/R/",name,".R"),encoding="UTF-8")
cases <- c("base","single","mixed","all_missing","record_only","people_only","no_coverage",
           "at_floor","over_floor","bad_floor","higher_policy","no_policy","no_presence",
           "no_measure","no_joint","wrong_policy","no_grant","wrong_edition","wrong_role",
           "wrong_revision","wrong_key","unknown_code","incomplete","truncated","recount",
           "bad_date","missing_date","wrong_source","duplicate_key","padded_key","missing_key",
           "unreviewed_person","missing_person","invalid_person","overflow","rare_signature",
           "shared_person","tiny_complement","wrong_field","bad_count","duplicate_rule",
           "duplicate_policy","bad_policy_flag","wrong_validity",
           "no_period","no_inventory","no_groups","no_vocabulary","no_vocabulary_denominator",
           "no_record_denominator","no_person_denominator","inferred_vocabulary",
           "record_projection","people_projection","ambiguous_denominator","legacy_grant",
           "exact_floor","fractional_floor","long_floor","absent_binding","extra_binding",
           "duplicate_selection","unbound_event","shifted_date","substituted_key","swapped_people")

# Repeat each case independently. The SQL fixtures are generated separately.
run <- function(id) {
  Sys.setenv(DALYCARE_MIN_CELL_COUNT="5")
  a <- i25_code_fixture()
  b <- i25_code_fixture(TRUE)
  p <- i25_code_release()
  if(id=="mixed") {
    choices <- c(NA_character_,"not-code","F02000|F03000"," F1234\t","\rF01234 ","F04000","F05000")
    person <- as.integer(sub("^P-","",a$rows$person_id))
    use <- person<=35L
    a$rows$analysiscode[use] <- choices[ceiling(person[use]/5)]
  }
  if(id=="all_missing") a$rows$analysiscode[] <- NA_character_
  if(id=="record_only") p$people <- FALSE
  if(id=="people_only") p$records <- FALSE
  if(id=="no_coverage") p$coverage <- FALSE
  if(id=="no_period") p$period <- FALSE
  if(id=="no_inventory") p$inventory <- FALSE
  if(id=="no_groups") p$groups <- FALSE
  if(id=="no_vocabulary") p$vocabulary <- FALSE
  if(id=="no_vocabulary_denominator") p$vocabulary_denominator <- FALSE
  if(id=="no_record_denominator") p$record_denominator <- FALSE
  if(id=="no_person_denominator") p$person_denominator <- FALSE
  if(id=="inferred_vocabulary") p$coverage <- p$records <- FALSE
  if(id=="record_projection") p$people <- p$person_denominator <- FALSE
  if(id=="people_projection") p$records <- p$record_denominator <- FALSE
  if(id=="ambiguous_denominator") {p$people <- FALSE; p$person_denominator <- NA}
  if(id=="legacy_grant") p$policy <- "fictional-counts-v1"
  if(id=="at_floor") Sys.setenv(DALYCARE_MIN_CELL_COUNT="50")
  if(id=="exact_floor") Sys.setenv(DALYCARE_MIN_CELL_COUNT="50.0000000000000000")
  if(id=="fractional_floor") Sys.setenv(DALYCARE_MIN_CELL_COUNT="50.0000000000000001")
  if(id=="long_floor") Sys.setenv(DALYCARE_MIN_CELL_COUNT=paste0("5.",strrep("0",127L)))
  if(id=="over_floor") Sys.setenv(DALYCARE_MIN_CELL_COUNT="50.1")
  if(id=="bad_floor") Sys.setenv(DALYCARE_MIN_CELL_COUNT="0x05")
  if(id=="higher_policy") p$min_cell <- 51L
  if(id=="no_policy") p <- NULL
  if(id=="no_presence") p$presence <- FALSE
  if(id=="no_measure") p$records <- p$people <- FALSE
  if(id=="no_joint") p$joint <- FALSE
  if(id=="wrong_policy") p$policy <- "unknown"
  if(id=="bad_policy_flag") p$coverage <- NA
  if(id=="duplicate_policy") p <- c(p,p)
  if(id=="duplicate_rule") a$rule <- c(a$rule,a$rule)
  if(id=="no_grant") a$rule$authorized <- FALSE
  if(id=="wrong_edition") a$rule$edition <- "E2"
  if(id=="wrong_role") a$rule$role <- "medication"
  if(id=="wrong_revision") a$rule$reference_revision <- "not-pinned"
  if(id=="wrong_key") a$rule$record_key <- "person_id"
  if(id=="wrong_validity") a$rule$start <- "2024-01-02"
  if(id=="unknown_code")
    a$rows$analysiscode[a$rows$person_id %in% sprintf("P-%03d",1:5)] <- "F99999"
  if(id=="incomplete") a$rule$complete <- FALSE
  if(id %in% c("truncated","recount")) a$rows <- a$rows[1:600,]
  if(id=="recount") a$rule$expected_rows <- 600L
  if(id=="bad_count") a$rule$expected_rows <- 999L
  if(id=="bad_date") a$rows$event_day[1] <- "2025-01-01"
  if(id=="missing_date") a$rows$event_day[1] <- NA_character_
  if(id=="shifted_date") a$rows$event_day[1] <- "2024-06-02"
  if(id=="substituted_key") a$rows$record_id[1] <- "R-9999"
  if(id=="swapped_people") a$rows$person_id[1:2] <- rev(a$rows$person_id[1:2])
  if(id=="wrong_source") a$rows$source[1] <- "FICT-SECOND"
  if(id=="wrong_field") a$rule$field <- "code"
  if(id=="duplicate_key") a$rows$record_id[1] <- a$rows$record_id[2]
  if(id=="padded_key") a$rows$record_id[1] <- " R-0001"
  if(id=="missing_key") a$rows$record_id[1] <- NA_character_
  if(id=="unreviewed_person") a$rule$person_reviewed <- FALSE
  if(id=="missing_person") a$rows$person_id[1] <- NA_character_
  if(id=="invalid_person") a$rows$person_id[1] <- ""
  if(id=="overflow") a$rule$inventory_limit <- 1L
  if(id=="rare_signature") a$rows$analysiscode[1] <- "F03000"
  if(id=="shared_person") b$rows$person_id[b$rows$person_id=="P-301"] <- "P-001"
  if(id=="tiny_complement") a$rows$analysiscode[-1] <- "F03000"
  fixtures <- list("FICT-COUNTS"=a,"FICT-SECOND"=b)
  selected <- if(id %in% c("single","extra_binding")) "FICT-COUNTS" else names(fixtures)
  if(id %in% c("single","absent_binding")) fixtures <- fixtures[1L]
  if(id=="duplicate_selection") selected <- c(selected,selected[1L])
  if(id=="unbound_event") fixtures$unbound <- list(rows=a$rows[1L,])
  answer <- i25_code_collection(selected,fixtures,p)
  out <- answer$by_field
  if(!length(out)) stopifnot(identical(answer,list(discovery=data.frame(status="withheld"),by_field=list())))
  safe <- list()
  for(result in out) {
    if(!identical(result$status,"screened_synthetic")) {
      stopifnot(identical(names(result),"status"))
      next
    }
    for(section in intersect(c("inventory","coverage","combined"),names(result))) {
      x <- result[[section]]
      if(!nrow(x)) next
      key <- switch(section,inventory="code",coverage="category",combined="group")
      item <- x[[key]]
      stopifnot(all(item %in% c("F02000","F03000","F1234","F01234","F04000","F05000",
        "FICT-PAIR","missing","multiple","malformed","unrecognised","reference_only","locally_grouped")))
      row <- data.frame(x[c("source","field","system","edition","period")],section=section,item=item)
      for(k in c("records","people","record_denominator","person_denominator",
                 "distinct_codes","distinct_denominator","well_formed_records"))
        row[[k]] <- if(k %in% names(x)) x[[k]] else NA_integer_
      safe[[length(safe)+1L]] <- row
    }
  }
  src <- if(length(safe)) jsonlite::toJSON(do.call(rbind,safe),na="null",dataframe="rows") else "[]"
  cat(id,"\t",src,"\n",sep="")
}
for(id in cases) run(id)
