source("scripts/inspect_i25_schemas.R")
sources <- lapply(c("F-A","F-B","F-C","F-D"),function(s)list(table_name=s))
row <- function(s,k,p="schema_only")list(table_name=s,column_name=k,source_listed=TRUE,protection=p)
fields <- list(row("F-A","code"),row("F-A","analysiscode"),row("F-A","npu_dato"),
               row("F-B","analysiscode","protected_field"),row("F-C","other"))
x <- i25_schema_scan(sources,fields)
stopifnot(identical(x,i25_schema_scan(rev(sources),rev(fields))),
          nrow(x)==5,all(c("identity_only","no_candidate","unassessed","schema_unavailable") %in% x$status),
          x$role[x$source=="F-B"]=="",!any(grepl("npu_dato",x$field)))
cat("PASS selected names only, scoped authority and missing schemas\n")
