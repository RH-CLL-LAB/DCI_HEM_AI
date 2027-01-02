# Source in a fresh RStudio session from the runner directory. Read-only.
if(exists("i25_local_readiness",inherits=FALSE))rm(i25_local_readiness)
i25_local_readiness <- local({
  if(!file.exists("R/i25_readiness.R"))stop("Open the I25 runner directory first.",call.=FALSE)
  for(module in c("i25_terminology","i25_reference_pack","i25_resolved","i25_project",
                  "i25_reference_bindings","i25_review_fixture","i25_codes","i25_measurements",
                  "i25_readiness"))
    source(paste0("R/",module,".R"),local=TRUE,encoding="UTF-8")
  result <- i25_readiness()
  cat("I25 local checks passed. NGC remains on HOLD.\n")
  cat(paste0("  PASS  ",result$local_checks,"\n"),sep="")
  cat("Open decisions and target checks\n")
  cat(paste0("  HOLD  ",result$outstanding,"\n"),sep="")
  invisible(result)
})
