# I25 offline terminology. No connectors or calls to remote services.
# Decimal text is split before conversion to double. A nonzero fractional
# digit must raise the floor even when the fraction is below a floating ULP.
.i25_decimal_ceiling <- function(x) {
  if (length(x)!=1L || is.object(x) || !is.null(dim(x)) || is.na(x)) return(Inf)
  if (is.numeric(x)) return(if (is.finite(x) && x>=1) ceiling(x) else Inf)
  if (!is.character(x) || nchar(x,type="bytes")>128L ||
      !grepl("^[0-9]+([.][0-9]+)?\\z",x,perl=TRUE)) return(Inf)
  pieces <- strsplit(x,".",fixed=TRUE)[[1L]]
  whole <- suppressWarnings(as.numeric(pieces[1L]))
  if (!is.finite(whole) || whole<1 || whole>.Machine$integer.max) return(Inf)
  whole + as.integer(length(pieces)==2L && grepl("[1-9]",pieces[2L]))
}
.i25_threshold_k <- function(k) {
  if (!is.numeric(k) || is.object(k) || !is.null(dim(k)) || length(k)!=1L ||
      !is.finite(k) || k!=floor(k) || k<5) return(Inf)
  max(k,.i25_decimal_ceiling(Sys.getenv("DALYCARE_MIN_CELL_COUNT","5")))
}

# Separate from the input rule and the observations. These two fixture
# snapshots have a fixed grain, independent identity roster and one period.
# A future adapter needs its own trusted control totals and source manifest.
.i25_code_census_ok <- function(rows,rule) {
  if (!identical(nrow(rows),1000L) || !isTRUE(rule$expected_rows==1000L) ||
      !all(c("record_id","person_id","event_day") %in% names(rows))) return(FALSE)
  pos <- match(rows[["record_id"]],sprintf("R-%04d",seq_len(1000L)))
  if (anyNA(pos) || anyDuplicated(pos)) return(FALSE)
  roster <- c(rep(1:100,6L),51:300,51:200)
  offset <- if (identical(rule$source,"FICT-SECOND")) 300L else 0L
  identical(unname(rows[["person_id"]]),sprintf("P-%03d",roster[pos]+offset)) &&
    identical(unname(rows[["event_day"]]),rep("2024-06-01",1000L))
}
# The identifier, the local interpretation and evidence of use have separate authority.
i25_require <- function(condition, reason) {
  if (!isTRUE(condition)) stop(reason, call. = FALSE)
}
i25_sha <- function(path) {
  n <- file.info(path)$size
  i25_require(is.finite(n) && n>=0 && n<=256*1024^2,"Invalid reference file size")
  con <- file(path,"rb"); on.exit(close(con))
  data <- readBin(con,"raw",n)
  i25_require(length(data)==n,"Incomplete reference file")
  digest::digest(data,algo="sha256",serialize=FALSE)
}
i25_hash <- function(x) digest::digest(enc2utf8(as.character(jsonlite::toJSON(
  x, auto_unbox=TRUE, null="null", na="null", digits=NA, dataframe="rows"))),
  algo="sha256", serialize=FALSE)
