# Selection, field role, release and assertion status are independent.
# This layer does not accept events or source handles during discovery.
i25_field_rules <- function(rules,approved_revision) {
  keys <- c("source","field","role","system","edition","start","end","authority","review")
  i25_contract(rules,keys)
  i25_require(identical(approved_revision,i25_hash(rules)) &&
    all(vapply(rules,function(x)all(nzchar(trimws(x))),logical(1))) &&
    nrow(rules)>0L && all(vapply(rules,function(x)all(x==trimws(x) & !grepl("[[:cntrl:]]",x)),logical(1))) &&
    all(rules$review=="approved") && !any(toupper(rules$system) %in% c("SDS","SNOMED","UNKNOWN")) &&
    all(rules$role %in% c("primary_diagnosis","supplementary_diagnosis","procedure","pathology",
      "laboratory","medication","cause_of_death","classification","measurement")) &&
    all(format(as.Date(rules$start,"%Y-%m-%d"),"%Y-%m-%d")==rules$start &
        format(as.Date(rules$end,"%Y-%m-%d"),"%Y-%m-%d")==rules$end &
        rules$start<=rules$end),"Unverified field authority")
  id <- with(rules,i25_key(source,field,role))
  ix <- order(id,rules$start,method="radix")
  left <- head(ix,-1L); right <- tail(ix,-1L)
  i25_require(!any(id[left]==id[right] & rules$end[left]>=rules$start[right]),
              "Ambiguous field authority")
  list(rules=rules,revision=approved_revision)
}
i25_bind_fields <- function(schemas,selected,contract,day) {
  found <- i25_discover_fields(schemas,selected)
  i25_require(identical(names(contract),c("rules","revision")) &&
    identical(i25_hash(contract$rules),contract$revision) && is.character(day) && is.null(dim(day)) &&
    length(day)==1L && !is.na(day) && identical(format(as.Date(day,"%Y-%m-%d"),"%Y-%m-%d"),day),"Invalid rule revision or day")
  rules <- contract$rules
  in_scope <- rules$source %in% selected & rules$start<=day & rules$end>=day
  bound <- rules[in_scope,,drop=FALSE]
  if(!nrow(bound)) return(found)
  # Explicitly bound fields also qualify when a name heuristic missed them.
  bound$status <- vapply(seq_len(nrow(bound)),function(i) {
    fields <- schemas[[bound$source[i],exact=TRUE]]
    if(is.null(fields)) "schema_unavailable" else if(bound$field[i] %in% fields)
      "bound_requires_collection_approval" else "absent"
  },character(1))
  remain <- !with(found,i25_key(source,field)) %in% with(bound,i25_key(source,field))
  remain <- remain & !(found$field=="" & found$source %in% bound$source)
  rbind(found[remain,,drop=FALSE],bound[names(found)])
}
i25_scoped_definition <- function(contract,ref,reference_pin,source,field,role,token,day,assertion) {
  request <- list(source,field,role,token,day,assertion)
  i25_require(identical(names(contract),c("rules","revision")) &&
    identical(names(ref),c("rows","id","revision")) &&
    all(vapply(request,function(v)is.character(v)&&is.null(dim(v))&&length(v)==1L &&
    !is.na(v)&&nzchar(v),logical(1))) && identical(contract$revision,i25_hash(contract$rules)) &&
    identical(reference_pin,ref$revision) &&
    identical(format(as.Date(day,"%Y-%m-%d"),"%Y-%m-%d"),day),"Invalid mapping request")
  unavailable <- function(state) list(state=state,observation="not_collected",case_evidence=FALSE)
  rule <- contract$rules
  ix <- which(rule$source==source & rule$field==field & rule$role==role & rule$start<=day & rule$end>=day)
  if(length(ix)!=1L) return(unavailable("no_binding"))
  if(assertion=="refuted") return(unavailable("refuted"))
  if(assertion!="confirmed") return(unavailable("assertion_unresolved"))
  r <- rule[ix,]
  hit <- i25_reference_lookup(ref,r$system,r$edition,token,day)
  if(!identical(hit$state,"defined") || !identical(hit$citation,r$authority))
    return(unavailable("unverified_definition"))
  # Even a confirmed definition cannot establish a primary diagnosis.
  hit$role <- role
  hit$case_evidence <- FALSE
  hit
}
