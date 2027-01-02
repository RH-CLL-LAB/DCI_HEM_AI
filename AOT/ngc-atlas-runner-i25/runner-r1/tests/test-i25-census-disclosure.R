# Closed, generated inputs. All injections operate in memory.
source("scripts/run_i25_pilot.R",encoding="UTF-8")
source("R/public_privacy.R",encoding="UTF-8")
local({
  saved <- Sys.getenv("DALYCARE_MIN_CELL_COUNT",unset=NA_character_)
  on.exit(if(is.na(saved))Sys.unsetenv("DALYCARE_MIN_CELL_COUNT") else Sys.setenv(DALYCARE_MIN_CELL_COUNT=saved))
  Sys.setenv(DALYCARE_MIN_CELL_COUNT="5")
  f <- i25_measurement_fixture()
  e <- f$events
  grant <- i25_measurement_pilot_release("joint")
  collect <- function(x=e,p=grant)i25_collect_measurements(x,f$rules,p)
  denied <- function(x)stopifnot(identical(x$researcher,.i25_withheld_measurements()))
  incomplete <- function(x) {
    for(slice in c("overall","calendar_year","joint")) {
      out <- collect(x,i25_measurement_pilot_release(slice))
      stopifnot(out$status=="ineligible",is.null(out$internal),is.null(out$internal_bands))
      denied(out)
    }
  }
  good <- collect()
  stopifnot(good$status=="complete",good$researcher$status=="screened_synthetic")
  for(year in c("2023","2024"))incomplete(e[!startsWith(e$event_utc,year),])
  incomplete(e[-nrow(e),])
  x <- e; x$event_id[1] <- "FICT-E9001"; incomplete(x)
  x <- e; x$person_id[1:2] <- rev(x$person_id[1:2]); incomplete(x)
  x <- e; x$event_utc[c(1,41)] <- rev(x$event_utc[c(1,41)]); incomplete(x)
  # A complete roster with no valid result in a year is different from a
  # missing extract. It retains an internal zero and cannot be displayed.
  x <- e; x$result[startsWith(x$event_utc,"2024")] <- NA_character_
  empty <- collect(x)
  stopifnot(empty$status=="complete",sum(empty$internal$period=="2024")==2,
            all(empty$internal$n[empty$internal$period=="2024"]==0))
  denied(empty)
  stopifnot(identical(collect(e[rev(seq_len(nrow(e))),])$researcher,good$researcher))
  a <- i25_code_fixture()
  code <- function(f)i25_collect_codes(f$rows,f$rule,i25_fictional_review()$ref,i25_code_release())
  bad <- a; bad$rows <- a$rows[-1,]; bad$rule$expected_rows <- nrow(bad$rows)
  stopifnot(is.null(code(bad)$internal))
  bad <- a; bad$rows$person_id[1:2] <- rev(bad$rows$person_id[1:2])
  stopifnot(is.null(code(bad)$internal))
  bad <- a; bad$rows$event_day[1] <- "2024-07-01"
  stopifnot(is.null(code(bad)$internal))
  bad <- a; bad$rows$analysiscode[1] <- NA_character_
  base <- code(bad)$internal
  stopifnot(all(base$inventory$record_denominator==1000L),all(base$inventory$person_denominator==300L),
            sum(base$coverage$records)==1000L,sum(base$coverage$people)>300L)
  # Per-person union must not be a sum of per-code distinct counts.
  z <- code(a)$internal
  stopifnot(z$combined$people==300L,sum(z$inventory$people)>z$combined$people)
  cat("PASS independent identities, complete populations, periods, exclusions and unions\n")

  g <- good$researcher$bands
  recovered <- aggregate(n~period+basis,g,sum)
  common <- merge(recovered,good$internal,by=c("period","basis"))
  stopifnot(nrow(common)==6,all(common$n.x==common$n.y))
  rb <- g[g$basis=="reading",]
  stopifnot(all(aggregate(n~band,rb[rb$period!="overall",],sum)$n==rb$n[rb$period=="overall"]))
  for(slice in c("overall","calendar_year","joint")) {
    p <- i25_measurement_pilot_release(slice)
    for(k in setdiff(names(p),c("contract","periods","min_cell_count"))) {
      altered <- p; altered[[k]] <- FALSE
      denied(collect(p=altered))
      altered[[k]] <- NULL; denied(collect(p=altered))
    }
  }
  for(p in list(structure(grant,scope="OTHER"),c(grant,grant["reading"]),
         within(grant,periods<-c(named="joint")),within(grant,min_cell_count<-c(named=5L)))) {
    ran <- FALSE
    denied(i25_collect_measurements({ran <- TRUE;e},f$rules,p))
    stopifnot(!ran)
  }
  for(p in list(NULL,list(),grant)) {
    msg <- capture.output(denied(i25_collect_measurements({message("diagnostic");e},f$rules,p)),type="message")
    stopifnot(!length(msg))
  }
  # The same value in a different unit must change the joint pattern.
  x <- e; x$unit[1] <- "FICT-V"; x$result[1] <- "90"
  z <- collect(x)
  stopifnot(identical(z$internal_bands,good$internal_bands))
  denied(z)
  other <- i25_measurement_fixture(FALSE,"disjoint")
  streams <- list("FICT-S"=f,"FICT-U"=other)
  check_all <- function(l) for(q in l)denied(q)
  check_all(i25_measurement_collection(streams,"FICT-S",grant))
  streams[[2]]$events$result[1] <- NA_character_
  check_all(i25_measurement_collection(streams,names(streams),grant))
  streams[[2]]$events <- streams[[2]]$events[-1,]
  check_all(i25_measurement_collection(streams,names(streams),grant))
  # Exactly five contributors in one conversion pattern. An arbitrarily
  # small positive fractional part above five must raise the minimum to six.
  x <- e; x$unit[1:5] <- "FICT-V"; x$result[1:5] <- "90"
  Sys.setenv(DALYCARE_MIN_CELL_COUNT="5.0000000000000000")
  stopifnot(collect(x)$researcher$status=="screened_synthetic")
  Sys.setenv(DALYCARE_MIN_CELL_COUNT="5.0000000000000001")
  stopifnot(.i25_measurement_k(grant)==6,.i25_code_k(i25_code_release())==6)
  denied(collect(x))
  stopifnot(.i25_decimal_ceiling(paste0("5.",strrep("0",125),"1"))==6)
  fails <- function(x)inherits(try(force(x),silent=TRUE),"try-error")
  privacy <- function(payload)atlas_public_privacy(payload,metadata_context=list())
  for(k in c("5e0","5\n","-5","0","0x05","nan"," 5","",paste0("5.",strrep("0",127)))) {
    stopifnot(is.infinite(.i25_decimal_ceiling(k)))
    Sys.setenv(DALYCARE_MIN_CELL_COUNT=k)
    # Windows removes the variable when assigned the empty string.
    if(k=="" && is.na(Sys.getenv("DALYCARE_MIN_CELL_COUNT",NA_character_))) next
    stopifnot(is.infinite(.i25_code_k(i25_code_release())),is.infinite(.i25_measurement_k(grant)),fails(privacy(list())))
  }
  Sys.setenv(DALYCARE_MIN_CELL_COUNT="5")
  stopifnot(fails(privacy(list(privacy_metadata=list(minimum_cell_count="NaN")))),
    fails(privacy(list(run_summary=list(list(metric="min_cell_count",value="bad"))))))
  cat("PASS period and denominator inference, linked suppression, neutral responses, exact minima and conversion profiles\n")

  # Two individually screened builds differ by a single fictional person.
  # Only the invariant evidence family may pass the closed pilot publisher.
  tab <- i25_pilot_tables(i25_display_revision(i25_pilot_batch()))
  stopifnot(.i25_fixture_family(tab))
  change <- function(n) {
    z <- a
    z$rows$analysiscode[z$rows$person_id %in% sprintf("P-%03d",201:(200+n))] <- "F02000"
    v <- code(z)$researcher
    stopifnot(v$status=="screened_synthetic")
    modified <- tab
    modified$code_inventory <- v$inventory
    modified$field_coverage <- v$coverage
    modified$code_union <- v$combined
    stopifnot(!.i25_fixture_family(modified))
    modified
  }
  before <- change(10); after <- change(11)
  stopifnot(all(abs(before$code_inventory$people-after$code_inventory$people)==1L))
  active <- new.env(parent=environment())
  active$i25_pilot_tables <- function(display)after
  writer <- i25_write_pilot
  environment(writer) <- active
  target <- tempfile("blocked-r1-")
  stopifnot(fails(writer(target)),!file.exists(target))
  cat("PASS changed build refused before writing files\n")
})
