# Scoped project display rule, independent of the historical three-agent transcript.
i25_project_pin <- function() "55909c97c233fffcce4965a30c2256dc6aa511bb92887aedffee059f5fcd1dae"
i25_project_reader_pin <- function() "1f3313039d1843c6ee4cf6eac7b5a5c143864d1f89543147f65292ac8d17d4e8"

i25_open_project <- function(root=".") {
  previous <- i25_open_resolved(root)
  folder <- file.path(root,"config","i25-project")
  manifest <- file.path(folder,"manifest.json")
  decision <- file.path(folder,"decision.json")
  file <- file.path(folder,"definitions.csv")
  i25_require(identical(i25_sha(manifest),i25_project_pin()),"Unverified project release")
  meta <- jsonlite::fromJSON(manifest)
  i25_require(identical(meta$schema,"i25.exact-reference.3") &&
              identical(meta$previous,i25_resolved_pin()) && identical(meta$editions,previous$manifest$editions) &&
              identical(meta$local_mapping,"unapproved") && identical(meta$observations,"not_collected") &&
              identical(i25_sha(decision),meta$decision_sha256) && identical(i25_sha(file),meta$csv_sha256),
              "Unverified display decision")
  rule <- jsonlite::fromJSON(decision)
  d <- i25_read_text(file)
  row <- d[d$system=="DK-PATO" & d$code=="FE14K0",]
  control <- d[d$system=="DK-PATO" & d$code=="FE13M0",]
  i25_require(identical(i25_sha(manifest),i25_project_pin()) && identical(i25_sha(decision),meta$decision_sha256) &&
    identical(i25_sha(file),meta$csv_sha256) && nrow(d)==meta$eligible && all(d$disposition=="display") &&
    nrow(row)==1L && nrow(control)==1L && row$source_row=="797" && control$source_row=="572" &&
    identical(row$edition,rule$edition) && identical(row$start,rule$effective_from) &&
    identical(row$end,rule$effective_to) && identical(row$full,"") && nzchar(row$notice) &&
    identical(row$label,"CSF1R mutation ikke p\u00e5vist") &&
    identical(control$label,"CEBPA mutation ikke p\u00e5vist") &&
    identical(rule$records$label,c(row$label,control$label)),"Unexpected project display scope")
  rm(d)
  lookup <- function(system,edition,code,day=NULL){
    # Respect all release-2 scope checks, date requirements, interval boundaries and unknown states.
    x <- previous$lookup(system,edition,code,day)
    ix <- which(x$system=="DK-PATO" & x$edition==rule$edition & x$code==row$code &
                x$state=="held" & x$reason=="conflicting_markers")
    if(length(ix)){
      dates <- rep_len(day,length(code))[ix]
      i25_require(!is.null(day) && all(dates>=row$start & dates<=row$end),"Unverified project interval")
      for(name in c("source_row","start","end","label","full","axis","unit","context","reason","notice"))
        x[[name]][ix] <- row[[name]]
      x$state[ix] <- "defined"
      x$warning[ix] <- "project_confirmed_short_text"
    }
    x
  }
  lockEnvironment(environment(lookup),bindings=TRUE)
  list(lookup=lookup,manifest=meta)
}

i25_stage_project <- function(root,stage,pin,synthetic,origin) {
  i25_require(isTRUE(synthetic) && identical(origin,"offline_rebuild") &&
              identical(pin,i25_project_pin()),"Project lookup only for verified offline upgrades")
  verified <- i25_open_project(root)$manifest
  # The previous generation is staged in a fresh temporary directory. Replace only the
  # five files whose digests changed, without touching any earlier site or reference.
  i25_stage_reference(root,stage,i25_resolved_pin(),synthetic,origin)
  target <- file.path(stage,"reference")
  from <- file.path(root,"config","i25-project","web")
  old <- jsonlite::fromJSON(file.path(target,"manifest.json"),simplifyVector=FALSE)
  file <- file.path(from,"manifest.json")
  i25_require(identical(i25_sha(file),i25_project_reader_pin()),"Untrusted project assets")
  nextset <- jsonlite::fromJSON(file,simplifyVector=FALSE)
  i25_require(identical(nextset$pack,pin) && identical(names(old$files),names(nextset$files)) &&
    nextset$max_exact<=524288,"Bad project inventory")
  changed <- names(nextset$files)[vapply(names(nextset$files),function(k)
    !identical(nextset$files[[k]],old$files[[k]]),logical(1))]
  i25_require(length(changed)==4L && all(c("index.html","index.js","reader.js") %in% changed) &&
              sum(grepl("^data/p[0-9]+[.]js$",changed))==1L,"Review unanticipated reference changes")
  for(k in c(changed,"manifest.json")){
    expected <- if(k=="manifest.json") i25_project_reader_pin() else nextset$files[[k]]
    src <- file.path(from,k)
    dest <- file.path(target,k)
    i25_require(identical(i25_sha(src),expected) && file.copy(src,dest,overwrite=TRUE) &&
                identical(i25_sha(dest),expected),"Project asset mismatch")
  }
  invisible(verified)
}
