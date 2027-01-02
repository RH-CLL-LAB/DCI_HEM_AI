source("tests/helper.R"); source_test_runtime()
for(m in c("metadata_export","metadata_registry","i25_terminology","i25_curation","i25_review_fixture","i25_codes"))
  source(paste0("R/",m,".R"))
fails <- function(expr) stopifnot(inherits(try(force(expr),silent=TRUE),"try-error"))
# Exercise the installed snapshot in both directions. No reference content printed.
d <- i25_lab_reference()
lookup <- i25_lab_lookup(d,d$definitions$code)
stopifnot(nrow(lookup)==25700L,identical(lookup$code,d$definitions$code),
  identical(lookup$definition,d$definitions$definition),sum(lookup$reference=="active")==25699L,
  all(lookup$observation=="not_collected"),length(d$groups)==155L,
  any(lookup$reference=="active" & !lookup$local_group))
tokens <- c(" npu1234 ","NPU01234","X NPU1234","NPU01234,NPU1234","DNK01234",NA_character_)
stopifnot(identical(normalize_npu_code(tokens),c("NPU1234","NPU01234",NA,NA,"DNK01234",NA)))
columns <- c("code","analysiscode")
stopifnot(identical(npu_code_column_from_names(columns),"analysiscode"),
  identical(npu_code_column_from_names(rev(columns)),"analysiscode"),
  is.na(npu_code_column_from_names(c("analysiscode","npu"))))
schemas <- list(A=columns,B=c("snomed","atc","date"),C="other")
fields <- i25_discover_fields(schemas,c("D","C","B","A"))
stopifnot(identical(fields,i25_discover_fields(lapply(schemas,rev),c("B","A","D","C"))),
  identical(sort(unique(fields$source)),LETTERS[1:4]),
  all(c("no_candidate","unassessed","schema_unavailable") %in% fields$status))
fails(i25_discover_fields(list(A=data.frame(code="not a schema")),"A"))
# Repeated historical identifiers cannot inherit an edition or date.
f <- i25_fictional_review(); ref <- f$ref
get <- function(code,edition="E1") i25_reference_lookup(ref,"F-LAB",edition,code,"2024-06-01")
stopifnot(get("F1234")$label=="Sky signal",get("F01234")$label=="Moss signal",
          get("F01234","E2")$state=="unresolved",get("F01234")$observation=="not_collected")
historical <- transform(ref$rows[1,],start="2023-01-01",end="2023-12-31",status="historical",label="Old sky")
h <- i25_reference(rbind(historical,ref$rows))
stopifnot(i25_reference_lookup(h,"F-LAB","E1","F1234")$state=="ambiguous",
          i25_reference_lookup(h,"F-LAB","E1","F1234","2023-01-01")$label=="Old sky")
fails(i25_reference(rbind(ref$rows,ref$rows[1,])))
bad <- ref; bad$id <- rev(ref$id)
fails(i25_reference_lookup(bad,"F-LAB","E1","F1234"))
run <- function(x) do.call(i25_review,x)
original <- run(f)
commitment <- i25_reference_receipt(f)
stopifnot(identical(i25_verify_round(f,commitment,i25_pilot_authority())$decisions,original))
altered <- f; altered$first$label[1] <- "Substitution"
fails(i25_verify_round(altered,commitment,i25_pilot_authority()))
altered <- f; altered$approval$reviewers <- rev(altered$approval$reviewers)
fails(i25_verify_round(altered,i25_reference_receipt(altered),i25_pilot_authority()))
stopifnot(sum(original$action=="accept")==6,all(original$action[7:12]=="pending"),
          original$reason[7]=="specimen_conflict",original$reason[9]=="requires_specialist")
g <- f; g$first$label[1] <- "Other"; stopifnot(run(g)$reason[1]=="review_disagreement")
g$second$label[1] <- "Other"; stopifnot(run(g)$reason[1]=="failed_reference_check")
g <- f;g$critique_a$outcome[1] <- "object"; stopifnot(run(g)$reason[1]=="unresolved_objection")
g <- f;g$first$citation[1] <- "STALE";stopifnot(run(g)$action[1]=="pending")
g <- f;g$second <- g$second[-1,];fails(run(g))
g <- f;g$tasks[2,-1] <- g$tasks[1,-1];fails(run(g))
g <- f;g$approval$reviewers[2] <- g$approval$reviewers[1];fails(run(g))
g <- f;g$ref$rows$authority <- "Wrong";g$ref <- i25_reference(g$ref$rows);fails(run(g))
g <- f;g$ref$rows$specimen[1] <- g$tasks$specimen[1] <- " "
g$ref <- i25_reference(g$ref$rows);g$approval$revision <- g$ref$revision
stopifnot(run(g)$reason[1]=="specimen_conflict")
# Verify frozen sample, controlled decisions and build impact, including changed context.
make <- function(d=original,prior=character(),scope="FICT-LAB") i25_batch(d,scope,"analysiscode","seed-245",prior)
b <- make(); sheet <- b$sheet
changed <- b;changed$queue$proposed[1] <- "changed";fails(i25_display_revision(changed))
stopifnot(identical(make(original[12:1,])$batch_id,b$batch_id),
          nrow(sheet)==10,sum(sheet$check=="quality sample")==5,
          nrow(make(prior=b$queue$decision_id)$sheet)==0)
