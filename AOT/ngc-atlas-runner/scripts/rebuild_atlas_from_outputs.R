# Offline exact rebuild. No database connection or legacy payload fallback.
args <- commandArgs(trailingOnly=TRUE)
if(length(args)<1L || length(args)>2L) stop('Usage: Rscript scripts/rebuild_atlas_from_outputs.R <run_dir> [project_root]',call.=FALSE)
run_dir <- normalizePath(args[[1]],winslash='/',mustWork=TRUE)
project_root <- if(length(args)>1L) normalizePath(args[[2]],winslash='/',mustWork=TRUE) else normalizePath('.',winslash='/',mustWork=TRUE)
Sys.setenv(DALYCARE_ATLAS_SOURCE_ONLY='TRUE')
source(file.path(project_root,'scripts/run_atlas.R'),encoding='UTF-8')
load_atlas_runtime(project_root)
rebuilt <- atlas_payload_from_run_outputs(run_dir,project_root)
manifest_path <- file.path(run_dir,'outputs/output_manifest.csv')
existing <- if(file.exists(manifest_path)) utils::read.csv(manifest_path,stringsAsFactors=FALSE,check.names=FALSE,fileEncoding='UTF-8') else data.frame()
inputs <- atlas_context_input_paths(run_dir,rebuilt$context,project_root)
if(nrow(existing) && all(c('artifact_id','relative_path') %in% names(existing))) {
  # The reviewed installed/project input is re-manifested from the current
  # explicit resource; it is not a CSV output to rehydrate inside run_dir.
  existing <- existing[existing$artifact_id!='clinical_source_membership',,drop=FALSE]
  previous <- setNames(lapply(existing$relative_path,function(p)atlas_confined_path(run_dir,p)),existing$artifact_id)
  previous <- previous[!startsWith(existing$relative_path,'site/')]
  inputs <- c(previous,inputs)
}
# Parent identity is useful only when the old site verifies against the same run.
# Missing or damaged browser assets must not prevent recovery from good CSVs.
source(file.path(project_root,'R/publication.R'),encoding='UTF-8')
parent_build_id <- tryCatch({
  prior <- atlas_validate_public_site(file.path(run_dir,'site'))
  if(identical(prior$run_id,rebuilt$payload$run_id) &&
     is.character(prior$build_id) && length(prior$build_id)==1L &&
     grepl('^[a-f0-9]{32}$',prior$build_id)) prior$build_id
},error=function(e)NULL)
paths <- write_static_atlas(run_dir,rebuilt$payload,project_root=project_root,output_evidence=rebuilt$tables,manifest_paths=inputs,membership_spec=rebuilt$membership_spec,
  build_origin="offline_rebuild",parent_build_id=parent_build_id)
source(file.path(project_root,'R/publication.R'),encoding='UTF-8')
archive<-atlas_publication_boundary(atlas_package_site(file.path(run_dir,'site')),phase='packaging')
cat('Validated public ZIP:',archive,'\n')
cat('Rebuilt from strict CSV inputs:',paths$html,'\n')
