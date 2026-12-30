# Run from the engine directory with Rscript --vanilla tests/test-portable-evidence.R
# No connection or external configuration is needed.
source("build.R", encoding="UTF-8")
for (module in c("lifecycle", "registry_groups", "registry_privacy", "registry_contract",
                 "registry_producer", "configured_registry", "relationship_evidence",
                 "relationship_adapter")) {
  source(file.path("R", paste0(module, ".R")), encoding="UTF-8")
}
assert_error <- function(expr) stopifnot(inherits(try(force(expr), silent=TRUE), "try-error"))

new_state <- function() {
  state <- new.env(parent=emptyenv())
  state$run_dir <- tempfile("unit-")
  stopifnot(dir.create(file.path(state$run_dir, "logs"), recursive=TRUE))
  state$run_id <- "sample"
  state$stage <- "preflight"
  state$status <- "running"
  state$error <- state$error_code <- state$error_resource <- ""
  state$events <- data.frame()
  state$outcomes <- c(collection="pending", interpretation="pending", website="pending", packaging="pending")
  state
}
readiness <- function(path) list(ready=identical(path, "example"))
start <- function() "example"
unreachable <- function(...) stop("Must not execute")
attempt <- function(held=FALSE) {
  list(release_held=held, completion=list(summary=data.frame(
    metric=c("collection_status", "interpretation_status"), value=c("complete", "partial"))))
}
for (decline in list(FALSE, NA, NULL, 1, "yes")) {
  check <- atlas_execute_stages(new_state(), start, readiness, unreachable, review=function(x) decline)
  stopifnot(isTRUE(check$preflight_only), check$overall_status=="preflight_only")
}
check <- atlas_execute_stages(new_state(), start, readiness, unreachable, TRUE, unreachable)
stopifnot(isTRUE(check$preflight_only))
for (ready in list(FALSE, NA, NULL, 1)) {
  check <- atlas_execute_stages(new_state(), start, function(x)list(ready=ready), unreachable,
                                review=unreachable)
  stopifnot(isTRUE(check$preflight_only))
}
check <- atlas_execute_stages(new_state(), start, readiness, attempt, review=function(x)x$ready)
stopifnot(check$overall_status=="partial", check$phase_outcomes[["website"]]=="complete")
check <- atlas_execute_stages(new_state(), start, readiness, function() attempt(TRUE), review=function(x)x$ready)
stopifnot(check$overall_status=="held", file.exists(check$build_status),
          !any(check$phase_outcomes %in% c("complete", "running")))
err <- tryCatch(atlas_execute_stages(new_state(), start, readiness, function() {
  stop(structure(list(message="SECRET", code="seal_missing", resource="../SECRET", breadcrumbs="SECRET"),
                 class=c("atlas_integrity_error","error","condition")))
}), atlas_build_error=identity)
stopifnot(err$code=="seal_missing", !grepl("SECRET", conditionMessage(err)),
          !any(grepl("SECRET", readLines(err$diagnostics))))
cat("PASS explicit review, preflight, release hold and sanitised failure\n")

cells <- function(...) {
  out <- setNames(numeric(length(relationship_cells())),relationship_cells())
  x <- list(...)
  out[names(x)] <- unlist(x)
  out
}
support <- function(x, k=5) relationship_support("pair",list(status="complete", cells=x), k)
left <- cells(left_one=20, right_one=10, right_repeated=10, both_one=15, left_repeated_match=5)
s <- support(left)
stopifnot(s$status=="published", s$cardinality=="many_to_one", s$matched_people==20,
          s$left_repeated_people==5, s$right_repeated_people==10,
          s$matched_left_fraction==0.5, s$matched_right_fraction==0.5)
s <- support(cells(left_one=5, right_one=20, right_repeated_match=10, both_one=10))
stopifnot(s$cardinality=="one_to_many", s$matched_left_fraction==0.8, s$matched_right_fraction==0.5)
stopifnot(support(cells(both_repeated=5))$cardinality=="many_to_many",
          support(cells(both_one=5.1))$status=="invalid_evidence",
          support(cells(both_one=12, left_repeated_match=1))$status=="withheld_privacy",
          support(left, 6)$status=="withheld_privacy")
for (obj in list(support(left, 6), support(cells(both_one=1)),
                 relationship_support("x", list(status="query_failed"), 5))) {
  stopifnot(is.na(obj$cardinality), all(is.na(obj[vapply(obj,is.numeric,logical(1))])))
}
run <- new_state()$run_dir
assert_error(relationship_receipt_path(run, "../misdirected.csv"))
assert_error(relationship_receipt_path(run, c("relationship_evidence.csv", "relationship-support.csv")))
dir.create(file.path(run,"config"))
pair <- list(id="paired", left="left", right="right", route_status="requires_bridge")
jsonlite::write_json(list(version=1,resources=list(list(id="left"), list(id="right")),pairs=list(pair)),
                     file.path(run,"config","resource-relationships.json"), auto_unbox=TRUE)
atlas_collect_relationships(".", run, "sample", NULL, NULL, 5, file.path(run,"config"),
                            lookup_key=unreachable, query=unreachable)
m <- read.csv(relationship_receipt_path(run,"relationship-support.csv"))
stopifnot(m$status=="requires_bridge", is.na(m$matched_left_fraction))
cat("PASS same-side denominators, multiplicity, suppression, private receipt confinement\n")

