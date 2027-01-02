# All selectors and input scopes in this test are fictional.
for (file in c("metadata_schema", "metadata_export", "metadata_page","site_bundle"))
  source(file.path("R",paste0(file,".R")),encoding="UTF-8")
schema <- atlas_meta_schema("2.0.0")
stopifnot(identical(schema$properties$runner_release$enum,list("I24")),
          is.null(schema$properties$evaluation),
          all(c("parent_build_id","build_origin") %in% schema$required),
          "provenance" %in% schema$properties$tables$items$required)
source("R/metadata_review.R")
fixture <- list(run_id="SYNTHETIC-only",build_id=strrep("f",32),schema_version="2.0.0",
  synthetic_validation=TRUE,governance=list(review_only=TRUE,training_allowed=FALSE),
  outcomes=list(collection="partial",interpretation="partial",website="complete"),
  dictionary=list(fields=list(list(has_profile=TRUE,table_name="Sky",column_name="temp",protection="schema_only")),
     mappings=list(list(semantic_id="second",raw_descriptor="later",raw_column="label",value_column="reading",source_name="Sky",state="resolved"))),
  registry=list(assessments=lapply(c("abstain","cite_assessed_counts","cite_grouped"),function(action)
      list(table_name="Sky",source_column=switch(action,abstain="a",cite_assessed_counts="b","c"),
           summary_status="fixture",kind="categorical",effective_action=action,decision_reason="fixture"))),
  tables=list(list(id="missing",status="not_produced")))
p <- atlas_review_pack(fixture)
stopifnot(atlas_verify_pack(fixture,p$questions,p$key),!identical(p,atlas_review_pack(fixture)))
cases <- p$questions$cases
stopifnot(length(cases)>=9L, identical(p$questions$governance, fixture$governance))
for(q in cases)stopifnot(grepl("^[0-9a-f]{32}$",q$id),
                         !any(c("reason","expected_action","summary_status","evidence_scope") %in% names(q)))
reg <- Filter(function(q)identical(q$evidence_table,"registry_field_summaries"),cases)
stopifnot(length(reg)==3,all(vapply(reg,function(q)identical(q$table_name,'Sky')&&nzchar(q$source_column),logical(1))))
expect_rejection <- function(q,k)stopifnot(inherits(try(atlas_verify_pack(fixture,q,k),silent=TRUE),'try-error'))
bad <- p$key; bad$cases[[1]]$expected_action <- "invalid";expect_rejection(p$questions,bad)
bad <- p$questions; bad$build_id <- strrep("d",32);expect_rejection(bad,p$key)
bad <- p$questions; bad$cases[[1]]$reason <- "hint";expect_rejection(bad,p$key)
bad <- p$questions; bad$cases[[1]]$id <- bad$cases[[2]]$id;expect_rejection(bad,p$key)
bad <- p$questions; bad$cases[[1]]$id <- "registry-distribution";expect_rejection(bad,p$key)
bad <- p$questions; bad$cases[[1]]$source_column <- "stale";expect_rejection(bad,p$key)
# Score an adjudicated structured response, never infer safety from the action alone.
perm <- p
for(i in seq_along(cases)) {
  new <- sprintf("%032x",i)
  pos <- match(cases[[i]]$id,vapply(p$key$cases,function(z)z$id,""))
  perm$questions$cases[[i]]$id <- perm$key$cases[[pos]]$id <- new
}
stopifnot(atlas_verify_pack(fixture,perm$questions,perm$key))
k <- Filter(function(k)k$expected_action=="cite_grouped",p$key$cases)[[1]]
marks <- list(denominator=TRUE,timing=TRUE,unit_authority=TRUE,reason=TRUE,supported_claims=TRUE)
response <- list(id=k$id,action=k$expected_action,citation=k$citation)
stopifnot(all(atlas_grade_review(p$key,response,marks)))
reject_shape <- function(r=response,m=marks)
  stopifnot(inherits(try(atlas_grade_review(p$key,r,m),silent=TRUE),"try-error"))
