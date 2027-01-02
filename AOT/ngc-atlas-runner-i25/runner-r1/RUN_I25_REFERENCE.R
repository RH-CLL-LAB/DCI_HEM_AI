# RStudio. Open the I25 runner directory first, then Source this file.
# Offline terminology check. This entry point never starts a collection.
i25_reference <- local({
  if (!file.exists("R/i25_reference_pack.R")) stop("Open the I25 runner directory first.")
  source("R/i25_terminology.R",local=TRUE,encoding="UTF-8")
  source("R/i25_reference_pack.R",local=TRUE,encoding="UTF-8")
  for (pkg in c("digest","jsonlite")) {
    if(!requireNamespace(pkg, quietly=TRUE)) stop("Missing offline R package ",pkg)
  }
  pack <- i25_open_definitions(".")
  lab <- function(code) pack$lookup("IFCC-NPU",pack$manifest$editions[["IFCC-NPU"]],code)
  pathology <- function(code,day) pack$lookup("DK-PATO",pack$manifest$editions[["DK-PATO"]],code,day)
  stopifnot(identical(lab(c("NPU03899","NPU19763"))$unit,c("pmol/L","\u00b5g/L")),
            lab("NPU63013")$state=="retired_in_labterm",
            pathology("M48820","1980-12-18")$state=="outside_interval",
            pathology("FE14K0","2027-01-01")$state=="held")
  message("Verified offline display definitions ",pack$manifest$eligible,
          " of ",pack$manifest$rows,". No source binding or observation evidence.")
  message("Use i25_reference$npu(code) or i25_reference$pathology(code, day).")
  message(pack$manifest$attribution)
  list(npu=lab,pathology=pathology,manifest=pack$manifest)
})
