# Offline fictional pilot. The only recognised contracts are defined here.
# No external connection, configuration, file, or source loader is accepted.
.i25_measurement_rules <- function(signed,cohort="shared") {
  list(
    contract = "fictional-measurement-v2", cohort=cohort,
    stream = c(source = "FICT-SOURCE", code = if (signed) "FICT-S" else "FICT-U",
               descriptor = if (signed) "Fictional difference" else "Fictional quantity",
               specimen = "FICT-SAMPLE", method = "FICT-METHOD", context = "FICT-BASE",
               context_version = "v1"),
    person_key = "person_id", person_key_reviewed = TRUE, event_key = "event_id",
    result_column = "result", time_column = "event_utc", time_zone = "Europe/Copenhagen",
    allow_negative = signed, sentinel_values = -999, unit = "FICT-U",
    edges = c(-Inf, 0, 20, 50, Inf),
    conversions = data.frame(
      unit = c("FICT-U", "FICT-V"), unit_version = "v1",
      rule = c("FICT-IDENTITY", "FICT-AFFINE"), reviewed = TRUE,
      valid_from = "2023-01-01", valid_to = "2024-12-31",
      scale = c(1, 0.1), offset = c(0, 1), stringsAsFactors = FALSE
    )
  )
}

i25_measurement_fixture <- function(signed = TRUE,cohort="shared") {
  stopifnot(identical(cohort,"shared") || (identical(signed,FALSE) && identical(cohort,"disjoint")))
  rules <- .i25_measurement_rules(signed,cohort)
  ids <- c(1:80, rep(81:100, each = 10))
  visits <- c(rep(1L, 80), rep(1:10, 20))
  year <- ifelse(ids <= 40 | (ids > 80 & visits <= 5), "2023", "2024")
  events <- data.frame(
    as.list(rules$stream), person_id = sprintf("FICT-P%03d", ids+if(cohort=="disjoint")300L else 0L),
    event_id = sprintf("FICT-E%04d", seq_along(ids)),
    event_utc = sprintf("%s-02-%02dT12:00:00Z", year, visits),
    unit = ifelse(ids <= 80, "FICT-U", "FICT-V"), unit_version = "v1",
    result = ifelse(ids <= 80, "10", "390"), stringsAsFactors = FALSE
  )
  list(events = events, rules = rules)
}

i25_measurement_pilot_release <- function(periods = "overall", min_cell_count = 5L) {
  list(contract = "fictional-bands-v2", periods = periods, min_cell_count = min_cell_count,
       presence=TRUE, joint=TRUE, bands=TRUE, reading=TRUE, person_median=TRUE,
       allow_overall=TRUE, allow_calendar_year=TRUE,
       reading_denominator=TRUE, person_denominator=TRUE, rank_estimates=TRUE)
}

i25_measurement_pilot <- function(release = NULL) {
  fixture <- i25_measurement_fixture()
  i25_collect_measurements(fixture$events, fixture$rules, release)
}

.i25_withheld_measurements <- function() {
  list(status = "withheld", bands = data.frame(), estimates = data.frame())
}

.i25_measurement_known <- function(rules) {
  identical(rules,.i25_measurement_rules(TRUE)) ||
    identical(rules,.i25_measurement_rules(FALSE)) ||
    identical(rules,.i25_measurement_rules(FALSE,"disjoint"))
}

# Frozen fictional snapshot independent of the submitted rows. The primary
# roster has 80 single events followed by 20 people with ten visits each.
# Expected periods come from controls, never from observed coverage.
.i25_measurement_census <- function(events,rules,year) {
  controls <- c("2023"=140L,"2024"=140L)
  if(nrow(events)!=sum(controls)) return(FALSE)
  n <- match(events[["event_id"]],sprintf("FICT-E%04d",seq_len(sum(controls))))
  if(anyNA(n) || anyDuplicated(n)) return(FALSE)
  visit <- ifelse(n<=80L,1L,(n-81L)%%10L+1L)
  person <- ifelse(n<=80L,n,81L+(n-81L)%/%10L)
  if(identical(rules$cohort,"disjoint")) person <- person+300L
  expected <- ifelse(n<=40L | (n>80L & visit<=5L),"2023","2024")
  identical(unname(events[["person_id"]]),sprintf("FICT-P%03d",person)) &&
    identical(unname(events[["event_utc"]]),sprintf("%s-02-%02dT12:00:00Z",expected,visit)) &&
    identical(unname(year),expected) &&
    identical(tabulate(match(year,names(controls)),nbins=length(controls)),unname(controls)) &&
    length(unique(person))==100L &&
    all(vapply(names(controls),function(yr) length(unique(person[year==yr]))==60L,logical(1)))
}

