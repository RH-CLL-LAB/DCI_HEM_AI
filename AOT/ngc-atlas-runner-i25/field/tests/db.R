# Use the full field path and the 73-map's header only. The adapter returns
# newly generated values in memory. There is no DB driver or connection.
args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args)==1L)
root <- normalizePath(args[[1L]],winslash="/",mustWork=TRUE)
setwd(root)
source("i25/field/engine.R")
source("scripts/verify_metadata.R")
Sys.unsetenv(c("DALYCARE_SYNTHETIC_VALIDATION","DALYCARE_ATLAS_ALLOW_EMPTY_LIVE_RUN",
  "DALYCARE_TEST_MAP_73","DALYCARE_COMPACT_VALIDATION","DALYCARE_SYNTHETIC_WORK",
  "DALYCARE_ATLAS_DBNAME","PGDATABASE","DALYCARE_REGISTRY_NUMERIC_POLICY_FILE",
  "DALYCARE_REGISTRY_UNIT_EVIDENCE_FILE","DALYCARE_REGISTRY_PERSON_KEYS_FILE",
  "DALYCARE_CARTOGRAPHY_PATH","DALYCARE_ATLAS_PREFLIGHT_ONLY"))
scratch <- tempfile("aggregate-check-")
dir.create(scratch)
file <- file.path(scratch,"map.tsv")
Sys.setenv(DALYCARE_ATLAS_DB_PROFILE="TRUE",DALYCARE_DB_ACCESS_PATH=file.path(scratch,"missing.R"),
  DALYCARE_BOOTSTRAP_PATH=file.path(scratch,"absent.R"))
header <- readLines("config/source-map.dalycare73.tsv",n=1L,encoding="UTF-8")
keys <- strsplit(header,"\t",fixed=TRUE)[[1L]]
map <- as.data.frame(setNames(as.list(rep("",length(keys))),keys),check.names=FALSE)
row <- data.frame(table_name="Example",source_type="dataset",source="Example",
  priority=1,profile_mode="summary",domain="Demo",subdomain="Example",atlas_role="study",
  load_strategy="db_aggregate",db_name="demo",schema="examples",table="Example",
  allow_full_load=FALSE,chunk_size=200L)
map[1L,names(row)] <- row
write.table(map,file,sep="\t",row.names=FALSE,quote=FALSE)
runtime <- i25_field_runtime(root,file)
accessed <- profiled <- 0L
runtime$dalycare_db_adapter <- function(bootstrap_path) {
  stopifnot(identical(bootstrap_path,Sys.getenv("DALYCARE_BOOTSTRAP_PATH")))
  accessed <<- accessed+1L
  list(adapter_name="fictional",
    list_tables=function() data.frame(db_name="demo",schema="examples",table="Example"),
    table_schema=function(...) data.frame(column_name=c("number","group"),data_type=c("integer","text")),
    table_row_count=function(...) 30L,
    profile_table=function(db_name,schema,table,table_name,source_type,source,profile_mode,...) {
      stopifnot(identical(table,"Example"),identical(schema,"examples"),identical(db_name,"demo"),
        identical(source_type,"dataset"),identical(profile_mode,"summary"))
      profiled <<- profiled+1L
      values <- data.frame(number=seq_len(30L),group=rep(c("a","b"),each=15))
      runtime$profile_source(values,table_name=table_name,source_type=source_type,source=source,
        profile_mode=profile_mode,...)
    })
}
runtime$load_source_data <- function(...) stop("Unexpected full load.")
result <- runtime$run_atlas(root,file,scratch)
stopifnot(accessed==1L,profiled==1L,file.exists(result$archive),file.exists(result$html))
sources <- read.csv(file.path(result$run_dir,"outputs","atlas_sources.csv"))
stopifnot(nrow(sources)==1L,sources$load_status=="ok",sources$chosen_strategy=="db_aggregate",
  sources$n_rows==30L,sources$n_cols==2L)
catalog <- verify_atlas_metadata(file.path(result$run_dir,"site"),root)
stopifnot(identical(catalog$runner_release,"I25"),identical(catalog$schema_version,"2.1.0"),
  identical(catalog$run_id,result$run_id),identical(catalog$synthetic_validation,FALSE),
  identical(catalog$build_origin,"collection"))
cat("PASS in-memory adapter resolution, aggregate profiling, fresh collection, package and verified I25 metadata\n")
