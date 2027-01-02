source("tests/helper.R")
source("scripts/upgrade_verified_i24.R")
source("R/output_evidence.R")
source("R/utils.R")

local({
  if (!requireNamespace("fs", quietly = TRUE)) {
    message("Optional upgrade checks skipped because fs is unavailable.")
    return(invisible(NULL))
  }
  scratch <- tempfile("i25-validation-")
  dir.create(scratch)
  scratch <- as.character(fs::path_real(scratch))
  on.exit(if (startsWith(basename(scratch), "i25-validation-") &&
              identical(dirname(scratch), as.character(fs::path_real(tempdir()))))
    unlink(scratch, recursive = TRUE))
  run <- file.path(scratch, "original")
  target <- file.path(scratch, "upgraded")
  inventory <- file.path(scratch, "trusted.csv")
  stage <- file.path(scratch, "stage")
  dir.create(file.path(run, "outputs"), recursive = TRUE)
  dir.create(file.path(run, "site"))
  dir.create(stage)
  checks <- function(expr) expect_true(inherits(try(force(expr), silent = TRUE), "try-error"))

  # Only tiny invented records. The dummy site manifest can never pass the
  # real metadata verifier and must therefore block end-to-end promotion.
  context <- "outputs/atlas_build_context.json"
  manifest <- "outputs/output_manifest.csv"
  completion <- "outputs/atlas_completion_summary.csv"
  sources <- "outputs/atlas_sources.csv"
  extra <- "outputs/comment.txt"
  website <- "site/public-manifest.json"
  writeLines('{"schema_version":1,"registry_version":1,"run_id":"SYNTHETIC-FICTION","bindings":[]}',
             file.path(run, context))
  writeLines("{}", file.path(run, website))
  writeLines(c("metric,value", "collection_status,complete"), file.path(run, completion))
  writeLines(c("table_name", "FICT"), file.path(run, sources))
  writeLines("invented unregistered note", file.path(run, extra))
  write_csv(data.frame(artifact_id = c("context", "sources"), relative_path = c(context, sources)),
            file.path(run, manifest))
  relative <- c(context, manifest, sources, completion, extra, website)
  hashes <- vapply(file.path(run, relative), .i25_hash, "", USE.NAMES = FALSE)
  trusted <- data.frame(relative_path = relative, sha256 = hashes)
  write_csv(trusted, inventory)
  paths <- .i25_upgrade_paths(run, target, inventory)
  pinned <- .i25_inventory(inventory)
  expect_equal(pinned, setNames(hashes, relative))
  expect_true(.i25_check_inputs(run, pinned))

  checks(.i25_upgrade_paths(run, run, inventory))
  checks(.i25_upgrade_paths(run, stage, inventory))
  checks(.i25_upgrade_paths(run, file.path(run, "nested"), inventory))
  checks(.i25_upgrade_paths(run, file.path(stage, "..", "sibling"), inventory))
  checks(.i25_upgrade_paths(run, file.path(scratch, "ORIGINAL"), inventory))
  checks(.i25_upgrade_paths(run, file.path(scratch, "CON"), inventory))
  checks(.i25_upgrade_paths(run, target, file.path(run, manifest)))
  checks(.i25_upgrade_paths(run, target, file.path(scratch, "absent.csv")))
  if (.Platform$OS.type != "windows") {
    alias <- file.path(scratch, "alias")
    if (file.symlink(run, alias)) checks(.i25_upgrade_paths(alias, target, inventory))
  }
  linked <- file.path(scratch, "other.csv")
  if (suppressWarnings(file.link(inventory, linked))) {
    checks(.i25_upgrade_paths(run, target, linked))
    unlink(linked)
  }
  malformed <- file.path(scratch, "malformed.csv")
  for (bad in list(rbind(trusted, trusted[1, ]), trusted[-1, ], trusted[-nrow(trusted), ],
                   transform(trusted, sha256 = "bad"),
                   transform(trusted, relative_path = ifelse(relative_path == extra,
                                                              "outputs/../elsewhere", relative_path)),
                   transform(trusted, relative_path = ifelse(relative_path == extra,
                                                              "reviewer/test.txt", relative_path)),
                   cbind(trusted, column = "extra"))) {
    write_csv(bad, malformed)
    checks(.i25_inventory(malformed))
  }
  additional <- file.path(run, "outputs/not-in-inventory.csv")
  writeLines("extra", additional)
  checks(.i25_check_inputs(run, pinned))
  unlink(additional)
  writeLines("changed", file.path(run, sources))
  checks(.i25_check_inputs(run, pinned))
  writeLines(c("table_name", "FICT"), file.path(run, sources))

  parent <- list(run_id = "SYNTHETIC-FICTION")
  checks(.i25_copy_inputs(paths, stage, pinned, ".", list(run_id = "UNRELATED")))
  selected <- .i25_copy_inputs(paths, stage, pinned, ".", parent)
  expect_true(setequal(selected, c(context, sources, completion)))
  expect_true(setequal(.i25_regular_files(stage), selected))
  expect_false(file.exists(file.path(stage, extra)))
  rows <- data.frame(artifact_id = c("source", "clinical_source_membership"),
                     relative_path = c(sources, "project-resource"),
                     path = c(file.path(stage, sources), "project-resource"))
  write_csv(rows, file.path(stage, manifest))
  .i25_rebase_manifest(stage, target)
  rebased <- utils::read.csv(file.path(stage, manifest))
  expect_equal(rebased$path, c(file.path(target, sources), "project-resource"))
  checks(.i25_rebase_manifest(stage, target))

  before <- Sys.getenv(c("DALYCARE_ATLAS_SOURCE_ONLY", "DALYCARE_SYNTHETIC_VALIDATION"), unset = NA)
  checks(upgrade_verified_i24(run, target, inventory))
  # Exercise cleanup after copying by forcing a synthetic writer failure.
  # The overrides are scoped to this test, leaving the CLI untouched.
  isolated <- new.env(parent = environment(upgrade_verified_i24))
  isolated$.i25_verified_parent <- function(...) parent
  isolated$.i25_rebuild <- function(stage, ...) {
    stopifnot(identical(stage, as.character(fs::path_real(stage))),
              file.exists(file.path(stage, sources)))
    isolated$reached_writer <- TRUE
    stop("Simulated writer failure")
  }
  attempt <- upgrade_verified_i24
  environment(attempt) <- isolated
  checks(attempt(run, target, inventory))
  expect_true(isolated$reached_writer)
  expect_equal(before, Sys.getenv(names(before), unset = NA))
  expect_false(file.exists(target))
  expect_false(any(startsWith(list.files(scratch, all.files = TRUE), ".i25-")))
  expect_true(.i25_check_inputs(run, pinned))
  expect_equal(.i25_hash(file.path(run, website)), pinned[[website]])
  message("I25 upgrade controls passed on fictional inputs.")
})