# Require canonical UTC seconds, then compute local date once for both
# rule validity and calendar grouping. Never use the machine time zone.
.i25_measurement_binding <- function(events, rules) {
  if (!.i25_measurement_known(rules)) return(NULL)
  keys <- c(names(rules$stream), rules$person_key, rules$event_key, rules$time_column,
            "unit", "unit_version", rules$result_column)
  if (!identical(class(events), "data.frame") || !nrow(events) ||
      anyDuplicated(names(events)) || !setequal(names(events), keys)) return(NULL)
  # Every approved column is a plain vector. A multi-valued column or a
  # recycled short vector would change both the unit binding and the counts.
  if (!all(vapply(events, function(x) !is.object(x) && is.null(dim(x)) &&
                  length(x) == nrow(events), logical(1)))) return(NULL)
  metadata <- events[setdiff(keys, rules$result_column)]
  if (!all(vapply(metadata, function(x) is.character(x) &&
                  !anyNA(x) && all(nzchar(x)), logical(1)))) return(NULL)
  for (key in names(rules$stream))
    if (any(events[[key]] != rules$stream[[key]])) return(NULL)
  if (!all(grepl("^FICT-P[0-9]{3}$", events$person_id)) ||
      !all(grepl("^FICT-E[0-9]{4}$", events$event_id)) ||
      anyDuplicated(events$event_id) ||
      anyDuplicated(events[c("person_id", "event_utc")])) return(NULL)
  result <- events[[rules$result_column]]
  if (!(is.character(result) || is.numeric(result))) return(NULL)

  fmt <- "%Y-%m-%dT%H:%M:%SZ"
  if (!(rules$time_zone %in% OlsonNames())) return(NULL)
  time <- as.POSIXct(events$event_utc, format = fmt, tz = "UTC")
  if (anyNA(time) || !all(format(time, fmt, tz = "UTC") == events$event_utc)) return(NULL)
  date <- format(time, "%Y-%m-%d", tz = rules$time_zone)
  binding <- integer(nrow(events))
  for (j in seq_len(nrow(rules$conversions))) {
    rule <- rules$conversions[j, ]
    hit <- rule$reviewed & events$unit == rule$unit & events$unit_version == rule$unit_version &
      date >= rule$valid_from & date <= rule$valid_to
    if (anyNA(hit) || any(hit & binding != 0L)) return(NULL)
    binding[hit] <- j
  }
  if (any(binding == 0L)) return(NULL)
  list(year = substr(date, 1, 4), conversion = rules$conversions[binding, ])
}

.i25_score_measurements <- function(result, rules, conversion) {
  if (is.numeric(result)) {
    # Native numbers must not depend on session display options such as scipen.
    raw <- result
    missing <- is.na(raw) & !is.nan(raw)
    censored <- rep(FALSE, length(raw))
    numeric_token <- is.finite(raw)
    zero <- raw == 0
  } else {
    tokens <- trimws(result)
    missing <- is.na(tokens) | tokens == ""
    # Beyond the contract's byte limit, even a sentinel spelling is invalid.
    tokens[!missing & nchar(tokens, type = "bytes") > 128L] <- NA_character_
    censored <- grepl("^(<=|>=|<|>)", tokens)
    number <- sub("^(<=|>=|<|>)[ ]*", "", tokens)
    numeric_token <- grepl("^[+-]?([0-9]+([.][0-9]*)?|[.][0-9]+)([Ee][+-]?[0-9]{1,3})?$", number)
    raw <- suppressWarnings(as.numeric(number))
    mantissa <- sub("[eE].*$", "", number)
    # Reject nonzero tokens which underflowed during parsing or conversion.
    zero <- raw == 0 & !grepl("[1-9]", mantissa)
  }
  # The reviewed sentinel is a stored number, including equivalent decimal
  # representations. A bound on a number is a separate observation state.
  sentinel <- !censored & numeric_token & raw %in% rules$sentinel_values
  scaled <- raw * conversion$scale
  value <- scaled + conversion$offset
  valid <- !missing & !sentinel & numeric_token &
    is.finite(raw) & is.finite(value) &
    (zero | (abs(raw) >= .Machine$double.xmin & abs(scaled) >= .Machine$double.xmin)) &
    (rules$allow_negative | (raw >= 0 & value >= 0))
  state <- rep("invalid", length(result))
  state[missing] <- "missing"
  state[sentinel] <- "sentinel"
  state[valid & censored] <- "censored"
  state[valid & !censored] <- "valid"
  value[state != "valid"] <- NA_real_
  list(value = value, state = state, converted = state == "valid" &
         (conversion$scale != 1 | conversion$offset != 0))
}

