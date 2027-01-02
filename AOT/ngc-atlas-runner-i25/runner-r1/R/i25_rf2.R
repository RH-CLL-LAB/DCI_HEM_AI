# Future authorised SNOMED CT editions only. Source i25_terminology.R first.
# No automatic loading, network lookup, code conversion or persistence.

i25_rf2_ids <- function(x, description = FALSE) {
  # SCTIDs stay text. The partition identifies concepts (00/10) or descriptions (01/11).
  partition <- if (description) "1" else "0"
  pattern <- paste0("^[1-9](?:[0-9]{2,14}0|[0-9]{7,14}1)", partition, "[0-9]\\z")
  i25_require(is.character(x) && is.null(dim(x)) && !is.object(x) && length(x) > 0L &&
              !anyNA(x) && all(grepl(pattern, x, perl = TRUE)), "Invalid SCTID or partition")

  # Vectorised Verhoeff validation. Only individual digits are converted to integers.
  product <- outer(0:9, 0:9, function(a, b)
    (a + ifelse(a < 5L, b, -b)) %% 5L + 5L * xor(a >= 5L, b >= 5L))
  perm <- 0:9
  n <- nchar(x)
  acc <- integer(length(x))
  for (offset in 0:(max(n) - 1L)) {
    use <- which(n > offset)
    pos <- n[use] - offset
    digit <- as.integer(substr(x[use], pos, pos))
    acc[use] <- product[1L + acc[use] + 10L * perm[digit + 1L]]
    perm <- perm[c(2L, 6L, 8L, 7L, 3L, 9L, 4L, 1L, 10L, 5L)]
  }
  i25_require(all(acc == 0L), "Invalid SCTID check digit")
}

i25_rf2_dates <- function(x, release) {
  dates <- unique(x)
  i25_require(all(grepl("^[1-9][0-9]{7}\\z", dates, perl = TRUE)) &&
              all(format(as.Date(dates, "%Y%m%d"), "%Y%m%d") == dates) &&
              all(as.integer(dates) <= as.integer(release)), "Invalid RF2 effective or release date")
}

i25_rf2_policy <- function(policy, system, edition, release) {
  fields <- c("approved", "offline_only", "licence_verified", "approval_id", "system",
              "edition", "release", "module_ids", "concept_sha256", "description_sha256")
  single <- function(x) is.character(x) && length(x) == 1L && !is.na(x) &&
    !is.object(x) && is.null(dim(x))
  i25_require(is.list(policy) && !is.object(policy) && !anyDuplicated(names(policy)) &&
              setequal(names(policy), fields) && identical(policy$approved, TRUE) &&
              identical(policy$offline_only, TRUE) && identical(policy$licence_verified, TRUE) &&
              single(policy$approval_id) && nzchar(trimws(policy$approval_id)),
              "Explicit offline RF2 approval and verified licence required")
  i25_require(identical(system, "SNOMED-CT") && identical(system, policy$system) &&
              single(edition) && grepl("^[A-Z][A-Z0-9]{1,30}\\z", edition, perl = TRUE) &&
              identical(edition, policy$edition) && single(release) &&
              identical(release, policy$release), "Unapproved system, edition or release")
  i25_rf2_dates(release, release)
  i25_rf2_ids(policy$module_ids)
  i25_require(!anyDuplicated(policy$module_ids), "Duplicate approved module")
  pins <- policy[c("concept_sha256", "description_sha256")]
  i25_require(all(vapply(pins, single, logical(1))) &&
              all(grepl("^[0-9a-f]{64}\\z", unlist(pins), perl = TRUE)) &&
              !identical(pins[[1]], pins[[2]]), "Two distinct SHA-256 pins required")
  invisible(TRUE)
}

