source("scripts/inspect_i25_schemas.R",encoding="UTF-8")
sources <- list(list(table_name="FICT-A"),list(table_name="FICT-B"))
f <- function(k,t="integer",p="schema_only")list(table_name="FICT-A",column_name=k,
  column_type=t,protection=p,source_listed=TRUE)
fields <- list(f("subject"),f("reading","character"),f("unmarked"),f("npu_code"),
               f("labResult","double","protected_field"),f("sequence"),f("event_time"))
scan <- function(x)i25_field_screen(sources,x)
x <- scan(fields)
kind <- setNames(x$kind,x$field)
stopifnot(identical(x,scan(rev(fields))),nrow(x)==length(fields),
          !any(x$collection_authorised),all(x$observation=="not_collected"),
          kind["subject"]=="requires_role_review",kind["reading"]=="possible_measurement",
          kind["unmarked"]=="numeric_storage_only",kind["npu_code"]=="possible_code",
          kind["labResult"]=="identity_only",x$type_hint[x$field=="labResult"]=="",
          all(kind[c("event_time","sequence")]=="requires_role_review"))
bad <- fields
bad[[4]]$source_listed <- NULL
bad[[4]]$source_listed_unknown <- TRUE
stopifnot(scan(bad)$kind[scan(bad)$field=="npu_code"]=="identity_only")
bad[[4]]$table_name <- "FICT-OUTSIDE"
stopifnot(inherits(try(scan(bad),silent=TRUE),"try-error"))
cat("PASS complete synthetic field screen, identity-only and no observation rights\n")
