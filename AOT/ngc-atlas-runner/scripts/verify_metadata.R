# Read-only verification, independent of the database and local unit settings.
# source("scripts/verify_metadata.R"); verify_atlas_metadata(".../site")
verify_atlas_metadata <- function(site, project_root=".") {
  site <- normalizePath(site, winslash="/", mustWork=TRUE)
  for(f in c("output_evidence","publication","metadata_schema","metadata_registry","metadata_export"))
    source(file.path(project_root,"R",paste0(f,".R")),local=TRUE,encoding="UTF-8")
  manifest <- atlas_validate_public_site(site)
  catalog <- atlas_check_metadata(site,manifest)
  message("Verified screened metadata ",catalog$schema_version," and site files for build ",catalog$build_id,
          ". Review only. Interpretation ",catalog$outcomes$interpretation,".")
  invisible(catalog)
}
# Optional internal-only check. The site and site.zip intentionally contain no key.
verify_atlas_review <- function(site,project_root=".") {
  x <- verify_atlas_metadata(site,project_root)
  for(f in c("metadata_export","metadata_review"))
    source(file.path(project_root,"R",paste0(f,".R")),local=TRUE,encoding="UTF-8")
  dir <- file.path(dirname(normalizePath(site,mustWork=TRUE)),"reviewer",x$build_id)
  atlas_read_review(x,dir)
  message("Questions and reviewer key match the verified build.")
  invisible(TRUE)
}
if(sys.nframe()==0L) {
  args <- commandArgs(trailingOnly=TRUE)
  if(length(args)!=1L) stop("Run from the runner folder: Rscript scripts/verify_metadata.R path/to/site")
  verify_atlas_metadata(args[[1]])
}