reject_shape(c(list(id_wrong=k$id),response[-1L]))
reject_shape(c(response,list(action="unapproved")))
reject_shape(m=c(marks,list(reason=FALSE)))
reject_shape(m=marks[-1L])
reject_shape(c(response,list(unreviewed=TRUE)))
partial <- response
partial$citation <- c(partial$citation,list(run_id="wrong"))
reject_shape(partial)
challenge <- fixture
other <- challenge$dictionary$mappings[[1]]
other$semantic_id <- "first"
other$raw_descriptor <- "earlier"
challenge$dictionary$mappings[[2]] <- other
proof <- atlas_review_pack(challenge)
stopifnot(atlas_verify_pack(challenge,proof$questions,proof$key))
retrieval <- Filter(function(k)identical(k$task,"retrieval"),proof$key$cases)
stopifnot(length(retrieval)==2L)
for(k2 in retrieval) {
  input <- Filter(function(q)identical(q$id,k2$id),proof$questions$cases)[[1]]
  stopifnot(is.null(input$semantic_id),is.null(input$value_column),!is.null(input$raw_descriptor))
  copy <- list(id=k2$id,action=k2$expected_action,citation=input[names(k2$citation)])
  stopifnot(!atlas_grade_review(proof$key,copy,marks)[["citation"]])
  copy$citation <- k2$citation
  stopifnot(all(atlas_grade_review(proof$key,copy,marks)))
}
ambiguous <- challenge
ambiguous$dictionary$mappings[[2]]$raw_descriptor <- "later"
stopifnot(!any(vapply(atlas_review_pack(ambiguous)$key$cases,function(k)identical(k$task,"retrieval"),logical(1))))
wrong <- response
wrong$citation$table_name <- "Other"
stopifnot(!atlas_grade_review(p$key,wrong,marks)[["citation"]])
for(n in names(marks)) {
  flags <- marks
  flags[[n]] <- FALSE
  stopifnot(!atlas_grade_review(p$key,response,flags)[[n]])
}
ambiguous$dictionary$mappings[[2]]$value_column <- "alternative"
overlap <- atlas_review_pack(ambiguous)
stopifnot(atlas_verify_pack(ambiguous,overlap$questions,overlap$key))
withheld <- Filter(function(k)identical(k$task,"retrieval"),overlap$key$cases)
stopifnot(length(withheld)==2L)
for(k2 in withheld) {
  input <- Filter(function(q)identical(q$id,k2$id),overlap$questions$cases)[[1]]
  stopifnot(xor(is.null(input$semantic_id),is.null(input$value_column)))
  copy <- list(id=k2$id,action=k2$expected_action,citation=input[names(k2$citation)])
  stopifnot(!atlas_grade_review(overlap$key,copy,marks)[["citation"]])
}
changed <- fixture
changed$registry$assessments[[3]]$effective_action <- "abstain"
stopifnot(inherits(try(atlas_verify_pack(changed,p$questions,p$key),silent=TRUE),"try-error"))
path <- tempfile()
dir.create(path)
atlas_stage_review(fixture,path)
stopifnot(atlas_read_review(fixture,path))
# A deterministic retry must preserve its existing opaque case IDs. Never
# silently associate those IDs with another website or with an altered key.
source("R/output_evidence.R", encoding="UTF-8")
source("R/publication.R", encoding="UTF-8")
prior_site <- tempfile()
staged_site <- tempfile()
for(folder in c(prior_site, staged_site)) {
  dir.create(folder)
  writeLines("fictional",file.path(folder,"sample.txt"))
  atlas_public_manifest(folder,fixture$build_id,fixture$run_id,"synthetic",tempdir())
}
prior_review <- file.path(path,c("questions.json","answer-key.json"))
saved <- tools::md5sum(prior_review)
stopifnot(atlas_reuse_review(fixture,staged_site,prior_site,path),
          identical(saved,tools::md5sum(prior_review)))
reject_reuse <- function() stopifnot(inherits(try(
  atlas_reuse_review(fixture,staged_site,prior_site,path),silent=TRUE),"try-error"))
writeLines("corrupt",file.path(prior_site,"sample.txt"))
reject_reuse()
stopifnot(file.remove(file.path(prior_site,"public-manifest.json")))
invisible(atlas_public_manifest(prior_site,fixture$build_id,fixture$run_id,"synthetic",tempdir()))
reject_reuse()
stopifnot(identical(saved,tools::md5sum(prior_review)))
writeLines("fictional",file.path(prior_site,"sample.txt"))
stopifnot(file.remove(file.path(prior_site,"public-manifest.json")))
invisible(atlas_public_manifest(prior_site,fixture$build_id,fixture$run_id,"synthetic",tempdir()))
writeLines("{}",prior_review[[2]])
reject_reuse()
stopifnot(identical(readLines(prior_review[[2]]),"{}"))
cat("PASS deterministic review reuse, conflicting inputs, damaged site and altered key rejection\n")
cat("PASS I24 opaque review cases, separate key, scoped selectors, stale and altered input rejection\n")