work <- tempfile();i25_write_batch(b,work)
for(path in c("review-items.csv","decisions.csv")) {
  content <- readBin(file.path(work,path),"raw",n=1e6)
  stopifnot(!grepl("\r\r\n",rawToChar(content),fixed=TRUE),
            length(readLines(file.path(work,path),warn=FALSE))==11L)
}
items <- i25_read_text(file.path(work,"review-items.csv"))
form <- i25_read_text(file.path(work,"decisions.csv"))
form$decision <- ifelse(sheet$action=="accept","accept","defer")
form$reason <- "Fictional quality check"
out <- i25_import(b,items,form,make())
stopifnot(sum(out$review$result=="confirmed")==5,!length(out$suspended))
fails(i25_import(b,items,form,make(scope="OTHER")))
fails(i25_import(b,items,form,b,prior=form$decision_id))
wrong <- items;wrong$code[1] <- "Code 7";fails(i25_import(b,wrong,form,b))
bad <- form;bad$decision_id[2] <- bad$decision_id[1];fails(i25_import(b,items,bad,b))
bad <- form;bad$reason[1] <- " =1+1";fails(i25_import(b,items,bad,b))
display <- i25_display_revision(b,list(out));history <- i25_usage(display,"RUN-A","BUILD-A")
renew <- function(x)i25_refresh_review(b,run(x),"FICT-LAB","analysiscode","seed-245",list(out),history)
same <- renew(f)
stopifnot(!length(same$retired),!length(same$affected_builds),
          !any(same$batch$form$decision_id %in% form$decision_id))
changed <- f; changed$critique_a$outcome[1] <- "object"
redo <- renew(changed)
changed_scope <- b$queue$scope[b$queue$task=="Q-1"]
stopifnot(setequal(redo$retired,b$queue$decision_id[b$queue$scope==changed_scope]),
          identical(redo$affected_builds,"BUILD-A"),
          any(redo$batch$sheet$reason=="unresolved_objection"))
changed <- f;changed$adjudication$reason[7] <- "Reopened with additional specimen evidence"
stopifnot(any(renew(changed)$batch$sheet$reason=="specimen_conflict"))
stopifnot(nrow(display$labels)==6,!("reason" %in% names(display$labels)))
deferred <- form;deferred$decision[1] <- "defer"
review <- i25_import(b,items,deferred,b)
stopifnot(form$decision_id[1] %in% i25_backlog(b,list(review))$decision_id,
          identical(i25_affected_builds(history,review),"BUILD-A"))
form$decision[1] <- "reject"; error <- i25_import(b,items,form,b)
stopifnot(nrow(i25_display_revision(b,list(error))$labels)==0,
          identical(i25_affected_builds(history,error),"BUILD-A"))
# Code counts are independently derived from scoped events, never marginal sums.
x <- i25_code_fixture()
check <- function(x,release=i25_code_release()) i25_collect_codes(x$rows,x$rule,ref,release)
inv <- check(x)$researcher$inventory
stopifnot(identical(inv$records,c(600,400)),identical(inv$people,c(100,250)),
          all(inv$person_denominator==300),all(inv$record_denominator==1000),
          is.null(check(x,NULL)$researcher$inventory))
r <- i25_code_release(); r$people <- FALSE
stopifnot(!("people" %in% names(check(x,r)$researcher$inventory)))
r$presence <- FALSE; stopifnot(is.null(check(x,r)$researcher$inventory))
y <- x;y$rule$person_reviewed <- FALSE;stopifnot(check(y)$status=="person_key_unavailable")
y <- x;y$rows$record_id[1] <- y$rows$record_id[2];stopifnot(check(y)$status=="unverified_records")
y <- x;y$rule$complete <- FALSE;stopifnot(check(y)$status=="incomplete")
y <- x;y$rule$inventory_limit <- 1;stopifnot(check(y)$status=="inventory_overflow")
y <- x;y$rows$analysiscode[1:4] <- c("", "F12345", "F02000,F03000","unsafe")
z <- check(y)
stopifnot(identical(z$researcher,list(status="withheld")),
          all(z$internal$coverage$records[1:4]==1),!grepl("unsafe",jsonlite::toJSON(z)))
# Ordinary projections retain the unrelated field with the same spelling.
rows <- lapply(c("A","B"),function(s)list(table_name=s,column_name="metric",is_sensitive=s=="A",n_rows=100))
safe <- list(sources=list(list(table_name="A"),list(table_name="B")),
  column_rows=rows,column_profile_rows=rows,panels=list(damyda_feature_coverage=
    lapply(c("A","B","C"),function(s)list(table_name=s,feature="metric",n_available=99,pct_available=99))))
fails(atlas_field_projection(safe,TRUE))
screened <- atlas_screen_registry_authority(safe,".")
invisible(atlas_field_projection(screened,TRUE))
panel <- screened$panels$damyda_feature_coverage
stopifnot(is.null(panel[[1]]$n_available),is.null(panel[[3]]$pct_available),
          panel[[2]]$n_available==99,is.null(screened$column_rows[[1]]$n_rows))
cat("PASS I25 terminology, adjudication, sampling, audit, code inventory and qualified field screening\n")
