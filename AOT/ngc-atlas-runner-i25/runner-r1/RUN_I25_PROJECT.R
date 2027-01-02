# Source from the runner directory. Offline reference only.
i25_reference <- local({
  if(!file.exists("R/i25_project.R"))stop("Open the I25 runner directory first.")
  for(module in c("i25_terminology","i25_reference_pack","i25_resolved","i25_project"))
    source(paste0("R/",module,".R"),local=TRUE,encoding="UTF-8")
  api <- i25_open_project()
  npu <- function(code) api$lookup("IFCC-NPU",api$manifest$editions[["IFCC-NPU"]],code)
  pathology <- function(code,day) api$lookup("DK-PATO",api$manifest$editions[["DK-PATO"]],code,day)
  pair <- pathology(c("FE14K0","FE13M0"),"2027-01-01")
  stopifnot(npu("NPU26944")$state=="defined",npu("NPU63013")$state=="retired_in_labterm",
    identical(pair$label,c("CSF1R mutation ikke p\u00e5vist","CEBPA mutation ikke p\u00e5vist")),
    pair$full[1]=="",nzchar(pair$notice[1]),all(pair$state=="defined"))
  message("Verified ",api$manifest$eligible," display entries. FE14K0 uses the project-confirmed short label.")
  message("Use i25_reference$npu(code) and i25_reference$pathology(code, day). Preserve any notices.")
  message(api$manifest$attribution)
  list(npu=npu,pathology=pathology,manifest=api$manifest)
})
