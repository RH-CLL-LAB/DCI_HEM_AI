# Run in a new Rscript --vanilla from the adjacent runner.
# Reads the fictional fixtures only. Does not read the workbook or a source.
stopifnot(file.exists("../policy-review/principles.json"))
for (mod in c("i25_terminology","i25_review_fixture","i25_codes","i25_measurements"))
  source(paste0("R/",mod,".R"), encoding="UTF-8")
local({
  out <- list()
  check <- function(area, test, actual, implication) {
    if (!isTRUE(actual)) stop("Unexpected result for ", test)
    out[[length(out)+1L]] <<- list(area=area, test=test, implication=implication)
  }
  Sys.setenv(DALYCARE_MIN_CELL_COUNT="5")
  ref <- i25_fictional_review()$ref
  a <- i25_code_fixture()
  permit <- i25_code_release()
  public <- function(f=a, grant=permit)
    i25_collect_codes(f$rows, f$rule, ref, grant)$researcher
  hidden <- function(x) identical(names(x),"status") && x$status!="screened_synthetic"
  check("D8","Absent release",hidden(public(grant=NULL)),"No code table is returned.")
  full <- public()
  check("D2","Complete fictional census",full$status=="screened_synthetic" &&
    all(full$inventory$record_denominator==nrow(a$rows)) &&
    all(full$inventory$person_denominator==length(unique(a$rows$person_id))),
    "The record and person denominators refer to different units.")
  z <- a
  z$rows$analysiscode[1:50] <- NA_character_
  test <- i25_collect_codes(z$rows,z$rule,ref,NULL)$internal
  check("D2","Missing codes",all(test$inventory$record_denominator==nrow(z$rows)) &&
    sum(test$coverage$records)==nrow(z$rows),"Enrolled records with no code remain in the base.")
  z <- a
  z$rows$record_id[1] <- z$rows$record_id[2]
  check("D2","Duplicate record",hidden(public(z)),"The record key must be unique at the agreed grain.")
  # Review-only interface. No production or release branch. Compare the exact
  # observable representation of invalid, denied and otherwise safe fixtures.
  review_only <- function(candidate) {
    list(status="withheld")
  }
  check("D8","Detailed status in the current pilot",
    identical(public(z,NULL)$status,"unverified_records") &&
    !identical(public(z,NULL)$status,public(grant=NULL)$status),
    "Without a grant the fictional pilot can still distinguish an invalid key. The diagnostic must stay internal.")
  check("D8","Neutral status proposal for the hold",
    all(vapply(list(public(z,NULL),public(grant=NULL),full,
                    i25_measurement_pilot()$researcher,
                    i25_measurement_pilot(i25_measurement_pilot_release())$researcher),
      function(x) identical(serialize(review_only(x),NULL),serialize(list(status="withheld"),NULL)),logical(1))),
    "The hold-only example returns an identical response for five supplied results. It cannot remove messages already logged by a caller.")
  attempted <- FALSE
  neutral <- review_only({attempted <- TRUE; stop("This computation must not run on hold")})
  check("D8","Stop before computing a result",
    !attempted && identical(neutral,list(status="withheld")),
    "The isolated example skips the deferred computation entirely. The existing runner has no such review interface.")
  z <- a
  z$rule$person_reviewed <- FALSE
  check("D2","Unreviewed person key",hidden(public(z)),"No denominator can be inferred from column names.")
  z <- a
  z$rows$analysiscode[1] <- "F99999"
  check("D3","Unrecognised code",hidden(public(z)),"No output from this field. Do not copy the unresolved token.")
  z <- a
  z$rows$analysiscode[1] <- NA_character_
  check("D8","Rare exclusion",hidden(public(z)),"Even common codes can isolate one unusual contributor.")
  for (flag in c("presence","joint")) {
    p <- permit
    p[[flag]] <- FALSE
    check("D8",paste("No",flag,"permission"),hidden(public(grant=p)),"The entire code output is withheld.")
  }
  p <- permit
  p$records <- FALSE
  check("D8","Coverage permission with person counts only",
    all(c("distinct_codes","distinct_denominator") %in% names(public(grant=p)$coverage)) &&
    !"records" %in% names(public(grant=p)$coverage),
    "Coverage still includes vocabulary totals. Require an explicit decision on that scope.")
  b <- i25_code_fixture(TRUE)
  b$rows$person_id <- a$rows$person_id
  scopes <- setNames(list(a,b),c(a$rule$source,b$rule$source))
  joint <- i25_code_collection(names(scopes),scopes,permit)
  check("D9","Two overlapping code streams",length(joint$by_field)==2L &&
    all(vapply(joint$by_field, hidden,logical(1))),
    "Screen both together. This does not test earlier releases.")
  f <- i25_measurement_fixture()
  band <- i25_measurement_pilot_release("joint")
  measure <- function(z=f,grant=band) i25_collect_measurements(z$events,z$rules,grant)
  blocked <- function(x) x$researcher$status=="withheld" &&
    nrow(x$researcher$bands)==0L && nrow(x$researcher$estimates)==0L
  check("D8","No distribution permission",blocked(measure(grant=NULL)),"No estimates or band cells are returned.")
  m <- measure()
  x <- m$internal
  o <- x[x$period=="overall",]
  check("D7","Two weighting methods",nrow(x)==6L &&
    o$median[o$basis=="reading"]==40 && o$median[o$basis=="person_median"]==10 &&
    all(x$iqr==x$q3-x$q1) && all(o$n_converted==200),
    "The fictional reading median is 40 and the median of person medians is 10 after conversion.")
  check("D4","Annual overlap",sum(x$n[x$period!="overall" & x$basis=="person_median"])==120 &&
    o$n[o$basis=="person_median"]==100,
    "The two fictional years sum to 120 people while the combined period has 100.")
  check("D7","Screened estimates only",m$researcher$status=="screened_synthetic" &&
    identical(names(m$researcher$estimates),c("period","basis","unit","q1_band","median_band","q3_band","iqr_lower","iqr_upper")),
    "The pilot returns rank bands and IQR bounds, with no exact quartiles.")
  z <- f
  z$events$unit_version[1] <- "unknown"
  check("D6","Unknown unit version",blocked(measure(z)),"The entire measurement stream is ineligible.")
  z <- f
  z$events$result[1] <- "-999"
  check("D8","One exceptional contribution pattern",blocked(measure(z,i25_measurement_pilot_release("overall"))),
    "Requesting only the overall summary does not bypass joint screening.")
  for (v in c("5e0","500.01")) {
    Sys.setenv(DALYCARE_MIN_CELL_COUNT=v)
    check("D8",if(v=="5e0") "Malformed threshold" else "Stricter fractional minimum",
      hidden(public()) && blocked(measure()),"Both fictional collectors withhold their output.")
  }
  jsonlite::write_json(out,"../policy-review/rehearsal.json",pretty=TRUE,auto_unbox=TRUE)
  cat(length(out),"fictional policy checks passed\n")
})
