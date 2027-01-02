# Run in a new Rscript process against the assembled runner. No network or DB.
args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args)==1L)
root <- normalizePath(args[[1L]],winslash="/",mustWork=TRUE)
setwd(root)
Sys.unsetenv(c("DALYCARE_SYNTHETIC_VALIDATION","DALYCARE_ATLAS_ALLOW_EMPTY_LIVE_RUN",
  "DALYCARE_TEST_MAP_73","DALYCARE_COMPACT_VALIDATION","DALYCARE_SYNTHETIC_WORK",
  "DALYCARE_ATLAS_DBNAME","PGDATABASE","DALYCARE_REGISTRY_NUMERIC_POLICY_FILE","DALYCARE_CARTOGRAPHY_PATH",
  "DALYCARE_REGISTRY_UNIT_EVIDENCE_FILE","DALYCARE_REGISTRY_PERSON_KEYS_FILE"))
sandbox <- tempfile("field-check-")
dir.create(sandbox)
map_path <- file.path(sandbox,"sources.tsv")
Sys.setenv(DALYCARE_ATLAS_PREFLIGHT_ONLY="TRUE",DALYCARE_ATLAS_DB_PROFILE="TRUE",
  DALYCARE_DB_ACCESS_PATH=file.path(sandbox,"absent.R"),
  DALYCARE_BOOTSTRAP_PATH=file.path(sandbox,"fictional.R"))
data <- data.frame(table_name="Example",source_type="dataset",source="Example",
  priority=1,profile_mode="summary",atlas_role="study")
write_map <- function(d) write.table(d,map_path,sep="\t",row.names=FALSE,quote=FALSE)
write_map(data)
# The standard R1 rehearsal alone cannot reach an authorised field preflight.
if(!file.exists("i25/field/engine.R")) {
  source("R/run_atlas.R")
  atlas_i25_rehearsal(source_map_path=map_path)
  stop("No field runtime.")
}
source("i25/field/engine.R",local=TRUE)
denied <- function(expr) stopifnot(inherits(try(force(expr),silent=TRUE),"try-error"))
options(dalycare.i25.generated_fixture=NULL)
runtime <- i25_field_runtime(root,map_path)
impl <- paste(deparse(body(runtime$atlas_run_impl)),collapse=" ")
stopifnot(grepl('mcl_count_run_mode <- "plan"',impl,fixed=TRUE),
  !grepl("mcl_count_resolve_standalone_output_source",impl,fixed=TRUE),
  grepl('atlas_output_dir = ""',impl,fixed=TRUE),grepl('atlas_output_zip = ""',impl,fixed=TRUE))
Sys.setenv(DALYCARE_CARTOGRAPHY_PATH=file.path(sandbox,"old-reference.zip"))
denied(i25_field_runtime(root,map_path))
Sys.unsetenv("DALYCARE_CARTOGRAPHY_PATH")
# No real driver, bootstrap, connection or clinical probe is ever executed.
calls <- 0L
runtime$dalycare_db_adapter <- function(bootstrap_path) {
  stopifnot(identical(bootstrap_path,Sys.getenv("DALYCARE_BOOTSTRAP_PATH")))
  calls <<- calls+1L
  list(adapter_name="fictional")
}
runtime$atlas_clinical_preflight <- function(source_map,adapter,root,run_dir,probe,...) {
  stopifnot(identical(adapter$adapter_name,"fictional"),isTRUE(probe),
    identical(source_map$source_type,"dataset"))
  list()
}
preflight <- runtime$run_atlas(root,map_path,sandbox)
stopifnot(isTRUE(preflight$preflight_only),calls==1L,
  !file.exists(file.path(preflight$run_dir,"site","DALYCARE_atlas.html")))
# Never accept a stale or substituted map after binding.
write_map(transform(data,source="Replacement"))
denied(runtime$run_atlas(root,map_path,sandbox))
stopifnot(calls==1L)
write_map(transform(data,atlas_role="synthetic_validation"))
denied(i25_field_runtime(root,map_path)$atlas_i25_field_check(
  map=transform(data,atlas_role="synthetic_validation")))
write_map(data)
Sys.setenv(DALYCARE_ATLAS_ALLOW_EMPTY_LIVE_RUN="TRUE")
denied(i25_field_runtime(root,map_path))
Sys.unsetenv("DALYCARE_ATLAS_ALLOW_EMPTY_LIVE_RUN")
options(dalycare.i25.generated_fixture=list())
denied(i25_field_runtime(root,map_path))
options(dalycare.i25.generated_fixture=NULL)
Sys.setenv(DALYCARE_SYNTHETIC_VALIDATION="TRUE")
denied(i25_field_run(root,map_path,sandbox))
file <- file.path(sandbox,"Example.csv")
write.csv(data.frame(x=seq_len(20)),file,row.names=FALSE)
fiction <- transform(data,source_type="file",source=file,atlas_role="synthetic_validation")
write_map(fiction)
sha <- function(p)digest::digest(file=p,algo="sha256")
options(dalycare.i25.generated_fixture=list(path=map_path,digest=sha(map_path),files=c(Example=sha(file))))
writeLines("stop('A synthetic run must not source a bootstrap.')",Sys.getenv("DALYCARE_BOOTSTRAP_PATH"))
original <- getwd()
mock <- i25_field_run(root,map_path,sandbox)
stopifnot(isTRUE(mock$preflight_only),identical(getwd(),original),calls==1L)
write.csv(data.frame(x=seq_len(21)),file,row.names=FALSE)
denied(i25_field_run(root,map_path,sandbox))
stopifnot(identical(getwd(),original))
# A separately provisioned loader is a valid, non-DB fallback only when an
# eligible dataset explicitly permits a full load. Use a throwaway bootstrap.
Sys.unsetenv(c("DALYCARE_ATLAS_PREFLIGHT_ONLY","DALYCARE_SYNTHETIC_VALIDATION"))
Sys.setenv(DALYCARE_ATLAS_DB_PROFILE="FALSE")
options(dalycare.i25.generated_fixture=NULL)
stopifnot(!exists("load_dataset",mode="function",envir=.GlobalEnv))
header <- readLines("config/source-map.dalycare73.tsv",n=1L,encoding="UTF-8")
keys <- strsplit(header,"\t",fixed=TRUE)[[1L]]
shape <- as.data.frame(setNames(as.list(rep("",length(keys))),keys),check.names=FALSE)
allowed <- transform(data,load_strategy="dataset_full_load_fallback",allow_full_load=TRUE,
                     domain="Demo",subdomain="Example")
shape[1L,names(allowed)] <- allowed
write_map(shape)
writeLines(c("load_dataset <- function(dataset_name) {",
  "  stopifnot(identical(dataset_name,'Example'))",
  "  data.frame(value=seq_len(20))",
  "}"),Sys.getenv("DALYCARE_BOOTSTRAP_PATH"))
actual <- i25_field_run(root,map_path,sandbox)
stopifnot(isTRUE(file.exists(actual$html)),file.exists(actual$archive),
  identical(getwd(),original),calls==1L,
  exists("load_dataset",mode="function",envir=.GlobalEnv,inherits=FALSE))
source("scripts/verify_metadata.R",local=TRUE)
meta <- verify_atlas_metadata(file.path(actual$run_dir,"site"),root)
stopifnot(identical(meta$runner_release,"I25"),identical(meta$schema_version,"2.1.0"),
  identical(meta$synthetic_validation,FALSE),identical(meta$run_id,actual$run_id))
cat("PASS field preflight and isolation, map substitution, mixed modes, empty-run refusal and fixture integrity\n")
