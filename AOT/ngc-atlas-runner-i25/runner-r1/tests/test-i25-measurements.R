# Run from the runner root. No database or file input is needed.
source("tests/helper.R")
source("R/i25_terminology.R")
source("R/i25_measurements.R")
source("tests/i25-math-fixtures.R")

local({
  old_k <- Sys.getenv("DALYCARE_MIN_CELL_COUNT", unset = NA_character_)
  on.exit(if (is.na(old_k)) Sys.unsetenv("DALYCARE_MIN_CELL_COUNT")
          else Sys.setenv(DALYCARE_MIN_CELL_COUNT = old_k))
  Sys.setenv(DALYCARE_MIN_CELL_COUNT = "5")
  f <- i25_measurement_fixture()
  e <- f$events
  math <- function(events) i25_test_math(events,f$rules)
  joint <- i25_measurement_pilot_release("joint")
  collect <- function(events = e, rules = f$rules, release = joint)
    i25_collect_measurements(events, rules, release)
  withheld <- function(x) {
    expect_equal(x$researcher, list(status = "withheld", bands = data.frame(),
                                  estimates = data.frame()))
  }
  blocked <- function(x) {
    expect_false(identical(x$status, "complete"))
    expect_true(is.null(x$internal) && is.null(x$internal_bands))
    withheld(x)
  }

  pilot <- i25_measurement_pilot()
  csv <- tempfile(fileext=".csv")
  utils::write.csv(e,csv,row.names=FALSE,fileEncoding="UTF-8")
  roundtrip <- utils::read.csv(csv,stringsAsFactors=FALSE,colClasses="character",na.strings=NULL)
  expect_equal(collect(roundtrip),collect(e))
  typed <- e;typed$result <- as.numeric(e$result)
  expect_equal(collect(typed),collect(e))
  duplicate <- collect(rbind(e,e[1,]))
  expect_equal(duplicate$issues$ambiguous_event_rows,2L)
  unknown <- e; unknown$unit[1] <- "FICT-UNVERIFIED";unknown$method[2] <- "unapproved"
  expect_equal(collect(unknown)$issues$unverified_unit,1L)
  expect_equal(collect(unknown)$issues$incompatible_context,1L)
  streams <- list("FICT-S"=f,"FICT-U"=i25_measurement_fixture(FALSE))
  overlap <- i25_measurement_collection(streams,names(streams),joint)
  withheld(overlap[[1]]);withheld(overlap[[2]])
  streams[[2]] <- i25_measurement_fixture(FALSE,"disjoint")
  separate <- i25_measurement_collection(streams,c(names(streams),"FICT-MISSING"),joint)
  for(x in separate) withheld(x)
  separate <- i25_measurement_collection(streams,names(streams),joint)
  for(x in separate) expect_equal(x$researcher$status,"screened_synthetic")
  # One shared contributor is enough to block both independently eligible streams.
  # Shuffling the selected keys must not change which streams are withheld.
  streams[[2]]$events$person_id[1] <- e$person_id[1]
  overlap <- i25_measurement_collection(streams,rev(names(streams)),joint)
  blocked(overlap[["FICT-U"]])
  for(x in overlap) withheld(x)
  for(bad in list(list(events_backup=e,rules_expired=f$rules),
                  list(events=e,rules_expired=f$rules),
                  list(events_backup=e,rules=f$rules),
                  c(f,list(events=e)),c(f,list(rules=f$rules)),c(f,list(extra=TRUE)),1)) {
    ignored <- i25_measurement_collection(list("FICT-S"=bad),"FICT-S",joint)[[1]]
    expect_equal(ignored$status,"unverified")
    withheld(ignored)
  }
  expect_equal(i25_measurement_collection(list("FICT-S"=rev(f)),"FICT-S",joint)[[1]], collect())
  for(keys in list("", " ", matrix("FICT-S"), c("FICT-S","FICT-S"))) {
    ignored <- i25_measurement_collection(streams,keys,joint)
    expect_true(length(ignored)==1L && is.null(names(ignored)))
    withheld(ignored[[1]])
  }
  withheld(pilot)
  expect_equal(pilot$status, "complete")
  i <- pilot$internal
  expect_equal(i$period, rep(c("overall", "2023", "2024"), each = 2))
  expect_equal(i$basis, rep(c("reading", "person_median"), 3))
  expect_true(all(i$n == c(280, 100, 140, 60, 140, 60)))
  expect_true(all(i$n_people == c(100, 100, 60, 60, 60, 60)))
  expect_true(all(i$q1 == 10) && all(i$median == c(40, 10)))
  expect_true(all(i$q3 == c(40, 10, 40, 40, 40, 40)))
  expect_true(all(i$iqr == i$q3 - i$q1))
  expect_true(all(i$n_converted == c(200, 200, 100, 100, 100, 100)))
  expect_true(all(i$n_total == i$n_readings))
  expect_equal(i, collect(e[nrow(e):1, ])$internal)

  res <- collect()
  expect_equal(i25_measurement_pilot(joint), res)
  public <- res$researcher
  expect_equal(public$status, "screened_synthetic")
  expect_equal(nrow(public$estimates), 6L)
  expect_equal(nrow(public$bands), 24L)
  expect_equal(public$estimates$median_band, rep(c("B3", "B2"), 3))
  expect_true(all(public$estimates$nearest_rank_iqr_lower == 0))
  expect_true(all(public$estimates$nearest_rank_iqr_upper == c(50, 20, 50, 50, 50, 50)))
  expect_equal(names(public$bands), c("period", "basis", "unit", "band", "lower", "upper", "n"))
  expect_equal(names(public$estimates), c("period", "basis", "unit", "q1_band", "median_band",
                                       "q3_band","nearest_rank_iqr_lower","nearest_rank_iqr_upper",
                                       "quantile_method","denominator","result_scope"))
  expect_false(any(grepl("FICT-P|FICT-E|390|2024-", capture.output(dput(res)))))
  expect_equal(unique(i25_measurement_pilot(i25_measurement_pilot_release())$researcher$bands$period),
               "overall")
  expect_equal(unique(collect(release = i25_measurement_pilot_release("calendar_year"))$researcher$bands$period),
               c("2023", "2024"))

  # Every key and its provenance must agree, including the complete unit rule.
  for (key in setdiff(names(e), "result")) {
    bad <- e
    bad[[key]][1] <- NA_character_
    blocked(collect(bad))
    bad[[key]][1] <- "unreviewed"
    blocked(collect(bad))
  }
  for (key in names(f$rules)) {
    bad <- f$rules
    bad[[key]] <- NULL
    blocked(collect(rules = bad))
  }
  bad <- f$rules
  bad$conversions$scale[2] <- 100
  blocked(collect(rules = bad))
  bad <- f$rules
  bad$conversions <- rbind(bad$conversions, bad$conversions[1, ])
  blocked(collect(rules = bad))
  bad <- f$rules
  bad$person_key_reviewed <- FALSE
  blocked(collect(rules = bad))
  bad <- f$rules
  bad$time_zone <- "UTC"
  blocked(collect(rules = bad))
  blocked(collect(e[0, ]))
  blocked(collect(e[, -match("result", names(e))]))
  for(key in c("person_id","unit","result")) {
    bad <- e
    bad[[key]] <- I(cbind(e[[key]],e[[key]]))
    blocked(collect(bad))
    bad <- e
    bad[[key]] <- factor(e[[key]])
    blocked(collect(bad))
  }
  short <- unclass(e)
  short$result <- "10"
  blocked(collect(structure(short,class="data.frame")))
  blocked(collect(rbind(e, e[1, ])))
  bad <- e
  bad$event_id[2] <- e$event_id[1]
  blocked(collect(bad))
  bad <- e
  bad$person_id[2] <- e$person_id[1]
  bad$event_utc[2] <- e$event_utc[1]
  blocked(collect(bad))
  for (stamp in c("2022-12-31T22:59:59Z", "2024-12-31T23:00:00Z",
                  "2024-02-31T12:00:00Z", "2024-09-10", "2023-02-05T25:00:00Z")) {
    bad <- e
    bad$event_utc[1] <- stamp
    blocked(collect(bad))
  }
  moved <- e
  moved$event_utc[1] <- "2023-12-31T23:00:00Z"
  blocked(collect(moved))
  expect_true(all(math(moved)$internal$n == c(280, 100, 139, 59, 141, 61)))

  # Classification is independent of parsing failures and unit conversion.
  bad <- e
  bad$result[1:12] <- c(NA, "", "   ", "<2", ">=0.1", "-999", "token", "NaN", "1e999",
                        "1e-999", "0e1", "<typo")
  bad$result[81] <- "-999"
  scored <- collect(bad)
  first <- scored$internal[1, ]
  expect_true(first$n_missing == 3 && first$n_censored == 2 && first$n_sentinel == 2 &&
              first$n_invalid == 5 && first$n_readings == 268)
  withheld(scored)
  all_missing <- collect(transform(e, result = NA_character_))
  expect_true(all(is.na(all_missing$internal$median)) && all(all_missing$internal$n == 0))
  withheld(all_missing)
  signed <- e[1:2, ]
  signed$result <- c("-10", "-4")
  blocked(collect(signed))
  expect_true(math(signed)$internal$median[1] == -7)
  converted_signed <- e[81:83, ]
  converted_signed$result <- c("-110", "-999.00", "-9.99E2")
  converted_score <- math(converted_signed)
  expect_true(all(converted_score$internal$median == -10) &&
              all(converted_score$internal$n_sentinel == 2))
  tail_case <- e
  tail_case$result <- ifelse(tail_case$unit == "FICT-U", "-10", "490")
  tails <- collect(tail_case)
  expect_equal(tails$researcher$status, "screened_synthetic")
  expect_true(all(is.na(tails$researcher$estimates$nearest_rank_iqr_upper)))
  expect_true(all(tails$researcher$estimates$nearest_rank_iqr_lower == c(50, 0, 50, 50, 50, 50)))
  numeric_case <- e[1:8, ]
  numeric_case$result <- c(-999, -2.05, 0, 20, Inf, NaN, NA_real_, 50)
  numeric_score <- math(numeric_case)
  expect_true(numeric_score$internal$n_readings[1] == 4 &&
              numeric_score$internal$n_sentinel[1] == 1 &&
              numeric_score$internal$n_missing[1] == 1 &&
              numeric_score$internal$n_invalid[1] == 2)
  expect_true(all(numeric_score$internal_bands$n[1:4] == 1))
  boundary <- e[1:2,]
  boundary$person_id <- boundary$person_id[1]
  boundary$event_utc[2] <- "2023-02-02T12:00:00Z"
  for(lower in c("19.999999999999996","49.99999999999999")) {
    upper <- if (startsWith(lower,"19")) 20 else 50
    boundary$result <- c(lower,as.character(upper))
    result <- math(boundary)
    expect_true(all(result$internal$median == upper))
    selected <- subset(result$internal_bands,basis=="person_median" & n>0)
    expect_true(nrow(selected)==2 && all(selected$lower==upper))
  }
  width <- e[1:3,]
  width$result <- paste0("-",strrep("0",c(124,125,130)),"999")
  width$result[1] <- paste0(" ",width$result[1]," ")
  result <- math(width)
  expect_true(all(result$internal$n_invalid==2) && all(result$internal$n_sentinel==1))
  # Native input has no lexical byte limit. Console formatting cannot alter counts.
  local({
    old <- options(scipen=999)
    on.exit(options(old))
    typed <- width
    typed$result <- c(1e-200,1e200,-999)
    out <- math(typed)$internal
    expect_true(nrow(out)==4 && all(out$n_readings==2) && all(out$n_sentinel==1))
  })
  # Q1 and Q3 can be finite while Q3 - Q1 overflows. Do not silently
  # substitute an open-ended researcher bound for this arithmetic error.
  extreme <- e
  extreme$unit <- "FICT-U"
  extreme$result <- rep(c("-1e308","1e308"),length.out=nrow(e))
  blocked(collect(extreme))
  extreme$result <- as.numeric(extreme$result)
  blocked(collect(extreme))
  extreme$result <- extreme$result / 10
  expect_true(isTRUE(collect(extreme)$internal$iqr[1] == 2e307))
  nonnegative <- i25_measurement_fixture(signed = FALSE)
  nonnegative$events$result[1] <- "-10"
  expect_true(collect(nonnegative$events, nonnegative$rules)$internal$n_invalid[1] == 1)

  # Mixed raw units for one person must be converted before the median.
  mix <- e[c(1, 81, 82), ]
  mix$person_id <- rep(e$person_id[1], 3)
  mix$event_utc <- sprintf("2023-04-%02dT10:00:00Z", 1:3)
  mix$result <- c("30", "90", "390")
  mixed <- math(mix)
  expect_true(all(mixed$internal$median == 30) && mixed$internal$iqr[1] == 15)
  blocked(collect(mix))
  mix$result[1] <- "10"
  mix$event_utc[3] <- "2024-04-03T10:00:00Z"
  # Pooled person median is 10. Averaging the two yearly medians gives 25.
  by_year <- math(mix)$internal
  expect_true(all(by_year$median[by_year$basis == "person_median"] == c(10, 10, 40)))

  # Support checks include positive cells, complements and joint signatures.
  withheld(collect(e[1:19, ]))
  withheld(collect(transform(e, result = ifelse(unit == e$unit[1], "40", "390"))))
  tiny <- e
  tiny$result[1:4] <- "60"
  withheld(collect(tiny))
  tiny <- e
  # Every marginal cell is large. Only four people changed their profile.
  # Four people change their conversion profile without changing any band.
  tiny$unit[1:4] <- "FICT-V"
  tiny$result[1:4] <- "90"
  joint_small <- collect(tiny)
  expect_equal(joint_small$status, "complete")
  expect_true(all(joint_small$internal_bands$n == 0 | joint_small$internal_bands$n >= 5))
  withheld(joint_small)
  withheld(collect(release = TRUE))
  withheld(collect(release = as.data.frame(joint)))
  withheld(collect(release = i25_measurement_pilot_release(matrix("joint"))))
  withheld(collect(release = i25_measurement_pilot_release("joint",matrix(5))))
  withheld(collect(release = c(joint, extra = TRUE)))
  withheld(collect(release = i25_measurement_pilot_release("joint", min_cell_count = 21)))
  Sys.setenv(DALYCARE_MIN_CELL_COUNT = "20")
  expect_equal(collect()$researcher$status,"screened_synthetic")
  for(floor in c("21","20.5","bad","0x05","5e0"," 5","0")) {
    Sys.setenv(DALYCARE_MIN_CELL_COUNT = floor)
    withheld(collect())
  }
})

