for(m in c("i25_terminology","i25_review_fixture","i25_codes"))
  source(paste0("R/",m,".R"),encoding="UTF-8")

local({
  original <- Sys.getenv("DALYCARE_MIN_CELL_COUNT",unset=NA_character_)
  on.exit(if(is.na(original)) Sys.unsetenv("DALYCARE_MIN_CELL_COUNT")
          else Sys.setenv(DALYCARE_MIN_CELL_COUNT=original))
  Sys.setenv(DALYCARE_MIN_CELL_COUNT="5")
  a <- i25_code_fixture()
  b <- i25_code_fixture(TRUE)
  ref <- i25_fictional_review()$ref
  release <- i25_code_release()
  public <- function(f=a,permit=release,reference=ref)
    i25_collect_codes(f$rows,f$rule,reference,permit)$researcher
  denied <- function(x) stopifnot(identical(x,list(status="withheld")))
  both <- function(first=a,second=b,permit=release) {
    fixtures <- list("FICT-COUNTS"=first,"FICT-SECOND"=second)
    i25_code_collection(rev(names(fixtures)),fixtures,permit)
  }
  baseline <- public()
  stopifnot(identical(baseline$status,"screened_synthetic"))
  # The smallest membership group in this fixture has 50 people.
  Sys.setenv(DALYCARE_MIN_CELL_COUNT="50")
  stopifnot(identical(public(),baseline))
  for(env in c("50.1","50.0000000000000001","120","bad","Inf","0","0x05","5e0"," 5","5 ")) {
    Sys.setenv(DALYCARE_MIN_CELL_COUNT=env)
    denied(public())
  }
  five <- a
  five$rows$analysiscode[five$rows$person_id %in% sprintf("P-%03d",1:5)] <- "F1234"
  Sys.setenv(DALYCARE_MIN_CELL_COUNT="5.0000000000000000")
  stopifnot(public(five)$status=="screened_synthetic")
  Sys.setenv(DALYCARE_MIN_CELL_COUNT="5.0000000000000001")
  denied(public(five))
  Sys.setenv(DALYCARE_MIN_CELL_COUNT="5")
  for(k in list(NA_real_,NaN,Inf,4L,5.1,51L,"5",matrix(5),c(5,6))) {
    p <- release
    p$min_cell <- k
    denied(public(permit=p))
  }
  denied(public(permit=as.data.frame(release)))
  p <- release
  p$presence <- matrix(TRUE)
  denied(public(permit=p))
  p <- release
  p$coverage <- NA
  denied(public(permit=p))

  # A complete inventory discloses vocabulary size by row count. The two
  # record counts also reconstruct the union in this fixture. A projection
  # cannot grant implicit permission for either quantity.
  stopifnot(nrow(baseline$inventory)==unique(baseline$coverage$distinct_denominator),
            sum(baseline$inventory$records)==baseline$combined$records,
            sum(baseline$coverage$records)==unique(baseline$inventory$record_denominator))
  for(flag in c("presence","period","joint","inventory","vocabulary",
                "vocabulary_denominator","coverage","groups",
                "record_denominator","person_denominator")) {
    p <- release
    p[[flag]] <- FALSE
    denied(public(permit=p))
    stopifnot(identical(both(permit=p),both(permit=NULL)))
  }
  denied(public(permit=within(release,{coverage <- FALSE; records <- FALSE})))
  denied(public(permit=within(release,{vocabulary <- FALSE; records <- FALSE})))
  denied(public(permit=within(release,policy <- "fictional-counts-v1")))
  denied(public(permit=c(release,list(coverage=TRUE))))
  denied(public(permit=c(release,list(extra=TRUE))))
  denied(public(permit=structure(release,override=TRUE)))
  denied(public(permit=as.pairlist(release)))
  for(flag in names(release)) {
    p <- release
    names(p)[names(p)==flag] <- paste0(flag,"_other")
    denied(public(permit=p))
    denied(public(permit=release[setdiff(names(release),flag)]))
  }
  for(flag in setdiff(names(release),c("min_cell","policy"))) {
    for(value in list(NA,1L,"true",matrix(TRUE),c(TRUE,FALSE))) {
      p <- release
      p[[flag]] <- value
      denied(public(permit=p))
    }
  }
  # Exhaust the full permission matrix. Exactly five authorised projections
  # exist: both bases, or either basis with either setting for the unused
  # denominator. Every linked flag must be explicitly true in each projection.
  flags <- setdiff(names(release),c("min_cell","policy"))
  supported <- list(character(),"people","records",
                    c("people","person_denominator"),c("records","record_denominator"))
  stopifnot(length(flags)==12L)
  for(mask in seq.int(0L,2^length(flags)-1L)) {
    off <- flags[as.logical(intToBits(mask)[seq_along(flags)])]
    permit <- release
    permit[off] <- rep(list(FALSE),length(off))
    expected <- any(vapply(supported,setequal,logical(1),off))
    stopifnot(identical(is.finite(.i25_code_k(permit)),expected))
  }
  # An independently allowed basis has no columns or denominators from
  # the omitted basis. The coverage table needs the same projection.
  for(drop in c("records","people")) {
    omitted <- if(drop=="records") c("records","record_denominator","well_formed_records")
               else c("people","person_denominator")
    p <- release
    p[[drop]] <- FALSE
    p[[omitted[2]]] <- FALSE
    result <- public(permit=p)
    stopifnot(identical(result$status,"screened_synthetic"))
    for(tab in c("inventory","coverage","combined"))
      stopifnot(identical(result[[tab]],baseline[[tab]][setdiff(names(baseline[[tab]]),omitted)]))
  }
  # A denied request cannot distinguish a cell-screen failure.
  small <- a
  small$rows$analysiscode[1] <- "F99999"
  for(p in list(within(release,presence <- FALSE),
                within(release,{records <- FALSE; people <- FALSE}))) {
    stopifnot(identical(public(a,p),list(status="withheld")),
              identical(public(small,p),public(a,p)))
  }

  # Invalid input and unexpected conditions produce the same public
  # response. Do not evaluate the fixture at all for a denied grant.
  tried <- FALSE
  denied(i25_collect_codes({tried <- TRUE; stop("unreachable")},a$rule,ref,
                           within(release,vocabulary <- FALSE))$researcher)
  stopifnot(!tried)
  denied(i25_collect_codes(stop("private detail"),a$rule,ref,release)$researcher)
  denied(i25_collect_codes({warning("private detail"); a$rows},a$rule,ref,release)$researcher)
  denied(i25_collect_codes({message("private detail"); a$rows},a$rule,ref,release)$researcher)
  hidden <- both(permit=NULL)
  stopifnot(identical(i25_code_collection(c("FICT-COUNTS","FICT-SECOND"),
                                         {tried <- TRUE; stop("unreachable")},NULL),hidden),
            !tried,identical(hidden,list(discovery=data.frame(status="withheld"),by_field=list())))

  # A single common participant invalidates a disjoint-source release.
  bshared <- b
  bshared$rows$person_id[bshared$rows$person_id=="P-301"] <- "P-001"
  overlapping <- both(second=bshared)
  stopifnot(identical(overlapping,hidden))
  stopifnot(!grepl("P-001",jsonlite::toJSON(overlapping),fixed=TRUE))
  # No overlap signal is emitted when the release itself is absent.
  stopifnot(identical(both(permit=NULL),both(second=bshared,permit=NULL)))
  disjoint <- both()
  stopifnot(length(disjoint$by_field)==2L,all(disjoint$discovery$status=="screened_synthetic"),
            all(vapply(disjoint$by_field,function(x)x$status=="screened_synthetic",logical(1))))
  for(key in c("record_id","person_id","event_day","analysis_code")) {
    y <- b
    y$rows[[key]] <- NULL
    stopifnot(identical(both(second=y),hidden))
  }
  y <- b
  y$rows$record_id[1] <- y$rows$record_id[2]
  stopifnot(identical(both(second=y),hidden),identical(both(second=y,permit=NULL),hidden))
  denied(public(y,permit=NULL))
  y <- b
  names(y$rows)[names(y$rows)=="analysis_code"] <- "private_code"
  stopifnot(identical(both(second=y),hidden))
  y <- a
  y$rows$analysiscode[1] <- NA_character_
  stopifnot(identical(both(first=y),hidden),identical(both(first=small),hidden))
  y <- a
  y$rows <- y$rows[rev(seq_len(nrow(y$rows))),]
  stopifnot(identical(public(y),baseline))
  y <- a
  y$rows$record_id[1] <- "R-9999"
  denied(public(y))
  y <- a
  y$rows$person_id[1:2] <- rev(y$rows$person_id[1:2])
  denied(public(y))
  y <- a
  y$rows$event_day[1] <- "2024-06-02"
  denied(public(y))

  # Do not let R partially match approval, count, reference or fixture fields.
  for(key in names(a$rule)) {
    y <- a
    names(y$rule)[names(y$rule)==key] <- paste0(key,"_other")
    denied(public(y))
  }
  renamed <- ref
  names(renamed) <- paste0(names(renamed),"_other")
  denied(public(reference=renamed))
  bad <- a
  names(bad) <- c("rows_other","rule_other")
  stopifnot(identical(both(first=bad),hidden))
  bad <- a
  bad$rule$expected_rows <- 600L
  bad$rows <- bad$rows[seq_len(600),]
  denied(public(bad))
  for(k in list("100",NA_real_,1.2,matrix(5),c(50,60))) {
    y <- a
    y$rule$inventory_limit <- k
    denied(public(y))
  }

  # Each record must contribute one plain value to every required field.
  for(key in c("source","event_day","person_id","record_id","analysiscode")) {
    y <- a
    alt <- if(key=="person_id") b$rows$person_id else a$rows[[key]]
    y$rows[[key]] <- I(cbind(a$rows[[key]],alt))
    denied(public(y))
  }
  y <- a
  y$rows$record_id[1] <- paste0(" ",y$rows$record_id[2])
  denied(public(y))
  y <- a
  y$rows$analysiscode[] <- NA_character_
  for(key in c("records","people")) {
    p <- release
    p[[key]] <- FALSE
    empty <- public(y,p)
    stopifnot(empty$status=="screened_synthetic",nrow(empty$inventory)==0L,
              identical(names(empty$inventory),names(public(permit=p)$inventory)),
              !key %in% names(empty$inventory),all(empty$coverage$distinct_denominator==0L))
  }
})
cat("PASS code policy floor, exact contracts, typed records, overlap and empty inventory\n")
