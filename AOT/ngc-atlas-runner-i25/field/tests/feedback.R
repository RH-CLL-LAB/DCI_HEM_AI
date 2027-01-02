# Fixed categories may be shown locally. No log text, identifiers or measurements.
stopifnot(file.exists("i25/field/feedback.R"))
source("i25/field/feedback.R")
bad <- "private_token_12345"
x <- list(overall_status="partial",
          phase_outcomes=c(collection="complete",interpretation="partial",
                           website="complete",packaging="complete"),
          run_dir=bad, error=bad, public=bad, warnings=bad)
summary <- i25_feedback(x, verified=TRUE)
stopifnot(any(grepl("interpretation = partial",summary,fixed=TRUE)),
          any(grepl("verification = passed",summary,fixed=TRUE)),
          !any(grepl(bad,summary,fixed=TRUE)))
x$phase_outcomes["interpretation"] <- bad
x$overall_status <- bad
fail <- i25_feedback(x, stage=bad, code=bad)
stopifnot(!any(grepl(bad,fail,fixed=TRUE)), !any(grepl("passed",fail)))
x <- list(preflight_only=TRUE,readiness=data.frame(status=c("configured","unknown",bad)))
pre <- i25_feedback(x)
stopifnot(any(grepl("preflight",pre)), any(grepl("review_needed",pre)), !any(grepl(bad,pre)))
x$readiness$status <- "configured"
stopifnot(any(grepl("no_flags",i25_feedback(x))))
stopifnot(any(grepl("website",i25_feedback(NULL,"website","unexpected_stage_error"))))
cat("PASS controlled feedback for partial, preflight and failed builds\n")
