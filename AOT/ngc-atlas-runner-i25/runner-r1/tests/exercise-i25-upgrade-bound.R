# Positive control for the same fictional run and pre-recorded inventory as
# exercise-i25-upgrade.R. Only this test supplies the two synthetic resources.
source("scripts/upgrade_verified_i24.R")
source("scripts/verify_metadata.R")
source("tests/helper.R")
source("tests/registry-v2-fixture.R")
args <- commandArgs(trailingOnly = TRUE)
stopifnot(!anyDuplicated(args), all(args %in% c("73", "--verify-existing","--temporary")),
          !all(c("--verify-existing","--temporary") %in% args))
full <- "73" %in% args
check_only <- "--verify-existing" %in% args
runner <- normalizePath(".", winslash = "/", mustWork = TRUE)
work <- file.path(dirname(runner), "upgrade-test")
baseline <- file.path(dirname(runner), "baseline")
run <- list.dirs(file.path(baseline, ".artifact-temp", if (full) "f" else "s", "runs"), recursive = FALSE)
stopifnot(length(run) == 1L)
target <- file.path(work, if (full) "upgraded-73-bound" else "upgraded-bound")
if("--temporary" %in% args) target <- .i25_absolute(file.path(tempdir(),if(full)"verify-73" else "verify-6"))
csv <- file.path(work, if (full) "trusted-synthetic-73.csv" else "trusted-synthetic.csv")
hashes <- .i25_inventory(csv)
parent <- .i25_verified_parent(list(source = run), hashes, baseline)
stopifnot(length(parent$dictionary$sources) == if (full) 73L else 6L)
if (!check_only) {
  .i25_new_destination(target)
  fixture <- file.path(work, if (full) "fixture-73" else "fixture-six")
  if (!dir.exists(fixture)) {
    stopifnot(dir.create(fixture))
    registry_v2_test_setup(fixture)
  }
  resources <- file.path(fixture, ".artifact-temp/registry-v2")
  for (name in c("policy.json", "unit.json")) {
    .i25_direct(file.path(resources, name), "file")
    stopifnot(identical(.i25_hash(file.path(resources, name)),
                        .i25_hash(file.path(baseline, ".artifact-temp/registry-v2", name))))
  }
  Sys.setenv(DALYCARE_REGISTRY_NUMERIC_POLICY_FILE = file.path(resources, "policy.json"),
             DALYCARE_REGISTRY_UNIT_EVIDENCE_FILE = file.path(resources, "unit.json"))
  executable <- file.path(R.home("bin"), if (.Platform$OS.type == "windows") "Rscript.exe" else "Rscript")
  status <- system2(executable, c("--vanilla", "scripts/upgrade_verified_i24.R",
                                 shQuote(c(run, target, csv, runner))))
  stopifnot(status == 0L)
}
.i25_direct(target, "directory")
updated <- verify_atlas_metadata(file.path(target, "site"), runner)
stopifnot(identical(updated$runner_release, "I25"), isTRUE(updated$synthetic_validation),
          identical(updated$run_id, parent$run_id), identical(updated$parent_build_id, parent$build_id),
          identical(updated$dictionary$sources, parent$dictionary$sources),
          identical(updated$registry$policies, parent$registry$policies),
          .i25_check_inputs(run, hashes))
published_numeric <- function(path) {
  rows <- read_public_table(file.path(path, "site"), "registry_field_summaries")
  stopifnot(length(rows) == 217L, !any(vapply(rows, function(r)
    identical(r$summary_status, "invalid_contract"), logical(1))))
  Filter(function(r) identical(r$kind, "numeric") && identical(r$summary_status, "published"), rows)
}
prior <- published_numeric(run)
current <- published_numeric(target)
stopifnot(length(prior) == 1L, identical(current, prior))
message("Matched fictional unit evidence preserved the reviewed numeric distribution.")
