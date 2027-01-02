# Rehearse a side-by-side upgrade of the two frozen synthetic I24 examples.
# Explicit activation is limited to this invocation and never changes collection defaults.
source("scripts/upgrade_verified_i24.R",encoding="UTF-8")
source("R/i25_terminology.R",encoding="UTF-8")
source("R/i25_reference_pack.R",encoding="UTF-8")
source("R/i25_resolved.R",encoding="UTF-8")
source("R/i25_project.R",encoding="UTF-8")
source("R/i25_readiness.R",encoding="UTF-8")
build_i25_integrated <- function(n="73",name=paste0("integrated-",n,"-project"),edition="project") {
  stopifnot(length(edition)==1L,edition %in% c("project","resolved"))
  pin <- if(edition=="project")i25_project_pin() else i25_resolved_pin()
  reader <- if(edition=="project")i25_project_reader_pin() else i25_reader_pin()
  stopifnot(length(n)==1L,n %in% c("6","73"),length(name)==1L,grepl("^integrated-[A-Za-z0-9-]+$",name))
  root <- normalizePath(".",winslash="/",mustWork=TRUE)
  parent <- dirname(root)
  review <- file.path(parent,"reference-work","review")
  if(edition=="project") i25_require_project_review(review)
  .i25_require(dir.exists(review) && !length(list.files(review,pattern="^next-build[.]json$",recursive=TRUE,all.files=TRUE,ignore.case=TRUE)),
               "Reconcile review feedback before rebuilding.")
  big <- n=="73"
  base <- file.path(parent,"baseline",".artifact-temp",if(big)"f" else "s","runs")
  run <- list.dirs(base,recursive=FALSE)
  .i25_require(length(run)==1L,"Expected a single retained fictional run.")
  work <- file.path(parent,"upgrade-test")
  inventory <- file.path(work,if(big)"trusted-synthetic-73.csv" else "trusted-synthetic.csv")
  fixture <- file.path(work,if(big)"fixture-73" else "fixture-six",".artifact-temp","registry-v2")
  policy <- file.path(fixture,"policy.json")
  unit <- file.path(fixture,"unit.json")
  stopifnot(i25_sha(inventory)==if(big)"3eedb6b40a74b50ff99b56223ffee2244eecc7520fd77eeb0dad91e728fa2e9c" else
            "6251e070bd65f3a90d69eacfd7b9af82e5b2fbf531dc676c7bd9827951c2d9e1",
            i25_sha(policy)=="8e0b6fcf16c8dae35ad28fbc7ad9defc7a20caf12ce4358b0362639b3368ecf5",
            i25_sha(unit)=="c4a2c19d046f399be4a455041563033a2d9203d1d20011bab3687812baa00953")
  old <- options(dalycare.i25.resolved=pin)
  env <- Sys.getenv(c("DALYCARE_REGISTRY_NUMERIC_POLICY_FILE","DALYCARE_REGISTRY_UNIT_EVIDENCE_FILE"),unset=NA_character_)
  on.exit({
    options(old)
    Sys.unsetenv(names(env))
    if(any(!is.na(env)))do.call(Sys.setenv,as.list(env[!is.na(env)]))
  },add=TRUE)
  Sys.setenv(DALYCARE_REGISTRY_NUMERIC_POLICY_FILE=policy,DALYCARE_REGISTRY_UNIT_EVIDENCE_FILE=unit)
  destination <- file.path(parent,name)
  upgrade_verified_i24(run,destination,inventory,root)
  public <- jsonlite::fromJSON(file.path(destination,"site","public-manifest.json"),simplifyVector=FALSE)
  stopifnot(identical(public$display_reference$pack,pin),
            identical(public$display_reference$inventory,reader))
  message("Integrated reference verified. Open ",file.path(destination,"site","DALYCARE_atlas.html"))
  invisible(destination)
}
if(sys.nframe()==0L)do.call(build_i25_integrated,as.list(commandArgs(trailingOnly=TRUE)))
