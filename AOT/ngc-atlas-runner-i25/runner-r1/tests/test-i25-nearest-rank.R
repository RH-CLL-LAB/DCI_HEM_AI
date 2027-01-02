# The screened rank spread can exclude the internal interpolated IQR.
source("R/i25_terminology.R", encoding = "UTF-8")
source("R/i25_measurements.R", encoding = "UTF-8")
local({
  old <- Sys.getenv("DALYCARE_MIN_CELL_COUNT", unset = NA_character_)
  on.exit(if (is.na(old)) Sys.unsetenv("DALYCARE_MIN_CELL_COUNT")
          else Sys.setenv(DALYCARE_MIN_CELL_COUNT = old))
  Sys.setenv(DALYCARE_MIN_CELL_COUNT = "5")
  f <- i25_measurement_fixture()
  grant <- i25_measurement_pilot_release("joint")
  check <- function(internal, visible) {
    # At p=.25, rank 5 is zero. Type 7 interpolates at 5.75 and gives 69.
    # B2 = [0,20), B4 = [50,+Inf). Only the rank spread has lower bound 30.
    stopifnot(nrow(internal) == 6L, all(internal$q1 == 69),
              all(internal$q3 == 92), all(internal$iqr == 23),
              identical(visible$status, "screened_synthetic"))
    q <- visible$estimates
    stopifnot(nrow(q) == 6L,
      identical(names(q), c("period", "basis", "unit", "q1_band", "median_band",
        "q3_band", "nearest_rank_iqr_lower", "nearest_rank_iqr_upper",
        "quantile_method", "denominator", "result_scope")),
      all(q$q1_band == "B2"), all(q$q3_band == "B4"),
      all(q$nearest_rank_iqr_lower == 30), all(is.na(q$nearest_rank_iqr_upper)),
      all(q$quantile_method == "nearest_rank_ceiling_np"),
      all(q$result_scope == "valid_uncensored"),
      identical(q$denominator, ifelse(q$basis == "reading",
        "valid_readings", "people_with_valid_readings")))
  }

  # Exercise the actual period and joint screen on a small, hand-computable
  # population. The full collector separately requires its own frozen census.
  year <- rep(c("2023", "2024"), each = 20)
  ids <- rep(sprintf("FICT-P%03d", 1:20), 2)
  values <- rep(c(rep(0, 5), rep(92, 15)), 2)
  scores <- .i25_score_measurements(values, f$rules,
    f$rules$conversions[rep(1L, length(values)), ])
  periods <- list(overall = seq_along(values), "2023" = which(year == "2023"),
                  "2024" = which(year == "2024"))
  parts <- lapply(names(periods), function(p)
    .i25_measurement_period(periods[[p]], p, ids, scores, f$rules, unique(ids)))
  check(do.call(rbind, lapply(parts, function(x) x$internal)),
        .i25_screen_measurements(parts, grant))

  # Repeat end to end using the full census, retaining 25% zero values in
  # every period on both bases, across both approved conversion rules.
  e <- f$events
  low <- e$person_id %in% sprintf("FICT-P%03d", c(1:10, 41:50, 81:85))
  e$result <- ifelse(e$unit == "FICT-U", ifelse(low, "0", "92"),
                     ifelse(low, "-10", "910"))
  result <- i25_collect_measurements(e, f$rules, grant)
  check(result$internal, result$researcher)

  # A bound is not a reading. The single-visit people with censored values
  # do not contribute a person median either, despite complete enrolment.
  e <- f$events
  e$result[c(1:5, 41:45)] <- "<10"
  result <- i25_collect_measurements(e, f$rules, grant)
  bands <- result$researcher$bands
  stopifnot(identical(result$researcher$status, "screened_synthetic"),
    all(result$internal$n_censored == c(10, 10, 5, 5, 5, 5)),
    !any(c("n_censored", "n_missing", "n_invalid") %in% names(bands)))
  for (period in c("overall", "2023", "2024")) {
    x <- bands[bands$period == period, ]
    stopifnot(sum(x$n[x$basis == "reading"]) == if (period == "overall") 270 else 135,
              sum(x$n[x$basis == "person_median"]) == if (period == "overall") 90 else 55)
  }
})
cat("PASS I25 nearest-rank bounds remain distinct from the type 7 IQR\n")
