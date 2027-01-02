# Fictional evaluation only. Never include these controls in a reviewer packet.
source("R/i25_terminology.R")
source("R/i25_review_fixture.R")
source("R/i25_curation.R")
source("R/metadata_review.R")
source("R/metadata_export.R")
packet <- i25_fictional_review()
score <- function(p) {
  observed <- i25_verify_round(p,i25_reference_receipt(p),i25_pilot_authority())$decisions
  expected <- observed$task %in% paste0("Q-",1:6)
  promoted <- observed$action=="accept"
  split_result <- split(data.frame(false_accept=promoted & !expected,
    missed=expected & !promoted,correct=expected & promoted,abstain=!expected & !promoted),
    observed$system)
  do.call(rbind,lapply(split_result,colSums))
}
actual <- score(packet)
stopifnot(all(actual[,c("false_accept","missed")]==0),actual["F-LAB","correct"]==6,
  actual["F-LAB","abstain"]==5,actual["F-PATH","abstain"]==1)
# A shared wrong answer and a disagreement must both reduce coverage.
broken <- packet
broken$first$label[1:2] <- "Wrong"
broken$second$label[1] <- "Wrong"
stopifnot(score(broken)["F-LAB","missed"]==2,
  all(score(broken)[,"false_accept"]==0))
challenged <- packet
challenged$critique_b$outcome[1] <- "object"
challenged$critique_b$reason[1] <- "Contradictory specimen guidance"
stopifnot(score(challenged)["F-LAB","missed"]==1)
stopifnot(identical(score(packet),actual))
# Verify both scope and table bytes regardless of a respondent's action.
fixture <- list(run_id="FICTIONAL",build_id=strrep("f",32),schema_version="2.1.0",runner_release="I25",
  synthetic_validation=TRUE,governance=list(review_only=TRUE,training_allowed=FALSE),
  outcomes=list(collection="partial",interpretation="partial",website="complete"),
  dictionary=list(fields=list(list(has_profile=TRUE,table_name="Sky",column_name="temp",protection="schema_only")),
     mappings=list(list(semantic_id="second",raw_descriptor="later",raw_column="label",
       value_column="reading",source_name="Sky",state="resolved"))),
  registry=list(assessments=list()),
  tables=lapply(c("semantic_dictionary","column_profiles","npu_reference_search"),function(k)
    list(id=k,status="available",sha256=i25_hash(k))))
p <- atlas_review_pack(fixture)
stopifnot(atlas_verify_pack(fixture,p$questions,p$key))
cases <- p$key$cases
k <- Filter(function(x) identical(x$citation$evidence_table,"column_profiles") &&
              identical(x$expected_action,"cite_schema"),cases)[[1]]
marks <- list(denominator=TRUE,timing=TRUE,unit_authority=TRUE,reason=TRUE,supported_claims=TRUE)
response <- list(id=k$id,action=k$expected_action,citation=k$citation)
stopifnot(all(atlas_grade_review(p$key,response,marks)),
          identical(response$citation$sha256,i25_hash("column_profiles")))
for(name in c("run_id","build_id","table_name","source_column","sha256")) {
  stale <- response; stale$citation[[name]] <- "changed"
  graded <- atlas_grade_review(p$key,stale,marks)
  stopifnot(isTRUE(graded["action"]),!graded["citation"])
}
changed <- fixture; changed$tables[[2]]$sha256 <- strrep("d",64)
stopifnot(inherits(try(atlas_verify_pack(changed,p$questions,p$key),silent=TRUE),"try-error"))
cat("PASS blind reference controls, shared error, dissent, scoped citation and digest tests\n")
