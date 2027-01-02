# Check the selected map using authorised local access. No full profiles or site.
(function() {
  old <- Sys.getenv("DALYCARE_ATLAS_PREFLIGHT_ONLY",unset=NA_character_)
  on.exit(if(is.na(old)) Sys.unsetenv("DALYCARE_ATLAS_PREFLIGHT_ONLY") else
    Sys.setenv(DALYCARE_ATLAS_PREFLIGHT_ONLY=old),add=TRUE)
  Sys.setenv(DALYCARE_ATLAS_PREFLIGHT_ONLY="TRUE")
  source("RUN_DALYCARE_ATLAS_73_SOURCE.R",local=TRUE,encoding="UTF-8")
})()
if(sys.nframe()==0L && isTRUE(dalycare_atlas_failed)) stop("I25 preflight failed.",call.=FALSE)
