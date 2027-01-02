# Run only through validate.mjs from sql-validation. All inputs are fictional.
options(warn=2, digits=17, scipen=999)
Sys.setenv(DALYCARE_MIN_CELL_COUNT="5")
emit <- function(section, rows) {
  stopifnot(is.data.frame(rows), nrow(rows)>0,
    !any(c("person_id","record_id","event_id","event_utc","result") %in% names(rows)))
  cat("@", section, "\n", sep="")
  write.table(rows, file="", row.names=FALSE, quote=FALSE, sep="\t", na="NULL")
}

# Use the runner's own authority, revision and complete fictional dictionary.
code <- new.env(parent=globalenv())
for (module in c("i25_terminology","i25_review_fixture","i25_codes"))
  source(paste0("../runner-r1/R/",module,".R"),local=code,encoding="UTF-8")
reference <- code$i25_fictional_review()$ref
stopifnot(identical(reference$revision,code$i25_pilot_authority()$revision))
cases <- c("base","second","residual")
counts <- coverage <- list()
for (case in cases) {
  f <- code$i25_code_fixture(case=="second")
  if (case=="residual")
    f$rows$analysiscode[1:6] <- c(NA," ","F02000|F03000","not-code","F99999"," F02000 ")
  res <- code$i25_collect_codes(f$rows,f$rule,reference,code$i25_code_release())
  stopifnot(identical(res$status,"complete"))
  expected <- if (case=="residual") "withheld" else "screened_synthetic"
  stopifnot(identical(res$researcher$status,expected))
  x <- if (case=="residual") res$internal else res$researcher
  cols <- c("records","people","record_denominator","person_denominator")
  counts[[case]] <- rbind(
    data.frame(scenario=case, item=x$inventory$code, x$inventory[cols]),
    data.frame(scenario=case, item="pair", x$combined[cols]))
  coverage[[case]] <- data.frame(scenario=case,x$coverage[c("category",cols,
    "distinct_codes","distinct_denominator","well_formed_records")])
}
emit("code_counts",do.call(rbind,counts))
emit("coverage",do.call(rbind,coverage))

# Use the census-checked collector for snapshot cases. Small arithmetic
# probes use the private math primitives only and never go to the reader.
# No event-level values are shared with the SQL process.
m <- new.env(parent=baseenv())
sys.source("../runner-r1/R/i25_terminology.R",envir=m)
sys.source("../runner-r1/R/i25_measurements.R",envir=m)
sys.source("../runner-r1/tests/i25-math-fixtures.R",envir=m)
f <- m$i25_measurement_fixture()
e <- f$events
scores <- bands <- checks <- list()
run <- function(id, events, rules=f$rules) {
  if(id %in% c("pilot","missing_year","changed_id","shifted_period","changed_owner")) {
    res <- m$i25_collect_measurements(events,rules)
    stopifnot(identical(res$researcher$status,"withheld"))
  } else {
    res <- m$i25_test_math(events,rules)
    stopifnot(is.null(res$researcher))
    # SQL "complete" denotes successful arithmetic on the test case only.
    if(identical(res$status,"arithmetic_only")) res$status <- "complete"
  }
  checks[[id]] <<- data.frame(scenario=id,status=res$status)
  if (identical(res$status,"complete")) {
    scores[[id]] <<- data.frame(scenario=id,res$internal)
    bands[[id]] <<- data.frame(scenario=id,res$internal_bands[c("period","basis","band","n","n_people")])
  } else stopifnot(identical(res$status,"ineligible"), is.null(res$internal), is.null(res$internal_bands))
}
run("pilot",e)
x <- e
x$event_utc[1] <- "2023-12-31T23:00:00Z"
run("boundary",x)
x <- e[1:2,]
x$result <- c("-10","-4")
run("signed",x)
x <- e[81:83,]
x$result <- c("-110","-999.00","-9.99E2")
run("affine",x)
x <- e[c(1,81,82),]
x$person_id <- x$person_id[1]
x$event_utc <- sprintf("2023-04-%02dT10:00:00Z",1:3)
x$result <- c("30","90","390")
run("mixed",x)
x$result[1] <- "10"
x$event_utc[3] <- "2024-04-03T10:00:00Z"
run("pooled",x)
x <- e[1:4,]
x$result <- c("1","3","7","9")
run("fractional",x)
x <- e[1:12,]
x$result <- c(NA," ","<2",">=0.1","-999.00","-9.99E2","token","50","0e1","-10","<typo","20")
run("exclusions",x)
x <- m$i25_measurement_fixture(FALSE)
y <- x$events[1:3,]
y$result <- c("-10","0","25")
run("unsigned",y,x$rules)
x <- e[1:4,]
x$result <- NA_character_
run("empty_valid",x)

# Four people with different numbers of readings and multiple non-identical
# readings per person. This exercises interpolation on the person medians too.
x <- e[1:9,]
x$person_id <- sprintf("FICT-P%03d",c(1,1,1,2,2,3,4,4,4))
x$event_utc <- sprintf("2023-03-%02dT12:00:00Z",1:9)
x$unit <- c("FICT-U","FICT-V","FICT-U","FICT-V","FICT-U","FICT-U","FICT-V","FICT-U","FICT-V")
x$result <- c("-8","90","0","40","9","16","190","10","590")
run("uneven",x)

x <- e[1:2,]
x$unit[2] <- "FICT-UNVERIFIED"
run("unknown_unit",x)
x <- e[1:2,]
x$unit_version[2] <- "v2"
run("wrong_version",x)
x <- e[1:2,]
x$event_utc[2] <- "2024-12-31T23:00:00Z"
run("outside",x)
x <- e[1:2,]
x$event_id[2] <- x$event_id[1]
run("duplicate_event",x)
x <- e[1:2,]
x$person_id[2] <- x$person_id[1]
run("duplicate_visit",x)
rules <- f$rules
rules$conversions$reviewed[2] <- FALSE
run("unreviewed",e[c(1,81),],rules)
emit("checks",do.call(rbind,checks))
emit("scores",do.call(rbind,scores))
emit("bands",do.call(rbind,bands))
