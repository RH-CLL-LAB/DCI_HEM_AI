# From a disposable extraction only. Both checks run before source access.
stopifnot(file.exists("I25-SHA256.txt"))
target <- file.path("inst","templates","I25_evidence.html")
original <- readBin(target,"raw",n=file.size(target))
# Stale objects must never turn a failed startup into a success.
dalycare_atlas_result <- list(stale=TRUE)
i25_feedback <- function(...) stop("Unexpected call to a stale feedback helper")
local({
  on.exit(writeBin(original,target))
  cat("modified",file=target,append=TRUE)
  source("RUN_DALYCARE_ATLAS_73_SOURCE.R",encoding="UTF-8")
  stopifnot(isTRUE(dalycare_atlas_failed),!exists("dalycare_atlas_result"),
    "category = source_integrity" %in% dalycare_i25_feedback)
})
Sys.setenv(DALYCARE_ATLAS_PREFLIGHT_ONLY="treu")
source("RUN_DALYCARE_ATLAS_73_SOURCE.R",encoding="UTF-8")
stopifnot(isTRUE(dalycare_atlas_failed),!exists("dalycare_atlas_result"),
  "category = session_or_settings" %in% dalycare_i25_feedback)
cat("PASS corrupt template, stale result, stale helper and invalid preflight setting\n")
