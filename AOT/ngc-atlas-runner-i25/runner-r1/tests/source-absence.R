# Exercise fail-closed paths with temporary fictional files only. Do not stub
# release pins, substitute a reviewer or read a neighbouring review directory.
for (module in c("i25_terminology", "i25_reference_pack", "i25_resolved", "i25_project",
                 "i25_readiness", "i25_reference_bindings", "publication", "metadata_export")) {
  source(file.path("R", paste0(module, ".R")), encoding = "UTF-8")
}
reject <- function(expr, reason) {
  err <- tryCatch({ force(expr); NULL }, error = identity)
  stopifnot(inherits(err, "error"), identical(conditionMessage(err), reason))
}
root <- tempfile("fictional-source-")
stopifnot(dir.create(root))
review <- file.path(root, "review")
stage <- file.path(root, "stage")
stopifnot(dir.create(stage))
missing <- "Invalid reference file size"
untrusted <- "Unrecognised reference release"
bad_review <- "Unverified project review receipt"
openers <- list(i25_open_definitions, i25_open_resolved, i25_open_project)
for (open in openers) reject(open(root), missing)
reject(i25_require_project_review(review), bad_review)
reject(i25_readiness(root, review), bad_review)

# Neither later edition may work without a verified chain of parent editions.
for (edition in c("i25-project", "i25-resolved", "i25-reference")) {
  dir <- file.path(root, "config", edition)
  stopifnot(dir.create(dir, recursive = TRUE))
  writeLines('{"schema":"fictional"}', file.path(dir, "manifest.json"))
  reason <- if (edition == "i25-reference") untrusted else missing
  for (open in openers) reject(open(root), reason)
}
reject(i25_stage_reference(root, stage, i25_resolved_pin(), TRUE, "offline_rebuild"), untrusted)
reject(i25_stage_project(root, stage, i25_project_pin(), TRUE, "offline_rebuild"), untrusted)
reject(i25_stage_project(root, stage, i25_project_pin(), TRUE, "collection"),
       "Project lookup only for verified offline upgrades")
stopifnot(!length(list.files(stage, all.files = TRUE, no.. = TRUE)))

round_dir <- file.path(review, "round-03")
stopifnot(dir.create(round_dir, recursive = TRUE))
reject(i25_require_project_review(review), missing)
writeLines('{"pending":0}', file.path(round_dir, "receipt.json"))
reject(i25_require_project_review(review), bad_review)
reject(i25_readiness(root, review), bad_review)

schemas <- list("FICT-A" = "npu_code", "FICT-B" = "other")
fields <- i25_plan_reference_fields(schemas, c("FICT-A", "FICT-C"), "2027-01-02", root = root)
stopifnot(setequal(fields$source, c("FICT-A", "FICT-C")), all(fields$reference_status == "unbound"),
          all(!fields$collection_authorised), all(fields$observation == "not_collected"))
cat("PASS absent and partial packs, review refusals and unbound field discovery\n")

# Standalone parts of test-i25-site-integrity.R. The full suite separately
# verifies both real reader inventories and cross-edition substitutions.
hash <- strrep("0", 64)
asset <- function(path) list(path = path, sha256 = hash, bytes = 1L)
catalog <- list(build_id = "fictional", run_id = "fixture", build_origin = "offline_rebuild",
                parent_build_id = "parent", terminology = list(snapshot = "FICT", raw_sha256 = hash),
                outcomes = list(collection = "complete", interpretation = "partial", website = "complete"))
manifest <- c(catalog, list(schema_version = 1L, state = "partial", privacy_policy_version = "synthetic",
                            files = list(asset("metadata/catalog.json"), asset("DALYCARE_atlas.html"))))
home <- file.path(stage, "DALYCARE_atlas.html")
writeLines("Synthetic standalone atlas", home)
inconsistent <- "Inconsistent public manifest or reference authority"
stopifnot(atlas_check_site_claims(stage, manifest, catalog))
for (key in c("state", "build_id", "run_id", "parent_build_id", "build_origin")) {
  changed <- manifest
  changed[[key]] <- "stale"
  reject(atlas_check_site_claims(stage, changed, catalog), inconsistent)
}
changed <- manifest
changed$terminology$snapshot <- "stale"
reject(atlas_check_site_claims(stage, changed, catalog), inconsistent)
writeLines('<a id="i25-terminology" href="reference/index.html">Definitions</a>', home)
reject(atlas_check_site_claims(stage, manifest, catalog), inconsistent)
for (path in c("reviewer/other.json", "questions.json", "answer-key.json", "decisions-template.csv",
               "round-03/form.csv", "downloads/next-build.json", "other/votes.csv", "review-items.csv",
               "private/.hidden", "./reference/index.html", "reference/../file.js", "reference//index.html")) {
  reject(atlas_check_public_paths(path), "Unsafe public asset name")
}
reject(atlas_check_public_paths(c("reference/one.js", "Reference/one.js")), "Unsafe public asset name")
stopifnot(atlas_check_public_paths(c("downloads/query_review.csv", "table-descriptors/unreviewed_1.js")))

csv <- file.path(root, "fictional.csv")
keys <- c("first", "second")
check_csv <- function(text, rows, header = keys) {
  writeBin(charToRaw(enc2utf8(text)), csv)
  atlas_check_csv_shape(csv, header, rows, atlas_public_hash(csv))
}
multi <- paste0('\ufeff"first","second"\r\n"multiple,\r\nlines and ""quotes""",2\r\n',
                ',""\r\n"",\r\n,\r\n')
shape <- "Metadata CSV shape mismatch"
stopifnot(check_csv(multi, 4L), check_csv("first,second\n", 0L),
          check_csv('"first"\n""\n', 1L, "first"), check_csv('"NA","a,b"\n1,2\n', 1L, c("NA", "a,b")))
reject(atlas_check_csv_shape(csv, c("NA", "a,b"), 1L, hash), "Metadata CSV mismatch")
reject(check_csv(multi, 5L), shape)
reject(check_csv(multi, 4L, rev(keys)), shape)
for (text in c("first,second\none\n", "first,second\n1,2,3\n", "first,second\n1,\"unfinished\n",
               "first,second\n\n", "")) reject(check_csv(text, 1L), shape)
cat("PASS standalone manifest, path and CSV integrity checks\n")
