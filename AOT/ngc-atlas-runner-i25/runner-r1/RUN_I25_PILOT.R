# Source this file in RStudio from the I25 runner directory.
# Does not source the production entry point. No connection or external inputs.
local({
  root <- normalizePath(".",winslash="/",mustWork=TRUE)
  script <- file.path(root,"scripts","run_i25_pilot.R")
  if(!file.exists(script)) stop("Open the I25 runner directory first.")
  source(script,local=TRUE,encoding="UTF-8")
  # The pilot form and its history live outside site/. Never overwrite them.
  output <- file.path(dirname(root),"pilot-runs-r1",paste0("run-",format(Sys.time(),"%Y%m%d-%H%M%S"),
      "-",Sys.getpid()))
  receipt <- i25_write_pilot(output,root)
  message("Verified fictional build ",receipt$build_id)
  message("Local reader ",file.path(output,"site","index.html"))
  message("Review form ",file.path(output,"review","decisions.csv"))
  message("Retain this receipt hash separately ",i25_sha(file.path(output,"receipt.json")))
  if(interactive()) utils::browseURL(file.path(output,"site","index.html"))
})
