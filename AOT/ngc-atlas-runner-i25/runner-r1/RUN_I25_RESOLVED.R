# Source from the runner directory. No source connections or collection.
i25_reference <- local({
  if(!file.exists("R/i25_resolved.R"))stop("Open the I25 runner directory first.")
  for(module in c("i25_terminology","i25_reference_pack","i25_resolved"))
    source(paste0("R/",module,".R"),local=TRUE,encoding="UTF-8")
  api <- i25_open_resolved()
  npu <- function(code) api$lookup("IFCC-NPU",api$manifest$editions[["IFCC-NPU"]],code)
  pathology <- function(code,day) api$lookup("DK-PATO",api$manifest$editions[["DK-PATO"]],code,day)
  stopifnot(npu("NPU26944")$state=="defined",npu("NPU63013")$state=="retired_in_labterm",
    pathology("FE14K0","2027-01-01")$state=="held",
    nzchar(pathology("M93969","2027-01-01")$notice))
  message("Verified ",api$manifest$eligible," published display entries. One unresolved marker conflict.")
  message("Use i25_reference$npu(code) and i25_reference$pathology(code, day). Keep both labels and the notice.")
  message(api$manifest$attribution)
  list(npu=npu,pathology=pathology,manifest=api$manifest)
})