i25_read_text <- function(path) {
  x <- utils::read.csv(path, fileEncoding="UTF-8", check.names=FALSE, colClasses="character",
                       stringsAsFactors=FALSE, row.names=NULL, na.strings=NULL, comment.char="", fill=FALSE)
  i25_require(!anyDuplicated(names(x)), "Duplicate columns")
  x
}
i25_contract <- function(x, fields) {
  i25_require(is.data.frame(x) && identical(names(x),fields) && all(vapply(x,function(v)
                is.character(v) && is.null(dim(v)) && length(v)==nrow(x),logical(1))) &&
              !anyNA(x), "Invalid all-text contract")
  invisible(x)
}
i25_key <- function(...) {
  # Length-prefix each string. Empty strings, separators and leading zeroes stay distinct.
  parts <- list(...)
  i25_require(all(vapply(parts,function(z)is.character(z) && !anyNA(z),logical(1))),"Text identity required")
  do.call(paste0,lapply(parts,function(z) paste0(nchar(enc2utf8(z),type="bytes"),":",z)))
}
i25_discover_fields <- function(schemas, selected) {
  # No value or row-count callback. Accept only the supplied column names.
  i25_require(is.list(schemas) && !is.data.frame(schemas) && length(names(schemas))==length(schemas) &&
              !anyNA(names(schemas)) && all(nzchar(trimws(names(schemas)))) &&
              !anyDuplicated(names(schemas)) && is.character(selected) && is.null(dim(selected)) &&
              !anyNA(selected) && !anyDuplicated(selected) && all(nzchar(trimws(selected))) && length(selected)>0,
              "Ambiguous source selection")
  do.call(rbind, lapply(sort(selected,method="radix"),function(s) {
    fields <- schemas[[s, exact=TRUE]]
    i25_require(is.null(fields) || (is.character(fields) && is.null(dim(fields)) && !anyNA(fields) &&
                !anyDuplicated(fields) && all(nzchar(trimws(fields)))),"Expected field names only")
    # Match tokens in a separate string. Never rewrite a source field or a literal code.
    # In particular "batch" contains "atc" and "candidate" contains "date".
    roles <- c(laboratory="(^|_)npu([0-9]+|kode|code)?(_|$)|analyse_?kode|analysis_?code|lab_?code",
      diagnosis="diagnos|(^|_)diag(_|$|type)|(^|_)icd([0-9]+|kode|code)?(_|$)",
      procedure="proced|(^|_)sks([0-9]+|kode|code)?(_|$)", pathology="snomed|morfolog|morpholog",
      medication="(^|_)atc([0-9]+|kode|code)?(_|$)|drug_?code|varenummer",
      candidate="code|kode|klassifikation|classification")
    if(is.null(fields)) fields <- character()
    fields <- sort(unname(fields),method="radix")
    tokens <- gsub("([A-Z]+)([A-Z][a-z])","\\1_\\2",fields,perl=TRUE)
    tokens <- gsub("([a-z0-9])([A-Z])","\\1_\\2",tokens,perl=TRUE)
    tokens <- tolower(gsub("[^[:alnum:]]+","_",tokens))
    role <- vapply(tokens,function(f) {
      if(grepl("(^|_)(date|dato|time|datetime|timestamp)(_|$)|_(text|name|tekst|navn)$|(code|kode|snomed|npu)(date|dato|time|timestamp|name|text)$",f))
        return("")
      possible <- names(roles)[vapply(roles,grepl,logical(1),x=f)]
      specific <- setdiff(possible,"candidate")
      if(length(specific)==1L) specific else if(length(possible)) "candidate" else ""
    },character(1),USE.NAMES=FALSE)
    keep <- nzchar(role)
    if(!any(keep)) return(data.frame(source=s,field="",role="",
      status=if(is.null(schemas[[s]])) "schema_unavailable" else "no_candidate",stringsAsFactors=FALSE))
    data.frame(source=s,field=fields[keep],role=role[keep],status="unassessed",stringsAsFactors=FALSE)
  }))
}

