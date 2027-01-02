# Exact reference lookup only. No local field or observation authorisation.
# Source R/i25_terminology.R first. The approved I24 dictionaries are never overwritten.
i25_reference_digest <- function() "c0c6961d42152848b63ee83ae6b5bd9698415df73c77a28d12e34c66a8da156a"

i25_open_definitions <- function(root=".") {
  path <- file.path(root, "config", "i25-reference")
  manifest <- file.path(path, "manifest.json")
  datafile <- file.path(path, "definitions.csv")
  i25_require(identical(i25_sha(manifest), i25_reference_digest()), "Unrecognised reference release")
  meta <- jsonlite::fromJSON(manifest)
  i25_require(identical(meta$schema, "i25.exact-reference.1") &&
              identical(meta$local_mapping, "unapproved") &&
              identical(meta$observations, "not_collected") &&
              identical(i25_sha(datafile), meta$csv_sha256), "Unverified reference data")
  d <- i25_read_text(datafile)
  i25_contract(d, c("system","edition","source_row","code","start","end","label","full",
                    "axis","unit","context","disposition","reason"))
  i25_require(identical(i25_sha(datafile), meta$csv_sha256) &&
              identical(i25_sha(manifest), i25_reference_digest()), "Reference changed while reading")
  eligible <- d$disposition == "display"
  i25_require(nrow(d) == meta$rows && sum(eligible) == meta$eligible &&
              all(d$disposition %in% c("display","hold")) &&
              all(nzchar(d$label)==eligible & nzchar(d$full)==eligible & nzchar(d$reason)!=eligible) &&
              all(d$system %in% names(meta$editions)) &&
              all(d$edition == unlist(meta$editions)[d$system]) &&
              !anyDuplicated(i25_key(d$system,d$source_row)), "Inconsistent pack")
  lab <- d$system=="IFCC-NPU"
  i25_require(!anyDuplicated(d$code[lab]) && all(d$end[lab]=="") &&
              all(nzchar(d$start[!lab]) & d$start[!lab]<=d$end[!lab]), "Invalid date applicability")
  # Sort intervals and keep exact keys. A gap must remain a gap.
  key <- i25_key(d$system,d$edition,d$code)
  ix <- order(key,d$start,method="radix")
  a <- head(ix,-1L); b <- tail(ix,-1L)
  i25_require(!any(key[a]==key[b] & d$end[a]>=d$start[b]), "Conflicting reference intervals")
  lookup <- function(system, edition, code, day=NULL) {
    i25_require(is.character(system) && length(system)==1L && !is.na(system) &&
                system %in% names(meta$editions) && identical(edition, meta$editions[[system]]),
                "Specify the exact supported system and edition")
    n <- length(code)
    i25_require(is.character(code) && n > 0L && !anyNA(code) && all(nzchar(code)),
                "Use literal text identifiers")
    if(!is.null(day)) {
      i25_require(is.character(day) && length(day) %in% c(1L,n) && !anyNA(day) &&
                  all(grepl("^[0-9]{4}-[0-9]{2}-[0-9]{2}$",day)) &&
                  all(format(as.Date(day,"%Y-%m-%d"),"%Y-%m-%d")==day), "Invalid date")
      day <- rep_len(day,n)
    }
    # No key transformations, replacement chains, inferred axes, date defaults or unit pooling.
    wanted <- i25_key(system,edition,code)
    pos <- match(wanted,key[ix])
    hit <- ix[pos]
    state <- rep("unresolved",n)
    state[!is.na(hit)] <- "defined"
    if(system=="IFCC-NPU") {
      state[code=="NPU63013"] <- "retired_in_labterm"
      if(!is.null(day)) state[!is.na(hit)] <- "snapshot_only"
    } else if(is.null(day)) {
      state[!is.na(hit)] <- "date_required"
    } else {
      repeat {
        past <- which(!is.na(hit) & d$end[hit]<day)
        if(!length(past)) break
        pos[past] <- pos[past]+1L
        next_hit <- ix[pos[past]]
        next_hit[is.na(next_hit) | key[next_hit]!=wanted[past]] <- NA_integer_
        hit[past] <- next_hit
      }
      state[which(state=="defined" & (is.na(hit) | d$start[hit]>day))] <- "outside_interval"
    }
    held <- which(state=="defined" & !eligible[hit])
    state[held] <- "held"
    reason <- rep("",n)
    reason[held] <- d$reason[hit[held]]
    visible <- state=="defined"
    data <- d[replace(hit,!visible,NA_integer_),c("source_row","start","end","label","full","axis","unit","context")]
    rownames(data) <- NULL
    data[is.na(data)] <- ""
    warning <- rep("", n)
    warning[data$context=="yes"] <- "context_required"
    if(system=="IFCC-NPU") warning[visible & nchar(code)==7L] <- "literal_short_identifier"
    data.frame(system=system,edition=edition,code=code,state=state,reason=reason,data,
               warning=warning,observation="not_collected",local_mapping="unapproved",
               stringsAsFactors=FALSE,check.names=FALSE)
  }
  # The closure retains one checked in-memory copy for an entire run.
  lockEnvironment(environment(lookup), bindings=TRUE)
  list(lookup=lookup, manifest=meta)
}