.i25_measurement_period <- function(rows, period, id, score, rules, people) {
  state <- score$state[rows]
  valid <- rows[state == "valid"]
  x <- score$value[valid]
  who <- id[valid]
  # Recompute person medians from converted readings separately in each
  # period. In particular, never combine annual medians to obtain the total.
  persons <- split(x, who)
  medians <- vapply(persons, stats::median, numeric(1), USE.NAMES = FALSE)
  counts <- list(
    n_total = length(rows), n_readings = length(x), n_people = length(medians),
    n_missing = sum(state == "missing"), n_censored = sum(state == "censored"),
    n_sentinel = sum(state == "sentinel"), n_invalid = sum(state == "invalid"),
    n_converted = sum(score$converted[rows])
  )
  membership <- function(ids, labels, levels) {
    unname(as.matrix(table(factor(ids, levels = people), factor(labels, levels = levels))))
  }
  exclusions <- membership(id[rows], state, c("missing", "censored", "sentinel", "invalid"))
  bands <- seq_len(length(rules$edges) - 1L)
  summarize <- function(basis, values, contributors) {
    q <- stats::quantile(values, c(.25, .5, .75), type = 7L, names = FALSE)
    iqr <- q[3] - q[1]
    # Finite input does not imply a representable width. Never conflate
    # numeric overflow with an intentionally unbounded disclosure interval.
    if (length(values) && !all(is.finite(c(q, iqr))))
      stop("Measurement summary outside the representable range.")
    exact <- data.frame(period, basis, n = length(values), counts,
                        q1 = q[1], median = q[2], q3 = q[3], iqr = iqr)
    index <- findInterval(values, rules$edges)
    members <- membership(contributors, index, bands)
    grouped <- data.frame(period, basis, unit = rules$unit, band = paste0("B", bands),
                          lower = rules$edges[bands], upper = rules$edges[bands + 1L],
                          n = as.integer(colSums(members)),
                          n_people = as.integer(colSums(members > 0)))
    list(exact = exact, bands = grouped, members = members,index=index)
  }
  reading <- summarize("reading", x, who)
  person <- summarize("person_median", medians, names(persons))
  # Include joint conversion-by-band contributions. Equal converted values
  # can otherwise mask a unique contributor.
  converted <- score$converted[valid]
  conversions <- membership(who[converted],reading$index[converted],bands)
  list(internal = rbind(reading$exact, person$exact),
       bands = rbind(reading$bands, person$bands),
       profiles = cbind(exclusions, reading$members, person$members,conversions))
}

.i25_measurement_k <- function(release) {
  if (typeof(release) != "list" || !identical(names(attributes(release)),"names") ||
      !identical(names(release), names(i25_measurement_pilot_release())) ||
      !identical(release$contract, "fictional-bands-v2") ||
      !is.null(attributes(release$periods)) || !is.null(attributes(release$min_cell_count)) ||
      !is.character(release$periods) || is.object(release$periods) ||
      !is.null(dim(release$periods)) || length(release$periods) != 1L ||
      !release$periods %in% c("overall", "calendar_year", "joint")) return(Inf)
  # Band sums reveal denominators, even when no total column is shown.
  # Selection affects presentation only. Annual cells also recover the
  # overall reading distribution. Always require the whole period family.
  grants <- setdiff(names(release),c("contract","periods","min_cell_count"))
  if(!all(vapply(release[grants],identical,logical(1),TRUE))) return(Inf)
  # Standalone users may source just this module from the runner root.
  if (!exists(".i25_threshold_k",mode="function"))
    sys.source("R/i25_terminology.R",envir=environment())
  .i25_threshold_k(release$min_cell_count)
}

