# Fictional, closed-contract code collector. No database or identifier export.
i25_code_fixture <- function(secondary=FALSE) {
  people <- c(rep(1:100,6),51:300,51:200)
  rows <- data.frame(source="FICT-COUNTS",record_id=sprintf("R-%04d",seq_along(people)),
    person_id=sprintf("P-%03d",people),event_day="2024-06-01",
    analysiscode=rep(c("F02000","F03000"),c(600,400)),code="ignore",stringsAsFactors=FALSE)
  rule <- list(source="FICT-COUNTS",field="analysiscode",role="laboratory",
    system="F-LAB",edition="E1",start="2024-01-01",end="2024-12-31",
    reference_revision=i25_pilot_authority()$revision,approved_group="F02000",
    union_codes=c("F02000","F03000"),
    record_key="record_id",person_key="person_id",person_reviewed=TRUE,
    authorized=TRUE,complete=TRUE,expected_rows=nrow(rows),inventory_limit=100L)
  if(isTRUE(secondary)) {
    rule$source <- "FICT-SECOND"
    rule$field <- "analysis_code"
    rows$source <- rule$source
    names(rows)[names(rows)=="analysiscode"] <- rule$field
    # Independent second source with a disjoint synthetic identifier range.
    rows$person_id <- sprintf("P-%03d",people+300L)
  }
  list(rows=rows,rule=rule)
}
# All flags apply only to the pinned fictional 2024 bindings. A grant for
# a column cannot implicitly grant the population or denominator it reveals.
i25_code_release <- function() list(policy="fictional-counts-v2",presence=TRUE,
  period=TRUE,joint=TRUE,inventory=TRUE,vocabulary=TRUE,vocabulary_denominator=TRUE,
  groups=TRUE,coverage=TRUE,records=TRUE,record_denominator=TRUE,
  people=TRUE,person_denominator=TRUE,min_cell=5L)

.i25_withheld_codes <- function() list(status="withheld")

# Only exact, plain inputs can establish a grant or a complete inventory.
# A data.frame is also a list in R, and $ can silently read a longer name.
.i25_code_list <- function(x,keys) {
  typeof(x)=="list" && identical(names(attributes(x)),"names") &&
    !anyDuplicated(names(x)) && setequal(names(x),keys)
}
.i25_code_integer <- function(x) {
  is.numeric(x) && is.null(attributes(x)) && length(x)==1L &&
    is.finite(x) && x==floor(x)
}
.i25_code_k <- function(release) {
  policy <- i25_code_release()
  flags <- setdiff(names(policy),c("policy","min_cell"))
  if(!.i25_code_list(release,names(policy)) ||
     !identical(release$policy,policy$policy) ||
     !all(vapply(release[flags],function(x) identical(x,TRUE) || identical(x,FALSE),logical(1))) ||
     !.i25_code_integer(release$min_cell) || release$min_cell<policy$min_cell) return(Inf)
  # This pilot supports the linked tables only. Counting inventory rows
  # recovers vocabulary size, category totals expose singleton codes, and
  # adding disjoint code counts recovers the group and coverage totals.
  # Removing an unapproved column/table cannot remove those implications.
  linked <- c("presence","period","joint","inventory","vocabulary",
              "vocabulary_denominator","coverage","groups")
  if(!all(unlist(release[linked],use.names=FALSE)) ||
     !(release$records || release$people) ||
     (release$records && !release$record_denominator) ||
     (release$people && !release$person_denominator)) return(Inf)
  .i25_threshold_k(release$min_cell)
}

