# Run from the runner root. No live release files, credentials or patient data.
source("R/i25_terminology.R")
source("R/i25_rf2.R")

local({
  root <- tempfile("fictional-rf2-")
  stopifnot(dir.create(root))
  # All files are disposable fixtures inside this R process's temporary folder.
  paths <- file.path(root, c("sct2_Concept_Snapshot_TEST_20260131.txt",
                             "sct2_Description_Snapshot-en_TEST_20260131.txt"))
  concepts <- c("894567119999999007", "894567129999999103", "894567139999999004")
  missing <- "894567149999999008"
  modules <- c("894567149999999106", "894567159999999109")
  desc <- c("894567119999999011", "894567129999999017", "894567139999999015",
            "894567149999999012", "894567159999999010", "894567119999999114")
  con <- data.frame(id = concepts, effectiveTime = c("20240229", "20250430", "20250901"),
                    active = c("1", "1", "0"), moduleId = modules[c(1, 2, 1)],
                    definitionStatusId = "900000000000074008", stringsAsFactors = FALSE)
  des <- data.frame(id = desc[1:5], effectiveTime = "20251102", active = c("1", "1", "1", "1", "0"),
                    moduleId = modules[c(1, 2, 1, 1, 1)], conceptId = concepts[c(1, 2, 3, 1, 1)],
                    languageCode = "en",
                    typeId = c(rep("900000000000003001", 3), "900000000000013009", "900000000000003001"),
                    term = c("Fictional \"A\" (fixture)", "Fictional \u00c6\u00f8\u00e5 (fixture)",
                             "Inactive concept (fixture)", "A synonym", "Inactive FSN (fixture)"),
                    caseSignificanceId = "900000000000448009", stringsAsFactors = FALSE)
  make <- function(cfile = con, dfile = des) {
    for (i in 1:2) {
      df <- list(cfile, dfile)[[i]]
      text <- c(paste(names(df), collapse = "\t"), do.call(paste, c(df, sep = "\t")))
      writeBin(charToRaw(enc2utf8(paste0(paste(text, collapse = "\r\n"), "\r\n"))), paths[i])
    }
    # The test pins generated fixtures. Production pins must come from the approved record.
    list(approved = TRUE, offline_only = TRUE, licence_verified = TRUE,
         approval_id = "fictional-test-only", system = "SNOMED-CT", edition = "TEST",
         release = "20260131", module_ids = modules, concept_sha256 = i25_sha(paths[1L]),
         description_sha256 = i25_sha(paths[2L]))
  }
  lookup <- function(p, ids = concepts[1L], sys = "SNOMED-CT", edition = "TEST",
                     release = "20260131", folder = root) {
    i25_rf2_lookup(folder, p, sys, edition, release, ids)
  }
  reject <- function(expr, expected) {
    error <- tryCatch({force(expr); NULL}, error = identity)
    if (!inherits(error, "error") || !grepl(expected, conditionMessage(error), fixed = TRUE))
      stop("Expected rejection for ", expected, ", got ", if (is.null(error)) "success" else conditionMessage(error))
  }

  p <- make()
  x <- lookup(p, c(concepts, missing, concepts[1]))
  stopifnot(identical(x$state, c("defined", "defined", "unresolved", "unresolved", "defined")),
            identical(x$label, des$term[c(1, 2, NA_integer_, NA_integer_, 1)]),
            identical(x$code, c(concepts, missing, concepts[1])),
            all(is.na(x$module_id[3:4])), all(x$observation == "not_collected"),
            x$concept_effective[1] == "20240229", x$fsn_effective[1] == "20251102",
            identical(lookup(p)$label, des$term[1]))
  for (flag in c("approved", "offline_only", "licence_verified", "approval_id")) {
    bad <- p
    bad[[flag]] <- if (flag == "approval_id") " " else FALSE
    reject(lookup(bad), "approval")
  }
  reject(lookup(NULL), "approval")
  reject(lookup(p, sys = "DK-PATO"), "Unapproved system")
  reject(lookup(p, edition = "OTHER"), "edition")
  reject(lookup(p, release = "20260130"), "release")
  reject(lookup(p, folder = "https://invalid.example"), "Absolute local")
  reject(lookup(p, folder = "//invalid.example/release"), "Absolute local")
  reject(lookup(p, folder = "../data"), "Absolute local")
  for (bad in list("MZZ999", 123456, "894567119999999008", NA_character_,
                   paste0("0", concepts[1]), desc[1], character(), paste0(concepts[1], "\n")))
    reject(lookup(p, bad), "SCTID")
  reject(lookup(modifyList(p, list(concept_sha256 = "absent"))), "pins")
  for (key in c("concept_sha256", "description_sha256"))
    reject(lookup(modifyList(p, setNames(list(strrep("f", 64)), key))), "checksum")
  reject(lookup(modifyList(p, list(module_ids = modules[1L]))), "module")

  reject(lookup(make(rbind(con, con[1, ]))), "repeated")
  reject(lookup(make(dfile = rbind(des, des[1, ]))), "repeated")
  duplicate <- des[1, ]; duplicate$id <- desc[6]
  reject(lookup(make(dfile = rbind(des, duplicate))), "one active English FSN")
  reject(lookup(make(dfile = des[-1, ])), "one active English FSN")
  reject(lookup(make(cfile = con[, 5:1])), "header")
  reject(lookup(make(cfile = con[0, ])), "empty snapshot")
  reject(lookup(make(dfile = des[0, ])), "empty snapshot")
  change <- function(df, key, value, reason) {
    df[[key]][1] <- value
    reject(lookup(if ("term" %in% names(df)) make(dfile = df) else make(cfile = df)), reason)
  }
  for (df in list(con, des)) {
    change(df, "effectiveTime", "20260201", "date")
    change(df, "effectiveTime", "20250229", "date")
    change(df, "effectiveTime", "", "date")
    change(df, "active", "yes", "activity")
    change(df, "id", "894567119999999008", "SCTID")
  }
  change(con, "definitionStatusId", "unknown", "definition status")
  change(des, "moduleId", modules[2], "modules differ")
  change(des, "conceptId", missing, "Orphan")
  change(des, "active", "0", "one active English FSN")
  change(des, "languageCode", "da", "English RF2")
  change(des, "caseSignificanceId", "", "English RF2")
  change(des, "typeId", "900000000000013009", "one active English FSN")
  change(des, "term", "  ", "English RF2")
  change(des, "term", "a\tb", "row width")
  corrupt <- function(x) {
    out <- file(paths[2], "ab"); on.exit(close(out))
    writeBin(as.raw(x), out)
  }
  p <- make()
  corrupt(c(255, 13, 10))
  p$description_sha256 <- i25_sha(paths[2])
  reject(lookup(p), "UTF-8")
  p <- make()
  corrupt(0)
  p$description_sha256 <- i25_sha(paths[2])
  reject(lookup(p), "Malformed RF2 stream")
  message("I25 fictional RF2 validation passed")
})