# Researcher estimates come only from the released counts, following the
# registry convention of the band at rank ceiling(p*n). Infinite edges
# are represented by NA on the appropriate side of the interval.
.i25_measurement_estimates <- function(bands) {
  ranks <- ceiling(sum(bands$n) * c(.25, .5, .75))
  indexes <- vapply(ranks, function(rank) which(cumsum(bands$n) >= rank)[1], integer(1))
  q <- bands[indexes, ]
  width <- q$upper[3] - q$lower[1]
  # Interpolation can cross a band boundary. These bounds describe only
  # the nearest-rank spread, never the internal type 7 IQR.
  denominator <- switch(as.character(bands$basis[1]),
                        person_median = "people_with_valid_readings",
                        reading = "valid_readings", stop("Unknown measurement basis"))
  data.frame(bands[1, c("period", "basis", "unit")],
             q1_band = q$band[1], median_band = q$band[2], q3_band = q$band[3],
             nearest_rank_iqr_lower = max(0, q$lower[3] - q$upper[1]),
             nearest_rank_iqr_upper = if (is.finite(width)) width else NA_real_,
             quantile_method = "nearest_rank_ceiling_np", denominator = denominator,
             result_scope = "valid_uncensored")
}

.i25_screen_measurements <- function(parts, release) {
  withheld <- .i25_withheld_measurements()
  k <- .i25_measurement_k(release)
  if (!is.finite(k)) return(withheld)
  # Screen the union even for a request for just one slice. Individuals
  # with the same profile contribute identically to every count. Thus
  # every non-empty cell, complement and intersection has >= k people.
  profiles <- do.call(cbind, lapply(parts, function(x) x$profiles))
  signatures <- apply(profiles, 1L, paste, collapse = ":")
  if (any(table(signatures) < k)) return(withheld)
  safe <- function(n) all(n == 0 | n >= k)
  output <- list()
  for (part in parts) {
    for (basis in c("reading", "person_median")) {
      totals <- part$internal[part$internal$basis == basis, ]
      b <- part$bands[part$bands$basis == basis, ]
      if (totals$n_people < max(k, 20) || sum(b$n > 0) < 2 ||
          !safe(c(b$n, totals$n - b$n, b$n_people, totals$n_people - b$n_people)))
        return(withheld)
      selected <- switch(release$periods, joint = TRUE, overall = totals$period == "overall",
                         calendar_year = totals$period != "overall")
      if (selected) output[[length(output) + 1L]] <- b[, c("period", "basis", "unit",
                                                           "band", "lower", "upper", "n")]
    }
  }
  estimates <- do.call(rbind, lapply(output, .i25_measurement_estimates))
  bands <- do.call(rbind, output)
  bands$lower[!is.finite(bands$lower)] <- NA_real_
  bands$upper[!is.finite(bands$upper)] <- NA_real_
  rownames(bands) <- rownames(estimates) <- NULL
  list(status = "screened_synthetic", bands = bands, estimates = estimates)
}

# Count validation failures privately. A duplicate includes every member of
# an ambiguous event set, not just the later rows in source order. The unit
# and context checks are independent and their counts must not be added.
.i25_measurement_issues <- function(events, rules) {
  if(!.i25_measurement_known(rules) || !is.data.frame(events) ||
      anyDuplicated(names(events)) || !nrow(events) ||
      !all(c(names(rules$stream),"person_id","event_id","event_utc","unit","unit_version") %in% names(events)))
    return(NULL)
  dup <- function(x) duplicated(x) | duplicated(x,fromLast=TRUE)
  conflicts <- dup(events$event_id) | dup(events[c("person_id","event_utc")])
  comparable <- rep(TRUE,nrow(events))
  for(k in names(rules$stream)) comparable <- comparable & events[[k]] %in% rules$stream[[k]]
  fmt <- "%Y-%m-%dT%H:%M:%SZ"
  time <- as.POSIXct(events$event_utc,format=fmt,tz="UTC")
  valid_time <- !is.na(time) & format(time,fmt,tz="UTC")==events$event_utc
  day <- format(time,"%Y-%m-%d",tz=rules$time_zone)
  accepted <- integer(nrow(events))
  for(j in seq_len(nrow(rules$conversions))) {
    rule <- rules$conversions[j,]
    match <- rule$reviewed & valid_time & events$unit %in% rule$unit &
             events$unit_version %in% rule$unit_version & day>=rule$valid_from & day<=rule$valid_to
    accepted <- accepted+as.integer(match)
  }
  list(ambiguous_event_rows=sum(conflicts),incompatible_context=sum(!comparable),
       invalid_time=sum(!valid_time),unverified_unit=sum(valid_time & accepted!=1L))
}