# Scope the file reader to the approved entry point.
i25_rf2_lookup <- local({
  read_snapshot <- function(path, pin, schema, policy, concepts = NULL) {
    # Verify and parse the same bytes. In particular do not pass a filename to
    # an importer that might treat it as a URL, shell command or compressed stream.
    size <- file.info(path)$size
    i25_require(is.finite(size) && size > 0 && size <= 768 * 1024^2, "Missing or oversized RF2 file")
    input <- file(path, open = "rb", raw = TRUE)
    bytes <- tryCatch(readBin(input, "raw", size + 1), finally = close(input))
    i25_require(length(bytes) == size &&
                identical(digest::digest(bytes, algo = "sha256", serialize = FALSE), pin),
                "RF2 checksum mismatch")
    stream <- rawConnection(bytes, open = "rb")
    on.exit(close(stream))
    lines <- function(n) withCallingHandlers(
      readLines(stream, n = n, encoding = "UTF-8", warn = TRUE),
      warning = function(w) stop("Malformed RF2 stream", call. = FALSE))
    i25_require(identical(lines(1L), paste(schema, collapse = "\t")), "Invalid RF2 header")
    description <- !is.null(concepts)
    chunks <- list()
    identifiers <- list()
    modules <- character()
    repeat {
      text <- lines(50000L)
      if (!length(text)) break
      i25_require(all(validUTF8(text)), "Invalid UTF-8 in RF2")
      # Appending a marker preserves any extra trailing empty column in strsplit.
      fields <- strsplit(paste0(text, "\t!"), "\t", fixed = TRUE)
      i25_require(all(lengths(fields) == length(schema) + 1L), "Invalid RF2 row width")
      m <- matrix(unlist(fields, use.names = FALSE), nrow = length(text), byrow = TRUE)
      colnames(m) <- c(schema, "marker")
      i25_rf2_ids(m[, "id"], description)
      i25_rf2_dates(m[, "effectiveTime"], policy$release)
      i25_require(all(m[, "active"] %in% c("0", "1")) &&
                  all(m[, "moduleId"] %in% policy$module_ids), "Invalid RF2 activity or module")
      modules <- union(modules, unique(m[, "moduleId"]))
      identifiers[[length(identifiers) + 1L]] <- m[, "id"]
      if (description) {
        i25_require(all(m[, "languageCode"] == "en") &&
                    all(m[, "typeId"] %in% c("900000000000003001", "900000000000013009")) &&
                    all(m[, "caseSignificanceId"] %in% c("900000000000448009", "900000000000017005",
                                                        "900000000000020002")) &&
                    all(nzchar(trimws(m[, "term"]))) &&
                    !any(grepl("[[:cntrl:]]", m[, "term"])), "Invalid English RF2 description")
        owner <- match(m[, "conceptId"], concepts[, "id"])
        i25_require(!anyNA(owner), "Orphan RF2 description")
        fsn <- m[, "active"] == "1" & m[, "typeId"] == "900000000000003001" &
               concepts[owner, "active"] == "1"
        i25_require(all(m[fsn, "moduleId"] == concepts[owner[fsn], "moduleId"]),
                    "Active FSN and concept modules differ")
        kept <- m[fsn, c("conceptId", "term", "effectiveTime"), drop = FALSE]
      } else {
        i25_require(all(m[, "definitionStatusId"] %in% c("900000000000074008", "900000000000073002")),
                    "Invalid RF2 definition status")
        kept <- m[, c("id", "active", "moduleId", "effectiveTime"), drop = FALSE]
      }
      chunks[[length(chunks) + 1L]] <- kept
    }
    i25_require(length(chunks) > 0L && setequal(modules, policy$module_ids) &&
                !anyDuplicated(unlist(identifiers, use.names = FALSE)),
                "Missing module, empty snapshot or repeated RF2 identifier")
    do.call(rbind, chunks)
  }

  function(directory, policy, system, edition, release, codes) {
    i25_rf2_policy(policy, system, edition, release)
    i25_rf2_ids(codes)
    i25_require(is.character(directory) && length(directory) == 1L && !is.na(directory) &&
                !is.object(directory) && !grepl("[[:cntrl:]]", directory), "Local RF2 folder required")
    directory <- chartr("\\", "/", directory)
    local_path <- if (.Platform$OS.type == "windows") "^[A-Za-z]:/[^/:][^:]*$" else "^/[^/].*$"
    i25_require(grepl(local_path, directory) && !grepl("(^|/)\\.\\.?(/|$)", directory) &&
                dir.exists(directory), "Absolute local RF2 folder required")
    suffix <- paste0("_", edition, "_", release, ".txt")
    common <- c("id", "effectiveTime", "active", "moduleId")
    concept <- read_snapshot(file.path(directory, paste0("sct2_Concept_Snapshot", suffix)),
                            policy$concept_sha256, c(common, "definitionStatusId"), policy)
    fsn <- read_snapshot(file.path(directory, paste0("sct2_Description_Snapshot-en", suffix)),
                        policy$description_sha256,
                        c(common, "conceptId", "languageCode", "typeId", "term", "caseSignificanceId"),
                        policy, concept)
    active <- concept[, "active"] == "1"
    i25_require(any(active) && !anyDuplicated(fsn[, "conceptId"]) &&
                setequal(concept[active, "id"], fsn[, "conceptId"]),
                "Every active concept needs one active English FSN")
    ix <- match(codes, concept[, "id"])
    hit <- match(codes, fsn[, "conceptId"])
    ix[is.na(hit)] <- NA_integer_
    data.frame(system = system, edition = edition, release = release, code = unname(codes),
               state = ifelse(is.na(hit), "unresolved", "defined"),
               label = fsn[hit, "term"], module_id = concept[ix, "moduleId"],
               concept_effective = concept[ix, "effectiveTime"], fsn_effective = fsn[hit, "effectiveTime"],
               observation = "not_collected", revision = i25_hash(policy),
               stringsAsFactors = FALSE, row.names = NULL)
  }
})
