# Numerical unit tests deliberately use tiny or shifted rosters. They can
# exercise the same private math primitives but cannot claim completeness
# or obtain a researcher view. Frozen census checks stay in the collector.
i25_test_math <- function(events,rules) {
  fail <- list(status="ineligible",internal=NULL,internal_bands=NULL)
  tryCatch({
    b <- .i25_measurement_binding(events,rules)
    if(is.null(b))return(fail)
    score <- .i25_score_measurements(events[[rules$result_column]],rules,b$conversion)
    people <- events[[rules$person_key]]
    ix <- seq_along(people)
    periods <- c(list(overall=ix),split(ix,b$year))
    parts <- lapply(names(periods),function(p)
      .i25_measurement_period(periods[[p]],p,people,score,rules,unique(people)))
    list(status="arithmetic_only",
      internal=do.call(rbind,lapply(parts,function(p)p$internal)),
      internal_bands=do.call(rbind,lapply(parts,function(p)p$bands)))
  },warning=function(w)fail,error=function(e)fail)
}
