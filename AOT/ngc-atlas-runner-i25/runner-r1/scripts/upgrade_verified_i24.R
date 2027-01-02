# Offline, synthetic-only, side-by-side upgrade. Run from a trusted I25 runner.
# The independently trusted inventory must predate the upgrade. This script
# never creates one from whatever files happen to be present at upgrade time.
.i25_require <- function(ok, message) {
  if (!isTRUE(ok)) stop(message, call. = FALSE)
}

.i25_absolute <- function(path) {
  .i25_require(is.character(path) && length(path) == 1L && !is.na(path) && nzchar(path) &&
                 !grepl("(^|[/\\\\])[.][.]([/\\\\]|$)|[[:cntrl:]]", path),
               "Use a direct local path without parent traversal.")
  clean <- as.character(fs::path_abs(path))
  .i25_require(!grepl("^//|:|[. ](/|$)", sub("^[A-Za-z]:/", "/", clean)),
               "Use ordinary local paths without aliases.")
  clean
}

# Inspect each component without following links. Canonical matching also
# catches Windows short-name aliases. Existing files must have one link.
.i25_direct <- function(path, type) {
  parent <- as.character(fs::path_dir(path))
  if (parent != path) .i25_direct(parent, "directory")
  info <- fs::file_info(path, follow = FALSE)
  .i25_require(info$type == type && (type != "file" || info$hard_links == 1) &&
                 tolower(as.character(fs::path_real(path))) == tolower(path),
               "Missing, linked or aliased upgrade path.")
  invisible(path)
}

.i25_new_destination <- function(path) {
  .i25_direct(dirname(path), "directory")
  .i25_require(grepl("^[A-Za-z0-9_][A-Za-z0-9_.-]*$", basename(path)) &&
                 !grepl("^(con|prn|aux|nul|com[0-9]|lpt[0-9])([.]|$)", basename(path), ignore.case = TRUE) &&
                 is.na(fs::file_info(path, follow = FALSE)$type) &&
                 !tolower(basename(path)) %in% tolower(basename(fs::dir_ls(dirname(path), all = TRUE))),
               "Choose a new, unused destination name.")
}

.i25_upgrade_paths <- function(source_run, destination, inventory) {
  .i25_require(requireNamespace("fs", quietly = TRUE), "The optional upgrade script requires fs.")
  paths <- lapply(list(source = source_run, destination = destination, inventory = inventory),
                  .i25_absolute)
  .i25_direct(paths$source, "directory")
  .i25_direct(paths$inventory, "file")
  .i25_new_destination(paths$destination)
  normalized <- paste0(tolower(unlist(paths)), "/")
  for (i in seq_along(normalized))
    .i25_require(!any(startsWith(normalized[-i], normalized[i])), "Upgrade paths overlap.")
  paths
}

.i25_hash <- function(path) {
  size <- file.info(path)$size
  .i25_require(is.finite(size) && size >= 0 && size <= 67108864,
               "Missing or oversized retained file.")
  bytes <- readBin(path, "raw", n = size)
  .i25_require(length(bytes) == size, "Incomplete retained file read.")
  digest::digest(bytes, algo = "sha256", serialize = FALSE)
}

.i25_inventory <- function(path) {
  .i25_require(file.info(path)$size <= 1048576, "Oversized inventory.")
  inventory <- withCallingHandlers({
    widths <- utils::count.fields(path, sep = ",", quote = '"', comment.char = "",
                                   blank.lines.skip = FALSE)
    .i25_require(all(widths == 2L), "Malformed inventory records.")
    utils::read.csv(path, stringsAsFactors = FALSE, check.names = FALSE, fill = FALSE,
                    colClasses = "character", fileEncoding = "UTF-8")
  }, warning = function(w) stop("Malformed inventory.", call. = FALSE))
  .i25_require(identical(names(inventory), c("relative_path", "sha256")) && !anyNA(inventory),
               "Expected inventory columns relative_path and sha256.")
  names <- inventory$relative_path
  required <- c("outputs/atlas_build_context.json", "outputs/output_manifest.csv",
                "site/public-manifest.json")
  .i25_require(all(required %in% names) && !anyDuplicated(tolower(names)) &&
                 all(grepl("^(outputs/([A-Za-z0-9_-][A-Za-z0-9_.-]*/)*[A-Za-z0-9_-][A-Za-z0-9_.-]*|site/public-manifest[.]json)$", names)) &&
                 !any(grepl("[.](/|$)", names)) && all(grepl("^[0-9a-f]{64}$", inventory$sha256)),
               "Invalid or incomplete trusted inventory.")
  setNames(inventory$sha256, names)
}

