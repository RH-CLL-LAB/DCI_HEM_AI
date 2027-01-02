# Rebuilding in a new R process must not erase the fictional data label.
i25_origin <- function(rows, flag, prior) {
  fail <- function() stop("Rebuild source type, session or verified parent conflicts.",call.=FALSE)
  if(!is.data.frame(rows) || !nrow(rows) || anyDuplicated(names(rows)) ||
     !all(c("atlas_role","source_type") %in% names(rows)) ||
     !all(rows$source_type %in% c("file","dataset")) || !flag %in% c("","TRUE")) fail()
  synthetic <- all(rows$atlas_role %in% "synthetic_validation") && all(rows$source_type=="file")
  if(!synthetic && (!any(rows$source_type=="dataset") ||
     any(grepl("synthetic",rows$atlas_role,ignore.case=TRUE)) || nzchar(flag))) fail()
  if(!is.null(prior) && !identical(prior,synthetic)) fail()
  synthetic
}

i25_rebuild_origin <- function(run_dir,project_root,run_id) {
  path <- atlas_confined_path(run_dir,"outputs/atlas_sources.csv")
  if(!isTRUE(file.size(path)<=16777216)) stop("Unexpected source inventory size.")
  rows <- utils::read.csv(path,colClasses="character",check.names=FALSE,
                          fileEncoding="UTF-8",na.strings=character())
  prior <- NULL
  site <- file.path(run_dir,"site")
  manifest <- tryCatch(atlas_validate_public_site(site),error=function(e)NULL)
  if(!is.null(manifest)) {
    if(!identical(manifest$run_id,run_id)) stop("The prior site belongs to a different run.")
    prior <- jsonlite::fromJSON(file.path(site,"metadata","catalog.json"),
                                simplifyVector=FALSE)$synthetic_validation
    if(!is.logical(prior) || length(prior)!=1L || is.na(prior)) stop("Missing parent origin.")
  }
  synthetic <- i25_origin(rows,Sys.getenv("DALYCARE_SYNTHETIC_VALIDATION"),prior)
  if(synthetic) Sys.setenv(DALYCARE_SYNTHETIC_VALIDATION="TRUE")
  if(!is.null(manifest)) manifest$build_id else NULL
}