# A synthetic registry with distinct spellings and one deliberately ambiguous repetition.
profile <- tempfile("fictional registry ")
stopifnot(dir.create(profile))
write_spec <- function(name, value) {
  jsonlite::write_json(value, file.path(profile,name), auto_unbox=TRUE)
}
field <- list(table_name="studio",source_column="hue",kind="categorical",
              topic="palette",phase="sampling",label="Recorded colour")
spec <- c(field,list(codes=list(list(code="cyan",label="Recorded code cyan; meaning unverified")),
                     mappings=list(),mapping_status="recorded_codes_meaning_unverified"))
write_spec("scope.json",list(version=1, expected_field_count=1,sources=list("studio"),topics=list("palette")))
write_spec("fields.json",list(version="registry-summary-v1",
                              fields=list(c(field,list(categories=list("cyan"))))))
write_spec("policy.json",list(version="registry-summary-v2",fields=list(spec)))
write_spec("mapping.json",list(version="registry-source-mappings-v1",records=list()))
registry <- list(scope="scope.json",reference="fields.json",policy="policy.json",
                 mappings="mapping.json",person_keys="keys.csv")
approved <- list(studio=list("hue"))
write_spec("atlas.json",list(version=1,title="Palette",source_map="sources.tsv",
                             fields=approved,minimum_cell_count=5,registry=registry))
map <- data.frame(table_name="studio",source_type="file",source="palette.csv",priority=1L,profile_mode="summary")
write.table(map,file.path(profile,"sources.tsv"),sep="\t",quote=FALSE,row.names=FALSE)
write.csv(data.frame(table_name="studio",person_key="tile",reviewed=TRUE),
          file.path(profile,"keys.csv"),row.names=FALSE)
tiles <- c("01","1","a","A","9007199254740992","9007199254740993",paste0("sample",1:9))
raw <- data.frame(tile=c(tiles,tiles[1]), hue=c(rep("cyan",10), rep("PRIVATE_CANARY",5), "cyan"))
write.csv(raw,file.path(profile,"palette.csv"),row.names=FALSE)
rule <- list(table_name="studio",source_column="hue",reviewed=TRUE,tokens="PRIVATE_CANARY",
             checksum=strrep("f",64),query_limit=7)
private <- new.env(parent=emptyenv())
review <- list(rules=list(rule),receive=function(d)private$diagnostics <- d)
probe <- function(r=NULL) atlas_collect_configured_registry(profile,registry,map,NULL,5,approved,review=r)
release <- probe()
stopifnot(release$denominator_n==15,release$n_valid==10,release$n_unrecognised==5,
          identical(release,probe(review)))
d <- private$diagnostics
stopifnot(nrow(d)==1,d$sentinel_check_n_missing==5,d$n_missing==0,d$sentinel_check_n_unrecognised==0,
          d$sentinel_check_denominator_n==d$denominator_n,!any(grepl("PRIVATE_CANARY",unlist(d))))
for (key in c("source_column","reviewed","tokens","checksum","query_limit")) {
  bad <- review
  bad$rules[[1]][[key]] <- switch(key,source_column="Hue",reviewed=FALSE,tokens=" ",
                                 checksum="x",query_limit=Inf)
  assert_error(probe(bad))
}
bad <- review
bad$rules <- list(rule,rule)
assert_error(probe(bad))
alter <- raw
alter$tile[1] <- " "
stopifnot(registry_v2_group_data(alter,"tile",spec)$status=="key_missing")
alter <- raw
alter$hue[1] <- "PRIVATE_CANARY"
stopifnot(registry_v2_from_groups(spec,registry_v2_group_data(alter,"tile",spec),5)$publication_status=="withheld_privacy")
spec$missing_review <- rule
spec$policy_checksum <- d$policy_checksum
diagnostic <- function(response) registry_sentinel_diagnostic(d,spec,release,function()response)
stopifnot(diagnostic(list(status="resource_limit"))$sentinel_check_status=="resource_limit",
          diagnostic(list(status="ok",groups=data.frame(status="missing",value="",n=10)))$sentinel_check_status=="denominator_changed")
assert_error(diagnostic(stop(structure(list(message="lost snapshot"),class=c("atlas_snapshot_error","error","condition")))))
stopifnot(is.na(diagnostic(list(status="query_failed"))$sentinel_check_n_missing))
cat("PASS exact key handling, sentinel rules, denominator checks and stable release\n")

result <- tempfile("fictional result ")
with_review <- tempfile("fictional reviewed result ")
build_atlas(profile,result)
build_atlas(profile,with_review,registry_review=review)
assert_error(build_atlas(profile,result))
manifest <- function(path) jsonlite::read_json(file.path(path,"site","public-manifest.json"))
stopifnot(identical(manifest(result),manifest(with_review)))
for (item in manifest(result)$files) {
  file <- file.path(result,"site",item$path)
  stopifnot(item$bytes==file.size(file),item$sha256==atlas_public_hash(file),
            !any(grepl("PRIVATE_CANARY|sentinel_check_|relationship-support",readLines(file,warn=FALSE))))
}
stopifnot(file.exists(file.path(result,"site.zip")))
cat("PASS clean build, asset integrity, no diagnostic leakage and reproducible public bytes\n")