i25_reference_fields <- c("system","edition","code","start","end","label","specimen","authority","status")
i25_reference <- function(entries) {
  i25_contract(entries,i25_reference_fields)
  dates <- function(s) {
    i25_require(all(grepl("^[0-9]{4}-[0-9]{2}-[0-9]{2}$",s)) &&
                all(format(as.Date(s,"%Y-%m-%d"),"%Y-%m-%d")==s),"Invalid validity date")
  }
  dates(entries$start); dates(entries$end)
  i25_require(nrow(entries)>0 && all(entries$start <= entries$end) &&
    all(entries$status %in% c("active","historical","legacy")) &&
    all(vapply(entries[setdiff(names(entries),"specimen")],function(z) all(nzchar(trimws(z))),logical(1))),
    "Incomplete reference")
  id <- with(entries,i25_key(system,edition,code))
  ix <- order(id,entries$start,method="radix")
  if(length(ix)>1L) {
    a <- head(ix,-1L); b <- tail(ix,-1L)
    i25_require(!any(id[a]==id[b] & entries$end[a]>=entries$start[b]),"Overlapping reference validity")
  }
  list(rows=entries, id=id, revision=i25_hash(entries))
}
i25_reference_lookup <- function(ref,system,edition,code,day=NULL) {
  i25_require(identical(ref$revision,i25_hash(ref$rows)) &&
              identical(ref$id,with(ref$rows,i25_key(system,edition,code))),"Changed reference")
  id <- i25_key(system,edition,code)
  i25_require(length(id)==1L && length(system)==1L && length(edition)==1L &&
              length(code)==1L && all(nzchar(c(system,edition,code))),"Incomplete lookup identity")
  hits <- which(ref$id==id)
  if(!is.null(day)) {
    i25_require(is.character(day) && length(day)==1L && !is.na(day) &&
      identical(format(as.Date(day,"%Y-%m-%d"),"%Y-%m-%d"),day),"Invalid event date")
    hits <- hits[ref$rows$start[hits]<=day & ref$rows$end[hits]>=day]
  }
  if(length(hits)!=1L) return(list(state=if(length(hits)) "ambiguous" else "unresolved", observation="not_collected"))
  row <- ref$rows[hits,,drop=FALSE]
  list(state="defined", system=system,edition=edition,code=code,label=row$label,status=row$status,
       citation=row$authority,observation="not_collected")
}
i25_lab_reference <- function(root=".") {
  # The IFCC retrieval date identifies the snapshot, never historical validity.
  validate_local_terminology(root)
  p <- file.path(root,"config","npu-display-dictionary.csv")
  ref <- i25_read_text(p)
  i25_require(!anyDuplicated(ref$code) && all(grepl("^NPU[0-9]{4,5}$",ref$code)) &&
              all(nzchar(ref$definition)) && all(ref$status %in% c("active","reviewed_legacy_reference")),
              "Invalid NPU reference")
  groups <- load_npu_consensus_dictionary(root)
  i25_require(identical(i25_sha(npu_dictionary_path(root)),
    "7d8bdaaa9c7b4b213adc9b98d14b669b2755eab8a1bfecdd76957b6a75589102"),"Local grouping revision changed")
  list(definitions=ref, groups=groups$npu_code, revision=i25_sha(p),
       grouping_revision=i25_sha(npu_dictionary_path(root)))
}
i25_lab_lookup <- function(dictionary,tokens) {
  i25_require(is.character(tokens),"Code strings required")
  codes <- normalize_npu_code(tokens)
  x <- dictionary$definitions
  index <- match(codes,x$code)
  group <- !is.na(codes) & codes %in% dictionary$groups
  data.frame(code=codes,reference=ifelse(is.na(index),"unresolved",x$status[index]),
             definition=x$definition[index],local_group=group,observation="not_collected",
             stringsAsFactors=FALSE)
}

