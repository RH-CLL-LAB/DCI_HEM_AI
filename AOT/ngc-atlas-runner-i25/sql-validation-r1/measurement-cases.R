# Reuse the official fictional baseline and its actual R collector. Retain
# its internal tables in this process and emit a fixed aggregate schema only.
control <- new.env()
invisible(capture.output(sys.source("runner-fixtures.R", envir=control)))
run <- control$run
f <- control$m$i25_measurement_fixture()
e <- f$events
token_case <- function(id, values, unsigned=FALSE, converted=FALSE) {
  fixture <- control$m$i25_measurement_fixture(!unsigned)
  x <- fixture$events[seq_along(values),]
  if(converted) x$unit <- "FICT-V"
  x$result <- values
  run(id,x,fixture$rules)
}
token_case("numeric_limits",c(" 1e-2 ","\t-999.00\r","<1e999","1e-999","1e309",
  "1e-309","0e+99","-0.8","1e-4","> 10","-1.","NaN","0x12",strrep("1",129),NA_character_))
token_case("overflow_width",c("-1e308","-1e308","1e308","1e308"))
token_case("sentinel_width",c(paste0(" -",strrep("0",124),"999 "),
                              paste0("-",strrep("0",125),"999"),paste0("-",strrep("0",130),"999")))
x <- e[1:2,]
x$person_id <- x$person_id[1]
x$event_utc[2] <- "2023-02-02T12:00:00Z"
x$result <- c("19.999999999999996","20")
run("median_edge",x)
token_case("signed_delta",c("-110","-10","190","490"),converted=TRUE)
token_case("unsigned_delta",c("-110","-10","190","490"),unsigned=TRUE,converted=TRUE)
x <- e[1:4,]
x$person_id <- x$person_id[1]
x$event_utc <- c("2023-01-01T10:00:00Z","2023-06-30T10:00:00Z",
                 "2023-12-31T23:00:00Z","2024-01-01T10:00:00Z")
x$result <- c("10","20","30","50")
run("two_years",x)
x <- e[1:2,]
x$result <- c("10","20")
x$event_utc <- c("2022-12-31T23:00:00Z","2024-12-31T22:59:59Z")
run("valid_dates",x)

pair <- e[1:2,]
pair$result <- c("10","20")
for(field in c("source","code","descriptor","specimen","method","context")) {
  x <- pair
  x[[field]][2] <- "other"
  run(paste0("wrong_",field),x)
}
edits <- list(context_version=c("context_version","v2"),
              missing_context=c("context",NA_character_), bad_person=c("person_id","FICT-P1"),
              bad_id=c("event_id","E-2"),missing_id=c("event_id",NA_character_),
              invalid_time=c("event_utc","2023-02-29T00:00:00Z"),
              local_text=c("event_utc","2023-04-04T10:00:00+02"),
              hour_24=c("event_utc","2023-02-28T24:00:00Z"),
              before_window=c("event_utc","2022-12-31T22:59:59Z"))
for(id in names(edits)) {
  x <- pair
  x[[edits[[id]][1]]][2] <- edits[[id]][2]
  run(id,x)
}
for(id in c("bad_scale","bad_offset","wrong_window","duplicate_unit","missing_unit","unreviewed_key",
            "unknown_zone","unsigned_policy","wrong_contract")) {
  rules <- f$rules
  switch(id,
    bad_scale={rules$conversions$scale[2] <- 0.01},
    bad_offset={rules$conversions$offset[2] <- 0},
    wrong_window={rules$conversions$valid_from[2] <- "2022-01-01"},
    duplicate_unit={rules$conversions <- rbind(rules$conversions,rules$conversions[1,])},
    missing_unit={rules$conversions <- rules$conversions[1,,drop=FALSE]},
    unreviewed_key={rules$person_key_reviewed <- FALSE},
    unknown_zone={rules$time_zone <- "UTC"},
    unsigned_policy={rules$allow_negative <- FALSE},
    wrong_contract={rules$contract <- "other"})
  run(id,pair,rules)
}

# Negative controls for the frozen fixture. Do not recalculate the expected
# population when a period disappears or rows change owners.
run("missing_year",e[startsWith(e$event_utc,"2023"),])
x <- e; x$event_id[1] <- "FICT-E9001"; run("changed_id",x)
x <- e; x$person_id[1:2] <- rev(x$person_id[1:2]); run("changed_owner",x)
x <- e; x$event_utc[c(1,41)] <- rev(x$event_utc[c(1,41)]); run("shifted_period",x)
key <- c("scenario","period","basis")
scores <- do.call(rbind,control$scores)
bands <- do.call(rbind,control$bands)
names(bands)[5:6] <- c("band_n","band_people")
merged <- merge(scores,bands,by=key)
out <- merge(do.call(rbind,control$checks),merged,by="scenario",all.x=TRUE)
names(out)[1] <- "id"
columns <- c("id","status","period","basis","band","n","n_total","n_readings","n_people",
             "n_missing","n_censored","n_sentinel","n_invalid","n_converted",
             "q1","median","q3","iqr","band_n","band_people")
stopifnot(setequal(names(out),columns),!anyDuplicated(out[c("id","period","basis","band")]))
write.table(out[columns],file="",sep="\t",row.names=FALSE,quote=FALSE,na="NULL")