i25_collect_codes <- function(rows,rule,ref,release=NULL) {
  # Keep technical diagnostics private. A missing grant permits internal
  # fixture checks only. An invalid grant stops before forcing the rows.
  unavailable <- function(reason) list(status=reason,researcher=.i25_withheld_codes())
  reject <- function(e) unavailable("unverified")
  tryCatch({
    k <- .i25_code_k(release)
    if(!is.null(release) && !is.finite(k)) return(unavailable("unverified"))
    if(!is.list(rule) || is.object(rule) || !.i25_code_list(ref,c("rows","id","revision")))
      return(unavailable("unverified"))
    template <- i25_code_fixture(identical(rule[["source",exact=TRUE]],"FICT-SECOND"))$rule
    scope <- setdiff(names(template),c("person_reviewed","complete","expected_rows","inventory_limit"))
    if(!.i25_code_list(rule,names(template)) || !identical(rule[scope],template[scope]) ||
       !identical(ref$revision,template$reference_revision) ||
       !identical(ref$revision,i25_hash(ref$rows))) return(unavailable("unverified"))
    if(!identical(rule$complete,TRUE) || !identical(class(rows),"data.frame") || anyDuplicated(names(rows)) ||
       !all(c("source",rule$field,rule$record_key,"event_day") %in% names(rows)) ||
       !.i25_code_integer(rule$expected_rows) || nrow(rows)!=rule$expected_rows)
      return(unavailable("incomplete"))
    if(!nrow(rows)) return(unavailable("empty"))
    # A caller cannot turn a truncated fixture into a complete census by
    # reducing the asserted total alongside the rows.
    if(rule$expected_rows!=template$expected_rows) return(unavailable("incomplete"))
    column <- function(x) is.character(x) && !is.object(x) && is.null(dim(x)) &&
      length(x)==nrow(rows) && all(validEnc(x))
    key <- rows[[rule$record_key]]; day <- rows$event_day
    if(!column(key) || !column(day) || !column(rows[[rule$field]]) || !column(rows$source) ||
      !isTRUE(all(rows$source==rule$source)) || anyNA(key) || any(!nzchar(key) | trimws(key)!=key) ||
      anyDuplicated(key) || !isTRUE(all(format(as.Date(day,"%Y-%m-%d"),"%Y-%m-%d")==day &
        day>=rule$start & day<=rule$end))) return(unavailable("unverified_records"))
    person <- rows[[rule$person_key]]
    if(!identical(rule$person_reviewed,TRUE) || !column(person) || anyNA(person) ||
      !all(grepl("^P-[0-9]{3}$",person))) return(unavailable("person_key_unavailable"))
    if(!isTRUE(.i25_code_census_ok(rows,rule))) return(unavailable("incomplete"))
    raw <- trimws(rows[[rule$field]])
    state <- ifelse(is.na(raw) | !nzchar(raw),"missing",
      ifelse(grepl("[,;|]",raw),"multiple",ifelse(grepl("^F[0-9]{4,5}$",raw),"unrecognised","malformed")))
    defs <- ref$rows
    defs <- defs[defs$system==rule$system & defs$edition==rule$edition & defs$status=="active" &
      defs$start<=rule$start & defs$end>=rule$end,,drop=FALSE]
    recognized <- state=="unrecognised" & raw %in% defs$code
    state[recognized] <- "reference_only"
    state[recognized & raw %in% rule$approved_group] <- "locally_grouped"
    tokens <- sort(unique(raw[recognized]),method="radix")
    if(!.i25_code_integer(rule$inventory_limit) ||
       !isTRUE(rule$inventory_limit>0 && rule$inventory_limit<=template$inventory_limit &&
        length(unique(raw[state=="unrecognised" | recognized]))<=rule$inventory_limit))
      return(unavailable("inventory_overflow"))
    # No unrecognised text survives into a result. The public group counts
    # all use the same enrolled denominator, including missing-code records.
    pid <- unique(person); size <- length(pid)
    counts <- function(mask) c(records=sum(mask),people=length(unique(person[mask])))
    categories <- c("missing","multiple","malformed","unrecognised","reference_only","locally_grouped")
    summarise <- function(levels,field) {
      m <- t(vapply(levels,function(l)counts(!is.na(field) & field==l),numeric(2)))
      # vapply cannot infer count names when there are no recognised codes.
      colnames(m) <- c("records","people")
      data.frame(m,record_denominator=rep(nrow(rows),length(levels)),person_denominator=rep(size,length(levels)),
                 row.names=NULL)
    }
    coverage <- data.frame(category=categories,summarise(categories,state))
    wellformed <- recognized | state=="unrecognised"
    # Distinct text identifiers and source records answer different questions.
    # Derive both from the complete inventory before any thresholding.
    coverage$distinct_codes <- vapply(categories,function(category)
      length(unique(raw[wellformed & state==category])),integer(1))
    coverage$distinct_denominator <- length(unique(raw[wellformed]))
    coverage$well_formed_records <- sum(wellformed)
    union <- counts(recognized & raw %in% rule$union_codes)
    combined <- data.frame(group="FICT-PAIR",records=unname(union["records"]),people=unname(union["people"]),
                           record_denominator=nrow(rows),person_denominator=size)
    code <- ifelse(recognized,raw,NA_character_)
    inventory <- data.frame(code=tokens,summarise(tokens,code))
    internal <- list(coverage=coverage,inventory=inventory,combined=combined)
    hidden <- function() list(status="complete",internal=internal,researcher=.i25_withheld_codes())
    if(!is.finite(k)) return(hidden())
    # Partition records by recognized code or residual status. Partition people
    # by complete membership, including overlaps, and by multiplicity to guard
    # against isolating a sole repeated contributor by subtracting two totals.
    group <- ifelse(recognized,code,state)
    signature <- vapply(split(group,person),function(x)
      paste(sort(x,method="radix"),collapse="|"),character(1))
    safe <- function(values,total) all((values==0 | values>=k) & (total-values==0 | total-values>=k))
    if(any(table(signature)<k) || size<k ||
       any(state=="unrecognised") ||
       !safe(c(inventory$records,coverage$records,combined$records),nrow(rows)) ||
       !safe(c(inventory$people,coverage$people,combined$people),size)) return(hidden())
    scope_columns <- function(x) {
      if(!isTRUE(release$records)) x[intersect(names(x),c("records","record_denominator","well_formed_records"))] <- NULL
      if(!isTRUE(release$people)) x[c("people","person_denominator")] <- NULL
      data.frame(source=rep(rule$source,nrow(x)),field=rep(rule$field,nrow(x)),
        system=rep(rule$system,nrow(x)),edition=rep(rule$edition,nrow(x)),
        period=rep("2024",nrow(x)),x)
    }
    visible <- list(status="screened_synthetic",inventory=scope_columns(inventory),
                    coverage=scope_columns(coverage),combined=scope_columns(combined))
    list(status="complete",internal=internal,researcher=visible)
  },warning=reject,error=reject,message=reject)
}
i25_code_pilot <- function(release=NULL) {
  f <- i25_code_fixture()
  i25_collect_codes(f$rows,f$rule,i25_fictional_review()$ref,release)
}