# Recurse only into directories identified without following symlinks.
.i25_regular_files <- function(directory) {
  .i25_direct(directory, "directory")
  walk <- function(path) {
    children <- fs::dir_ls(path, all = TRUE, recurse = FALSE)
    info <- fs::file_info(children, follow = FALSE)
    .i25_require(all(info$type %in% c("file", "directory")) &&
                   all(info$hard_links[info$type == "file"] == 1),
                 "Linked or special file in upgrade tree.")
    dirs <- children[info$type == "directory"]
    files <- as.character(children[info$type == "file"])
    for (child in dirs) {
      .i25_require(tolower(as.character(fs::path_real(child))) == tolower(child),
                   "Aliased directory in upgrade tree.")
      files <- c(files, walk(child))
    }
    files
  }
  substring(walk(directory), nchar(directory) + 2L)
}

.i25_check_inputs <- function(run, hashes) {
  expected <- hashes[startsWith(names(hashes), "outputs/")]
  paths <- paste0("outputs/", .i25_regular_files(file.path(run, "outputs")))
  .i25_require(setequal(paths, names(expected)), "Retained output inventory differs.")
  for (relative in names(expected))
    .i25_require(identical(.i25_hash(file.path(run, relative)), expected[[relative]]),
                 "Retained input checksum mismatch.")
  invisible(TRUE)
}

.i25_verified_parent <- function(paths, hashes, project_root) {
  site <- file.path(paths$source, "site")
  assets <- .i25_regular_files(site)
  .i25_require("public-manifest.json" %in% assets &&
                 identical(.i25_hash(file.path(site, "public-manifest.json")),
                           hashes[["site/public-manifest.json"]]), "Untrusted parent site manifest.")
  parent <- verify_atlas_metadata(site, project_root)
  manifest <- jsonlite::fromJSON(file.path(site, "public-manifest.json"), simplifyVector = FALSE)
  declared <- vapply(manifest$files, function(x) x$path, character(1))
  .i25_require(setequal(assets, c(declared, "public-manifest.json")),
               "Unexpected parent site file.")
  .i25_require(identical(parent$runner_release, "I24") && isTRUE(parent$synthetic_validation) &&
                 is.character(parent$build_id) && length(parent$build_id) == 1L &&
                 grepl("^[a-f0-9]{32}$", parent$build_id), "Expected a verified synthetic I24 site.")
  parent
}

.i25_copy_inputs <- function(paths, stage, hashes, root, parent) {
  registry <- atlas_output_registry(root)
  context <- atlas_read_build_context(paths$source, registry)
  .i25_require(identical(context$run_id, parent$run_id), "Retained context belongs to another run.")
  # Never copy arbitrary saved assets or re-use old absolute path columns.
  # Only registered, non-resource aggregate files and the completion status
  # can accompany the context. Rebuild the internal manifest from this set.
  specs <- Filter(function(s) !isTRUE(s$resource), registry$artifacts)
  allow <- vapply(specs, atlas_bound_source_file, character(1), context = context)
  selected <- intersect(names(hashes), c("outputs/atlas_build_context.json",
                                         "outputs/atlas_completion_summary.csv", allow))
  old_manifest <- utils::read.csv(file.path(paths$source, "outputs/output_manifest.csv"),
                                  colClasses = "character", check.names = FALSE)
  # Completion status is written after I24's internal manifest. It still
  # requires a matching entry in the independent, complete SHA-256 inventory.
  required_paths <- setdiff(selected, "outputs/atlas_completion_summary.csv")
  .i25_require(!anyDuplicated(names(old_manifest)) && "relative_path" %in% names(old_manifest) &&
                 all(required_paths %in% old_manifest$relative_path), "Unbound retained input.")
  for (relative in selected) {
    dest <- file.path(stage, relative)
    dir.create(dirname(dest), showWarnings = FALSE, recursive = TRUE)
    .i25_require(file.copy(file.path(paths$source, relative), dest, overwrite = FALSE) &&
                   identical(.i25_hash(dest), hashes[[relative]]), "Staged input verification failed.")
  }
  selected
}

