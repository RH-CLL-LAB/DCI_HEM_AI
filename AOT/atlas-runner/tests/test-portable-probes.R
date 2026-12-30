# Exercise DBI dispatch using a synthetic connection class. No remote or local server.
library(DBI)
source("build.R",encoding="UTF-8")
for (name in c("registry_groups","registry_contract","registry_producer",
               "registry_privacy","relationship_adapter","relationship_evidence")) {
  source(file.path("R",paste0(name,".R")),encoding="UTF-8")
}
methods::setClass("ProbePqConnection", contains="DBIConnection",slots=c(log="environment"))
methods::setMethod("dbQuoteString",signature(conn="ProbePqConnection",x="character"),
                   function(conn,x,...)DBI::dbQuoteString(DBI::ANSI(),x))
methods::setMethod("dbQuoteIdentifier",signature(conn="ProbePqConnection",x="character"),
                   function(conn,x,...)DBI::dbQuoteIdentifier(DBI::ANSI(),x))
methods::setMethod("dbExecute",signature(conn="ProbePqConnection",statement="character"),
                   function(conn,statement,...) {
  conn@log$sql <- c(conn@log$sql,statement)
  if (isTRUE(conn@log$broken) && startsWith(statement,"ROLLBACK")) stop("Rollback failed")
  0L
})
methods::setMethod("dbGetQuery",signature(conn="ProbePqConnection",statement="character"),
                   function(conn,statement,...) {
  conn@log$sql <- c(conn@log$sql,statement)
  if (grepl("current_setting",statement)) return(data.frame(timeout="375ms",precision="1"))
  if (grepl("timeout_case",statement)) stop("statement timeout")
  if (grepl("error_case",statement)) stop("private error detail")
  data.frame(n_rows=20,n_missing=5)
})
connection <- methods::new("ProbePqConnection",log=new.env(parent=emptyenv()))
last <- function() tail(connection@log$sql,1L)
check_clean <- function() {
  stopifnot(identical(tail(connection@log$sql,2L),
                      c("ROLLBACK TO SAVEPOINT atlas_bounded_probe","RELEASE SAVEPOINT atlas_bounded_probe")))
  connection@log$sql <- NULL
}
probe <- function(name,seconds=15) atlas_bounded_snapshot_query(connection,paste("SELECT",name),seconds)
stopifnot(probe("safe")$groups$n_rows==20, any(grepl("375ms",connection@log$sql)),
          !any(grepl("15000ms",connection@log$sql)))
check_clean()
stopifnot(probe("timeout_case")$status=="resource_limit")
check_clean()
stopifnot(probe("error_case")$status=="query_failed")
check_clean()
stopifnot(probe("safe",0)$status=="resource_limit", !length(connection@log$sql))
stopifnot(is.na(dbi_column_counts(connection,"timeout_case","x",FALSE,in_snapshot=TRUE)$n_missing))
check_clean()
stopifnot(dbi_column_counts(connection,"safe","x",FALSE,in_snapshot=TRUE)$n_missing==5)
check_clean()
stopifnot(dbi_table_row_count(list(stub=connection),"stub","unit","example",in_snapshot=TRUE)==20)
check_clean()
invisible(dbi_source_query(connection,"raw"))
stopifnot(identical(connection@log$sql,"raw"))
connection@log$broken <- TRUE
stopifnot(inherits(tryCatch(dbi_column_counts(connection,"safe","x",FALSE,in_snapshot=TRUE),
                            atlas_snapshot_error=identity),"atlas_snapshot_error"))
cat("PASS explicit snapshot boundaries, timeout budget, failed probe isolation and hard rollback failure\n")

pair <- list(id="comparison",route_status="reviewed_same_database")
side <- function(name) list(source=name,database="sample",schema="unit",table=name,key="tile",type="bigint")
binding <- list(left=side("paint"),right=side("canvas"),reviewed=TRUE)
resolution <- data.frame(table_name=c("paint","canvas"),db_name="sample",schema="unit",
                         table=c("paint","canvas"),resolution_status="resolved")
adapter <- list(connections=list(sample=connection))
calls <- character()
measure <- function(b,db=2) relationship_measure(pair,b,resolution,adapter,proc.time()[["elapsed"]]+3,
  function(...) "example",relationship_groups,function(x)list(key="tile",reviewed=TRUE),function(conn,sql,remaining) {
    calls <<- c(calls,sql)
    if (identical(sql,"example"))return(list(status="ok",groups=data.frame(cell="both_one",n=5)))
    list(status="ok",groups=data.frame(n=db))
  })
bad <- binding
bad$right$database <- "elsewhere"
stopifnot(measure(bad)$status=="requires_bridge",length(calls)==0L)
stopifnot(measure(binding,0)$status=="binding_mismatch",length(calls)==1L,
          grepl("current_database() = 'sample'",calls[1],fixed=TRUE))
stopifnot(measure(binding)$status=="complete",length(calls)==3L)
cat("PASS matching database identity, no probe for cross-database relationships\n")

spec <- list(policy_checksum=strrep("f",64),kind="categorical",source_column="shade",
             codes=list(list(code="green")),mappings=list())
sql <- registry_summary_sql(DBI::ANSI(),'"canvas"',"tile",spec,"sqlite",5000L,"un'known")
stopifnot(grepl("'un''known'",sql,fixed=TRUE),grepl("LIMIT 5001",sql,fixed=TRUE))
args <- commandArgs(trailingOnly=TRUE)
if (length(args)) {
  stopifnot(length(args)==1L,!file.exists(args[[1]]))
  writeLines(sql,args[[1]])
}
cat("PASS quoted diagnostic tokens and bounded grouped SQL\n")