# Only a fully screened release can name the pinned discovery fields.
# Unknown or incomplete scopes cannot establish disjointness.
i25_code_collection <- function(selected,fixtures,release=NULL) {
  denied <- list(discovery=data.frame(status="withheld"),by_field=list())
  reject <- function(e) denied
  tryCatch({
    if(!is.finite(.i25_code_k(release)) ||
       !is.character(selected) || is.object(selected) || !is.null(dim(selected)) ||
       !length(selected) || anyNA(selected) || anyDuplicated(selected)) return(denied)
    bindings <- lapply(c(FALSE,TRUE),function(s) i25_code_fixture(s)$rule)
    bindings <- Filter(function(b) b$source %in% selected,bindings)
    if(length(bindings)!=length(selected) || !.i25_code_list(fixtures,selected)) return(denied)
    keys <- vapply(bindings,function(b) i25_key(b$source,b$field),character(1))
    results <- setNames(vector("list",length(keys)),keys)
    ref <- i25_fictional_review()$ref
    seen <- character()
    for(i in seq_along(bindings)) {
      binding <- bindings[[i]]
      fixture <- fixtures[[binding$source,exact=TRUE]]
      if(!.i25_code_list(fixture,c("rows","rule")) ||
         !.i25_code_list(fixture$rule,names(binding)) ||
         !identical(fixture$rule$source,binding$source) ||
         !identical(fixture$rule$field,binding$field)) return(denied)
      checked <- i25_collect_codes(fixture$rows,fixture$rule,ref,release)$researcher
      if(!identical(checked$status,"screened_synthetic")) return(denied)
      people <- unique(fixture$rows[[binding$person_key]])
      if(any(people %in% seen)) return(denied)
      seen <- c(seen,people)
      results[[i]] <- checked
    }
    discovery <- do.call(rbind,lapply(bindings,function(b)
      data.frame(source=b$source,field=b$field,role=b$role,status="screened_synthetic")))
    list(discovery=discovery,by_field=results)
  },warning=reject,error=reject,message=reject)
}