# Each reviewer works on reference-only material. Order of rows is immaterial.
i25_task_fields <- c("task","system","edition","code","day","specimen","relation","evidence")
i25_vote_fields <- c("task","label","citation","decision")
i25_review <- function(ref,tasks,first,second,critique_a,critique_b,adjudication,approval) {
  i25_contract(tasks,i25_task_fields)
  i25_require(is.list(approval) && identical(approval$revision,ref$revision) &&
    is.character(approval$reviewers) && length(approval$reviewers)==3L &&
    !anyNA(approval$reviewers) && !anyDuplicated(tolower(trimws(approval$reviewers))) &&
    all(nzchar(trimws(approval$reviewers))) && is.character(approval$specimen_required) &&
    identical(approval$rule,"exact-definition-1"),"Invalid approved reference or reviewer roster")
  # A separate request about a stale citation is allowed. Only the single
  # authority pinned for this identity can pass the deterministic check.
  claims <- with(tasks,i25_key(system,edition,code,day,specimen,relation,evidence))
  i25_require(nrow(tasks)>0 && !anyDuplicated(tasks$task) &&
                !anyDuplicated(claims) &&
                all(grepl("^Q-[A-Za-z0-9_-]+$",tasks$task)) && identical(ref$revision,i25_hash(ref$rows)),
              "Invalid or altered batch")
  align <- function(x,cols) {
    i25_contract(x,cols)
    i25_require(!anyDuplicated(x$task) && setequal(x$task,tasks$task),"Review coverage mismatch")
    x[match(tasks$task,x$task),,drop=FALSE]
  }
  a <- align(first,i25_vote_fields); b <- align(second,i25_vote_fields)
  check <- function(z) align(z,c("task","outcome","reason"))
  ca <- check(critique_a); cb <- check(critique_b); third <- check(adjudication)
  i25_require(all(c(a$decision,b$decision) %in% c("match","abstain","reject")) &&
    all(c(ca$outcome,cb$outcome,third$outcome) %in% c("clear","object","defer")) &&
    all(nzchar(trimws(c(ca$reason,cb$reason,third$reason)))), "Incomplete reviews")
  # The reference lookup is independent of the two supplied answers. Even a
  # unanimous vote cannot introduce an alias, grouping, or new local binding.
  entries <- ref$rows
  ids <- with(entries,i25_key(system,edition,code))
  requested <- with(tasks,i25_key(system,edition,code))
  by.id <- split(seq_len(nrow(entries)),ids)
  ix <- vapply(seq_len(nrow(tasks)),function(i) {
    h <- by.id[[requested[i]]]
    day <- tasks$day[i]
    if(!nzchar(day) || !isTRUE(format(as.Date(day,"%Y-%m-%d"),"%Y-%m-%d")==day)) return(NA_integer_)
    h <- h[entries$start[h]<=day & entries$end[h]>=day]
    if(length(h)==1L) h else NA_integer_
  },integer(1))
  r <- entries[ix,,drop=FALSE]
  reason <- ifelse(is.na(ix),"unresolved_reference",
    ifelse(tasks$specimen!=r$specimen | (tasks$system %in% approval$specimen_required &
      (!nzchar(trimws(tasks$specimen)) | !nzchar(trimws(r$specimen)))),"specimen_conflict",
    ifelse(tasks$relation!="definition" | r$status=="legacy","requires_specialist",
    ifelse(tasks$evidence!=r$authority,"failed_reference_check",
    ifelse(a$decision!="match" | b$decision!="match" | a$label!=b$label,"review_disagreement",
    ifelse(a$label!=r$label | a$citation!=r$authority | b$citation!=r$authority |
           tasks$evidence!=r$authority,"failed_reference_check",
    ifelse(ca$outcome!="clear"|cb$outcome!="clear"|third$outcome!="clear",
           "unresolved_objection","verified_exact")))))))
  version <- vapply(seq_len(nrow(tasks)),function(i) i25_hash(list(approval=approval,
    task=as.list(tasks[i,]),reference=as.list(r[i,]),votes=list(as.list(a[i,]),as.list(b[i,])),
    checks=list(as.list(ca[i,]),as.list(cb[i,]),as.list(third[i,])))),character(1))
  data.frame(tasks,decision_id=paste0("D-",version),proposed=a$label,alternative=b$label,
    reason=reason,action=ifelse(reason=="verified_exact","accept","pending"),
    critique_a=ca$reason,critique_b=cb$reason,adjudication=third$reason,stringsAsFactors=FALSE)
}
