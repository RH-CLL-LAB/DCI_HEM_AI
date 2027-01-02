# Run from runner-r1 with Rscript --vanilla scripts/run_source_tests.R.
# This suite is for a clean source checkout. Never use it to qualify a release.
if (length(commandArgs(trailingOnly = TRUE))) stop("No input paths are accepted.")
packs <- file.path("config", c("i25-reference", "i25-resolved", "i25-project"))
if (any(file.exists(c(packs, file.path("..", "reference-work", "review"))))) {
  stop("Reference or review material is present. Use the full scripts/run_tests.R suite.")
}

# Keep both lists explicit so a missing test or an unclassified addition fails CI.
standalone <- c(
  "i24-permissions", "i24-review", "manual-file-status", "metadata-export",
  "metadata-projection", "metadata-registry", "runner-unbound-pathology",
  paste0("i25-", c(
    "census-disclosure", "code-guards", "code-parity", "conflicting-votes",
    "controls", "curation", "discovery", "field-privacy", "field-screen",
    "fields", "hold", "measurements", "nearest-rank", "pilot", "rf2",
    "round", "scan", "terminology", "upgrade"
  ))
)
full_only <- paste0("i25-", c("project", "readiness", "reference", "reference-fields",
                            "resolved", "site-integrity"))
test_files <- function(ids) paste0("test-", ids, ".R")
found <- list.files("tests", pattern = "^test-.*[.]R$")
if (!setequal(found, test_files(c(standalone, full_only)))) {
  stop("Unexpected R test inventory. Check the source checkout and the two suite lists.")
}
if (!requireNamespace("fs", quietly = TRUE)) stop("Install fs for the upgrade checks.")

# Isolate mock bindings, temporary options and DBI test methods in child sessions.
exe <- file.path(R.home("bin"), if (.Platform$OS.type == "windows") "Rscript.exe" else "Rscript")
programs <- c("source-absence.R", test_files(standalone))
cat("Full suite only (requires packs, review records or reader inventories):\n",
    paste(test_files(full_only), collapse = ", "), "\n")
failed <- character()
for (program in programs) {
  cat("Running", program, "\n")
  status <- system2(exe, c("--vanilla", shQuote(file.path("tests", program))))
  if (!identical(status, 0L)) failed <- c(failed, program)
}
if (length(failed)) stop("Failed source tests: ", paste(failed, collapse = ", "), call. = FALSE)
cat(length(programs), "source-only R programs passed. Release readiness was not evaluated.\n")
