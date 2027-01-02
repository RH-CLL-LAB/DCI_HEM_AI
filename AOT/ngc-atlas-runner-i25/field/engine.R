# Fresh collection in a per-run runtime. Nothing executes just by sourcing this
# file. The assembled R/run_atlas.R has separate field session checkpoints.
i25_field_runtime <- function(project_root, source_map_path) {
  fail <- function() stop("I25 source selection or session settings are inconsistent.",call.=FALSE)
  test <- Sys.getenv("DALYCARE_SYNTHETIC_VALIDATION")
  if(!test %in% c("", "TRUE") || nzchar(Sys.getenv("DALYCARE_CARTOGRAPHY_PATH"))) fail()
  rehearsal <- identical(test,"TRUE")
  grant <- getOption("dalycare.i25.generated_fixture")
  if(rehearsal != !is.null(grant) || !is.null(getOption("dalycare.i25.resolved"))) fail()
  if(!rehearsal) {
    flags <- c("DALYCARE_TEST_MAP_73","DALYCARE_COMPACT_VALIDATION","DALYCARE_SYNTHETIC_WORK")
    if(any(nzchar(Sys.getenv(flags)))) fail()
    # Do not accept the fictional unit and policy documents shipped with tests.
    files <- Sys.getenv(c("DALYCARE_REGISTRY_UNIT_EVIDENCE_FILE","DALYCARE_REGISTRY_NUMERIC_POLICY_FILE"))
    for(path in files[nzchar(files)]) {
      if(!file.exists(path) || !isTRUE(file.size(path)<=262144)) fail()
      policy <- jsonlite::fromJSON(path,simplifyVector=FALSE)
      if(any(grepl("synthetic",as.character(unlist(policy,use.names=FALSE)),ignore.case=TRUE))) fail()
    }
  }
  if(!is.character(source_map_path) || length(source_map_path)!=1L ||
     is.na(source_map_path) || !nzchar(source_map_path)) fail()
  # A rehearsal must reject any non-inventory path before even trying to read it.
  if(rehearsal && (!is.list(grant) || !identical(grant[["path"]],source_map_path))) fail()
  root <- normalizePath(project_root,winslash="/",mustWork=TRUE)
  # Load into a clean environment. A stale global function from an earlier
  # Atlas build cannot replace a missing dependency or a policy check. The
  # established DALY-CARE adapter still discovers approved session connections
  # through its explicit .GlobalEnv interface.
  runtime <- new.env(parent=parent.env(.GlobalEnv))
  files <- c("utils","source_map","loader","npu_dictionary","code_panels","coverage",
    "registry_summary_privacy","registry_summaries","profiler","db_profile",
    "source_reconciliation","clinical_source_membership","situation_report","action_items",
    "semantic_dictionary","product_layer","ki67_discovery","patobank_ki67_cartography",
    "ki67_production_finder","mcl_triangle_counts","mcl_triangle_feasibility","html",
    "public_privacy","metadata_privacy","publication","output_evidence","site_bundle",
    "clinical_readiness","run_atlas")
  for(f in files) source(file.path(root,"R",paste0(f,".R")),local=runtime,encoding="UTF-8")
  if(!identical(runtime$atlas_i25_field_version,1L) || runtime$atlas_allow_empty_live_run()) fail()
  if(rehearsal) runtime$atlas_i25_rehearsal(source_map_path=source_map_path)
  map_path <- source_map_path
  hash_map <- function() digest::digest(file=map_path,algo="sha256")
  original <- hash_map()
  runtime$atlas_i25_field_check <- function(map=NULL,db_adapter=NULL,source_map_path=NULL) {
    if(!is.null(db_adapter) || !identical(test,Sys.getenv("DALYCARE_SYNTHETIC_VALIDATION")) ||
       !identical(grant,getOption("dalycare.i25.generated_fixture")) ||
       !is.null(getOption("dalycare.i25.resolved")) ||
       (!is.null(source_map_path) && !identical(source_map_path,map_path)) ||
       !identical(original,hash_map())) fail()
    if(rehearsal) return(runtime$atlas_i25_rehearsal(map,db_adapter,source_map_path))
    if(!is.null(map)) {
      if(!is.data.frame(map) || !nrow(map) || anyDuplicated(names(map)) ||
         anyDuplicated(map$table_name) || !any(map$source_type=="dataset") ||
         any(grepl("synthetic",map$atlas_role,ignore.case=TRUE))) fail()
    }
    invisible(TRUE)
  }
  runtime
}

i25_field_run <- function(project_root, source_map_path="config/source-map.dalycare73.tsv",
                          output_root="atlas_runs", mode="report") {
  root <- normalizePath(project_root,winslash="/",mustWork=TRUE)
  previous <- setwd(root)
  on.exit(setwd(previous),add=TRUE)
  options(dalycare.atlas.active_run_dir=NULL,dalycare.atlas.failure_diagnostics=NULL)
  runtime <- i25_field_runtime(root,source_map_path)
  runtime$run_atlas(project_root=root,source_map_path=source_map_path,output_root=output_root,mode=mode)
}