.i25_rebuild <- function(stage, root, parent, selected) {
  # Same strict hydration and writer as rebuild_atlas_from_outputs.R. Passing
  # the verified parent directly avoids seeding stage with an older website.
  rebuilt <- atlas_payload_from_run_outputs(stage, root)
  .i25_require(identical(rebuilt$payload$run_id, parent$run_id), "Rehydrated run identity differs.")
  inputs <- atlas_context_input_paths(stage, rebuilt$context, root)
  extra <- setdiff(file.path(stage, selected), unlist(inputs, use.names = FALSE))
  if (length(extra)) inputs <- c(inputs, setNames(as.list(extra), paste0("retained_", seq_along(extra))))
  write_static_atlas(stage, rebuilt$payload, project_root = root, output_evidence = rebuilt$tables,
                     manifest_paths = inputs, membership_spec = rebuilt$membership_spec,
                     build_origin = "offline_rebuild", parent_build_id = parent$build_id)
  site <- file.path(stage, "site")
  files <- .i25_regular_files(site)
  .i25_require(!any(grepl("(^|/)(reviewer|questions[.]json|answer-key[.]json)(/|$)", files,
                           ignore.case = TRUE)), "Review material is forbidden in a site.")
  updated <- verify_atlas_metadata(site, root)
  .i25_require(identical(updated$runner_release, "I25") && isTRUE(updated$synthetic_validation) &&
                 identical(updated$run_id, parent$run_id) &&
                 identical(updated$build_origin, "offline_rebuild") &&
                 identical(updated$parent_build_id, parent$build_id) &&
                 !identical(updated$build_id, parent$build_id), "Unexpected upgraded identity.")
  # The runner packages only the verified allowlist, extracts the archive
  # and compares each ZIP member's checksum with the staged site's bytes.
  archive <- atlas_package_site(site)
  .i25_require(setequal(zip::zip_list(archive)$filename, files), "ZIP file set differs from site.")
  invisible(updated$build_id)
}

.i25_rebase_manifest <- function(stage, destination) {
  manifest <- file.path(stage, "outputs/output_manifest.csv")
  rows <- utils::read.csv(manifest, colClasses = "character", check.names = FALSE,
                          na.strings = character())
  local <- rows$artifact_id != "clinical_source_membership"
  .i25_require(all(rows$path[local] == file.path(stage, rows$relative_path[local])),
               "Unexpected staged manifest path.")
  rows$path[local] <- file.path(destination, rows$relative_path[local])
  write_csv(rows, manifest)
}

upgrade_verified_i24 <- function(source_run, destination, inventory, project_root = ".") {
  paths <- .i25_upgrade_paths(source_run, destination, inventory)
  root <- .i25_absolute(project_root)
  .i25_direct(root, "directory")
  original <- Sys.getenv(c("DALYCARE_ATLAS_SOURCE_ONLY", "DALYCARE_SYNTHETIC_VALIDATION"),
                         unset = NA_character_)
  on.exit({
    Sys.unsetenv(names(original))
    if (any(!is.na(original))) do.call(Sys.setenv, as.list(original[!is.na(original)]))
  }, add = TRUE)
  Sys.setenv(DALYCARE_ATLAS_SOURCE_ONLY = "TRUE")
  source(file.path(root, "scripts/run_atlas.R"), encoding = "UTF-8")
  load_atlas_runtime(root)
  source(file.path(root, "R/publication.R"), encoding = "UTF-8")
  source(file.path(root, "scripts/verify_metadata.R"), encoding = "UTF-8")
  hashes <- .i25_inventory(paths$inventory)
  parent <- .i25_verified_parent(paths, hashes, root)
  .i25_check_inputs(paths$source, hashes)
  Sys.setenv(DALYCARE_SYNTHETIC_VALIDATION = "TRUE")
  # Windows tempfile() joins with a backslash even when tmpdir uses forward
  # slashes. Keep one spelling for checks, manifest rebasing and cleanup.
  stage <- .i25_absolute(tempfile(".i25-", tmpdir = dirname(paths$destination)))
  .i25_require(dir.create(stage, mode = "0700"), "Cannot create isolated staging directory.")
  on.exit({
    if (dir.exists(stage) && identical(as.character(fs::path_real(stage)), stage) &&
        identical(dirname(stage), dirname(paths$destination)) && startsWith(basename(stage), ".i25-"))
      unlink(stage, recursive = TRUE)
  }, add = TRUE)
  selected <- .i25_copy_inputs(paths, stage, hashes, root, parent)
  build_id <- .i25_rebuild(stage, root, parent, selected)
  .i25_rebase_manifest(stage, paths$destination)
  .i25_require(identical(.i25_inventory(paths$inventory), hashes), "Inventory changed during upgrade.")
  .i25_require(identical(.i25_hash(file.path(paths$source, "site/public-manifest.json")),
                         hashes[["site/public-manifest.json"]]), "Parent site manifest changed.")
  .i25_check_inputs(paths$source, hashes)
  for (relative in selected)
    .i25_require(identical(.i25_hash(file.path(stage, relative)), hashes[[relative]]),
                 "Retained staged input changed.")
  .i25_new_destination(paths$destination)
  .i25_require(file.rename(stage, paths$destination), "Cannot promote verified upgrade.")
  message("Verified synthetic upgrade from ", parent$build_id, " to ", build_id, ".")
  invisible(paths$destination)
}

if (sys.nframe() == 0L) {
  args <- commandArgs(trailingOnly = TRUE)
  if (!length(args) %in% 3:4)
    stop("Usage: Rscript --vanilla scripts/upgrade_verified_i24.R <source_run> <new_destination> <trusted_inventory.csv> [project_root]", call. = FALSE)
  do.call(upgrade_verified_i24, as.list(args))
}