# Independent reference calculation with SQLite window functions, using
# only an in-memory SQL-generated fixture. No event rows cross the boundary.
local({
  python <- unname(Sys.which(c("python", "python3")))
  python <- python[nzchar(python)]
  if (!length(python)) {
    message("Optional SQLite comparison skipped because Python was not found.")
    return(invisible(NULL))
  }
  reference <- r"---(
import sqlite3
db = sqlite3.connect(':memory:')
for result in db.execute("""
WITH RECURSIVE seq(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM seq WHERE i<280),
events AS (
  SELECT CASE WHEN i<=80 THEN i ELSE 81+(i-81)/10 END AS who,
         CASE WHEN i<=40 OR (i>80 AND (i-81)%10<5) THEN '2023' ELSE '2024' END AS yr,
         CASE WHEN i<=80 THEN 10.0 ELSE 390.0 * 0.1 + 1.0 END AS x
  FROM seq
), readings AS (
  SELECT 'overall' AS period, who, x FROM events
  UNION ALL SELECT yr, who, x FROM events
), visits AS (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY period,who ORDER BY x) AS pos,
            COUNT(*) OVER (PARTITION BY period,who) AS n
  FROM readings
), observations AS (
  SELECT period, 'reading' AS basis, x FROM readings
  UNION ALL
  SELECT period, 'person_median', AVG(x)
  FROM visits WHERE pos IN ((n+1)/2, (n+2)/2) GROUP BY period,who
), ranked AS (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY period,basis ORDER BY x)-1 AS pos,
            COUNT(*) OVER (PARTITION BY period,basis) AS n
  FROM observations
), probabilities(p) AS (VALUES (0.25), (0.5), (0.75)),
stats AS (
  SELECT period,basis,n,p,
         SUM(x * MAX(0, 1-ABS(pos-(n-1)*p))) AS q,
         SUM(x >= 0 AND x < 20) AS b2, SUM(x >= 20 AND x < 50) AS b3
  FROM ranked CROSS JOIN probabilities GROUP BY period,basis,n,p
)
SELECT period,basis,n,MIN(q),MAX(CASE WHEN p=0.5 THEN q END),MAX(q),MAX(q)-MIN(q),b2,b3
FROM stats GROUP BY period,basis,n,b2,b3
ORDER BY period!='overall',period,basis!='reading'
"""):
    print(*result, sep=',')
db.close()
)---"
  result <- system2(python[1], c("-I", "-"), input = reference, stdout = TRUE)
  expect_true(is.null(attr(result, "status")))
  pilot <- i25_measurement_pilot()
  expected <- pilot$internal[c("period", "basis", "n", "q1", "median", "q3", "iqr")]
  expected$b2 <- with(pilot$internal_bands, n[band == "B2"])
  expected$b3 <- with(pilot$internal_bands, n[band == "B3"])
  actual <- utils::read.csv(text = result, header = FALSE, col.names = names(expected))
  expect_true(isTRUE(all.equal(expected, actual)))
  message("Independent fictional SQLite and R aggregates agree.")
})
message("I25 measurement checks passed.")
