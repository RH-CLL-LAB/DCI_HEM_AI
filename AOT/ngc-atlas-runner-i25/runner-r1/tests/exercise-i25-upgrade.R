# Integration check only for the adjacent, freshly generated six-source or
# 73-source synthetic baseline. Never use held or external inputs.
source("scripts/upgrade_verified_i24.R")
source("scripts/verify_metadata.R")
# Negative control. Never inherit a local operator's unit resources.
Sys.unsetenv(c("DALYCARE_REGISTRY_NUMERIC_POLICY_FILE", "DALYCARE_REGISTRY_UNIT_EVIDENCE_FILE"))
args <- commandArgs(trailingOnly = TRUE)
stopifnot(!anyDuplicated(args), all(args %in% c("73", "--verify-existing")))
full <- "73" %in% args
check_only <- "--verify-existing" %in% args
runner <- normalizePath(".", winslash = "/", mustWork = TRUE)
work <- file.path(dirname(runner), "upgrade-test")
baseline <- file.path(dirname(runner), "baseline")
progress <- readLines(file.path(dirname(runner), if (full) "i24-f.log" else "i24-six.log"), warn = FALSE)
stopifnot(any(startsWith(progress, "PASS actual single73 synthetic producer")))
run <- list.dirs(file.path(baseline, ".artifact-temp", if (full) "f" else "s", "runs"), recursive = FALSE)
stopifnot(length(run) == 1L)
run <- .i25_absolute(run)
.i25_direct(run, "directory")
parent <- verify_atlas_metadata(file.path(run, "site"), baseline)
stopifnot(identical(parent$runner_release, "I24"), isTRUE(parent$synthetic_validation),
          length(parent$dictionary$sources) == if (full) 73L else 6L)
if (!dir.exists(work)) stopifnot(dir.create(work))
.i25_direct(work, "directory")
target <- file.path(work, if (full) "upgraded-73" else "upgraded")
csv <- file.path(work, if (full) "trusted-synthetic-73.csv" else "trusted-synthetic.csv")
paths <- c("site/public-manifest.json", paste0("outputs/", .i25_regular_files(file.path(run, "outputs"))))
hashes <- vapply(file.path(run, paths), .i25_hash, "", USE.NAMES = FALSE)
if (!file.exists(csv) && !check_only)
  utils::write.csv(data.frame(relative_path = paths, sha256 = hashes), csv, row.names = FALSE)
stopifnot(identical(.i25_inventory(csv), setNames(hashes, paths)))

if (!check_only) {
  executable <- file.path(R.home("bin"), if (.Platform$OS.type == "windows") "Rscript.exe" else "Rscript")
  status <- system2(executable, c("--vanilla", "scripts/upgrade_verified_i24.R",
                                 shQuote(c(run, target, csv, runner))))
  stopifnot(status == 0L)
}
.i25_direct(target, "directory")
upgraded <- verify_atlas_metadata(file.path(target, "site"), runner)
stopifnot(identical(upgraded$runner_release, "I25"), isTRUE(upgraded$synthetic_validation),
          identical(upgraded$run_id, parent$run_id), identical(upgraded$parent_build_id, parent$build_id),
          identical(upgraded$dictionary$sources, parent$dictionary$sources),
          identical(upgraded$build_origin, "offline_rebuild"), !identical(upgraded$build_id, parent$build_id),
          identical(vapply(file.path(run, paths), .i25_hash, "", USE.NAMES = FALSE), hashes))
count_numeric <- function(catalog, status) sum(vapply(catalog$registry$assessments, function(a)
  identical(a$kind, "numeric") && identical(a$summary_status, status), logical(1)))
stopifnot(count_numeric(parent, "published") == 1L, count_numeric(upgraded, "published") == 0L,
          count_numeric(upgraded, "invalid_contract") == 1L, !length(upgraded$registry$policies))
archive <- file.path(target, "site.zip")
stopifnot(file.exists(archive))
entries <- zip::zip_list(archive)$filename
stopifnot(setequal(entries, .i25_regular_files(file.path(target, "site"))),
          !any(grepl("reviewer/|questions[.]json|answer-key[.]json", entries, ignore.case = TRUE)))
check_member <- function(name) {
  path <- file.path(target, "site", name)
  member <- unz(archive, name, open = "rb")
  on.exit(close(member))
  data <- readBin(member, "raw", n = file.info(path)$size + 1)
  stopifnot(identical(digest::digest(data, algo = "sha256", serialize = FALSE), .i25_hash(path)))
}
for (entry in entries) check_member(entry)
manifest <- utils::read.csv(file.path(target, "outputs/output_manifest.csv"), colClasses = "character")
local_rows <- manifest$artifact_id != "clinical_source_membership"
stopifnot(all(file.exists(manifest$path[local_rows])),
          all(manifest$path[local_rows] == file.path(target, manifest$relative_path[local_rows])))
message("Verified side-by-side upgrade, original inventory, new manifest and ZIP.")