i25_collect_measurements <- function(events, rules, release = NULL) {
  blocked <- list(status = "ineligible", internal = NULL, internal_bands = NULL,
                  researcher = .i25_withheld_measurements())
  tryCatch({
    if(!is.null(release) && !is.finite(.i25_measurement_k(release))) return(blocked)
    binding <- .i25_measurement_binding(events, rules)
    if (is.null(binding)) {
      blocked$issues <- .i25_measurement_issues(events,rules)
      return(blocked)
    }
    if(!.i25_measurement_census(events,rules,binding$year)) return(blocked)
    score <- .i25_score_measurements(events[[rules$result_column]], rules, binding$conversion)
    id <- events[[rules$person_key]]
    people <- unique(id)
    rows <- seq_along(id)
    periods <- c(list(overall = rows), split(rows, factor(binding$year,levels=c("2023","2024"))))
    parts <- lapply(names(periods), function(period)
      .i25_measurement_period(periods[[period]], period, id, score, rules, people))
    internal <- do.call(rbind, lapply(parts, function(p) p$internal))
    internal_bands <- do.call(rbind, lapply(parts, function(p) p$bands))
    if(!all(internal$n_total==rowSums(internal[c("n_readings","n_missing","n_censored","n_sentinel","n_invalid")])) ||
       !all(internal$n_total==rep(c(280,140,140),each=2))) return(blocked)
    list(status = "complete", internal = internal, internal_bands = internal_bands,
         researcher = .i25_screen_measurements(parts, release))
  }, warning = function(w) blocked, error = function(e) blocked, message=function(m) blocked)
}

# Apply the same closed validation to each selected synthetic stream.
# A release policy for one stream does not authorize comparison with an
# overlapping cohort in another stream. Keep those joint outputs withheld.
i25_measurement_collection <- function(streams,selected,release=NULL) {
  withheld <- list(status="unverified",researcher=.i25_withheld_measurements())
  denied <- list(withheld)
  reject <- function(e) denied
  tryCatch({
    if(!is.character(selected) || !is.null(attributes(selected)) || !length(selected) ||
       anyNA(selected) || anyDuplicated(selected) ||
       !all(selected %in% c("FICT-S","FICT-U"))) return(denied)
    denied <- setNames(rep(list(withheld),length(selected)),selected)
    if (!is.null(release) && !is.finite(.i25_measurement_k(release))) return(denied)
    if (typeof(streams)!="list" || !identical(names(attributes(streams)),"names") ||
        anyDuplicated(names(streams)) || !setequal(names(streams),selected)) return(denied)
    .i25_link_measurements(streams,selected,release)
  },error=reject,warning=reject,message=reject)
}

.i25_link_measurements <- function(streams,selected,release) {
  seen <- list()
  results <- setNames(vector("list",length(selected)),selected)
  for(k in selected) {
    fixture <- streams[[k,exact=TRUE]]
    # Never let R's partial matching select an expired rule or backup events.
    if(!k %in% c("FICT-S","FICT-U") || typeof(fixture)!="list" ||
       !identical(names(attributes(fixture)),"names") || anyDuplicated(names(fixture)) ||
       !setequal(names(fixture), c("events","rules")) ||
       !.i25_measurement_known(fixture[["rules"]]) ||
       !identical(fixture[["rules"]]$stream[["code"]],k)) {
      results[[k]] <- list(status="unverified",researcher=.i25_withheld_measurements())
      next
    }
    events <- fixture[["events"]]
    results[[k]] <- i25_collect_measurements(events,fixture[["rules"]],release)
    if(results[[k]]$status=="complete") seen[[k]] <- unique(events[["person_id"]])
  }
  # Unknown linkage on a selected stream makes a joint release unsafe.
  # A denial, unverified member or overlap holds the whole selected family.
  allowed <- length(seen)==length(selected) && !anyDuplicated(unlist(seen,use.names=FALSE)) &&
    all(vapply(results,function(x)identical(x$researcher$status,"screened_synthetic"),logical(1)))
  if(!allowed) for(k in selected) results[[k]]$researcher <- .i25_withheld_measurements()
  results
}
