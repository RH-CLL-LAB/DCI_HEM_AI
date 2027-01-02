# Review material is kept outside researcher outputs. The trusted batch is
# reconstructed from approved inputs or read from a separately protected store.
i25_safe_sheet <- function(x) {
  i25_require(is.data.frame(x) && !anyNA(x) && all(vapply(x,function(v)
    !any(grepl("^[[:space:]]*[=+@-]|[[:cntrl:]]",as.character(v))),logical(1))),
    "Unsafe spreadsheet text")
  invisible(x)
}
i25_sheet <- function(x,path) {
  i25_safe_sheet(x)
  # Windows text connections translate LF on write. Supplying CRLF there
  # would insert a second CR, which Excel can interpret as an empty row.
  utils::write.csv(x,path,row.names=FALSE,na="",fileEncoding="UTF-8",
    eol=if(.Platform$OS.type=="windows") "\n" else "\r\n")
}
i25_batch <- function(decisions,source,field,seed,previous=character(),suspended=character(),
                      prior_batch=NULL,history=list()) {
  i25_contract(decisions,c(i25_task_fields,"decision_id","proposed","alternative","reason",
                           "action","critique_a","critique_b","adjudication"))
  i25_require(nrow(decisions)>0L && length(source) %in% c(1L,nrow(decisions)) &&
    length(field) %in% c(1L,nrow(decisions)) &&
    length(seed)==1L && !anyNA(c(source,field,seed)) &&
    all(nzchar(trimws(c(source,field,seed)))) && !anyDuplicated(i25_key(source,field,decisions$decision_id)) &&
    all(decisions$action %in% c("accept","pending")) &&
    all(decisions$action!="accept" | (decisions$relation=="definition" &
         decisions$reason=="verified_exact")),"Invalid scope or decisions")
  d <- decisions
  d$source <- source; d$field <- field
  i25_require(!anyDuplicated(with(d,i25_key(source,field,system,edition,code,day,specimen,relation,evidence))),
              "Duplicate scoped claim")
  d$rule <- "exact-definition-1"
  d$scope <- with(d,i25_key(source,field,system,edition,relation,rule))
  # Freeze every member of each scope, including dissent. A changed member
  # reopens the entire class without invalidating unrelated classes.
  claim <- vapply(seq_len(nrow(d)),function(i)i25_hash(as.list(d[i,])),character(1))
  classes <- split(seq_len(nrow(d)),match(d$scope,unique(d$scope)))
  revisions <- vapply(classes,function(ix)
    i25_hash(as.list(sort(claim[ix],method="radix"))),character(1))
  d$scope_revision <- unname(revisions[match(d$scope,unique(d$scope))])
  # A revert after a change also requires review. Carry forward only a
  # continuously unchanged class, even if an old set of inputs reappears.
  d$scope_epoch <- "initial"
  if(!is.null(prior_batch)) {
    invisible(.i25_review_state(prior_batch,history))
    suspended <- union(suspended,unlist(prior_batch$audit$suspended,use.names=FALSE))
    old <- prior_batch$queue
    j <- match(d$scope,old$scope)
    same <- !is.na(j) & old$scope_revision[j]==d$scope_revision
    d$scope_epoch <- ifelse(same,old$scope_epoch[j],prior_batch$batch_id)
  }
  d$decision_id <- vapply(seq_len(nrow(d)),function(i)
    paste0("D-",i25_hash(list(claim[i],d$scope_revision[i],d$scope_epoch[i]))),character(1))
  d <- d[order(d$decision_id,method="radix"),,drop=FALSE]
  rownames(d) <- NULL
  proposal <- i25_hash(d)
  d$action[d$scope %in% suspended] <- "suspended"
  # Previous IDs are scheduling hints only. Display always needs an intact
  # ledger. An exception review cannot satisfy a class's quality sample.
  seen <- d$decision_id %in% previous
  sampled <- d$scope[seen & d$action=="accept"]
  auto <- which(d$action=="accept" & !d$scope %in% sampled)
  # Give each unsampled class one place before drawing additional members.
  ranks <- vapply(d$decision_id[auto],function(id)i25_hash(list(seed,id)),character(1))
  ranked <- auto[order(ranks,method="radix")]
  drawn <- head(ranked[order(duplicated(d$scope[ranked]),method="radix")],5L)
  pending <- which(!seen & d$action=="pending")
  groups <- with(d,i25_key(scope,reason,action))
  urgency <- match(d$reason,c("specimen_conflict","requires_specialist","failed_reference_check",
    "unresolved_objection","review_disagreement","unresolved_reference"),nomatch=7L)
  urgency[d$reason=="display_change"] <- 2L
  pending <- pending[order(urgency[pending],d$decision_id[pending],method="radix")]
  representatives <- head(pending[!duplicated(groups[pending])],5L)
  picked <- c(drawn,representatives)
  ids <- d$decision_id[picked]
  grouped <- setdiff(pending[groups[pending] %in% groups[representatives]],representatives)
  peers <- setdiff(auto[d$scope[auto] %in% d$scope[drawn]],drawn)
  waiting <- setdiff(c(auto,pending),c(picked,grouped,peers))
  audit <- list(method="scope-first-sha256-v2",seed=as.character(seed),proposal=proposal,
    frozen_pool=as.list(d$decision_id[auto]),selected=as.list(ids),
    eligible=as.list(d$decision_id[peers]),grouped=as.list(d$decision_id[grouped]),
    pending=as.list(d$decision_id[waiting]),
    history=unname(lapply(history,function(h)h$revision)),
    suspended=as.list(sort(unique(as.character(suspended)),method="radix")),
    previous=as.list(sort(unique(as.character(previous)),method="radix")),queue_revision=i25_hash(d))
  sheet <- d[picked,c("decision_id","source","field","system","edition","code","day","specimen",
                      "relation","evidence","proposed","alternative","reason","action","rule")]
  # Prefix prevents Excel from reinterpreting identifiers as dates or numbers.
  if(nrow(sheet)) sheet$code <- paste0("Code ",sheet$code)
  sheet$check <- c(rep("quality sample",length(drawn)),rep("exception",length(representatives)))
  sheet$group_size <- c(rep("1",length(drawn)),vapply(representatives,
    function(i)as.character(sum(groups[pending]==groups[i])),character(1)))
  audit$sheet_revision <- i25_hash(sheet)
  batch <- paste0("B-",i25_hash(audit))
  form <- data.frame(batch_id=rep(batch,length(ids)),decision_id=ids,
    decision=rep("",length(ids)),reason=rep("",length(ids)),stringsAsFactors=FALSE)
  list(batch_id=batch,queue=d,audit=audit,sheet=sheet,form=form)
}
.i25_frozen <- function(batch) {
  i25_require(identical(batch$audit$method,"scope-first-sha256-v2") &&
    identical(i25_hash(batch$queue),batch$audit$queue_revision) &&
    identical(i25_hash(batch$sheet),batch$audit$sheet_revision) &&
    identical(batch$batch_id,paste0("B-",i25_hash(batch$audit))) &&
    identical(batch$audit$selected,as.list(batch$sheet$decision_id)) &&
    identical(batch$sheet$decision_id,batch$form$decision_id),"Altered frozen queue")
}
i25_write_batch <- function(batch,dir) {
  i25_require(!file.exists(dir) && dir.create(dir,recursive=TRUE),"New review directory required")
  i25_sheet(batch$sheet,file.path(dir,"review-items.csv"))
  i25_sheet(batch$form,file.path(dir,"decisions.csv"))
  # This is the protected queue, not an editable approval form.
  saveRDS(batch,file.path(dir,"frozen-batch.rds"))
  jsonlite::write_json(batch$audit,file.path(dir,"sample.json"),auto_unbox=TRUE,pretty=TRUE)
  invisible(batch$batch_id)
}
i25_import <- function(trusted,items,form,current,prior=character()) {
  .i25_frozen(trusted)
  .i25_frozen(current)
  i25_require(nrow(trusted$form)>0L && identical(trusted,current),"Stale or changed batch")
  i25_contract(items,names(trusted$sheet)); i25_contract(form,names(trusted$form))
  i25_safe_sheet(items); i25_safe_sheet(form)
  aligned <- function(x) {
    ids <- trusted$form$decision_id
    i25_require(!anyDuplicated(x$decision_id) && setequal(x$decision_id,ids),"Changed or duplicate identifiers")
    x[match(ids,x$decision_id),,drop=FALSE]
  }
  items <- aligned(items); form <- aligned(form)
  i25_require(identical(i25_hash(items),i25_hash(trusted$sheet)) &&
    all(form$batch_id==trusted$batch_id) && !any(form$decision_id %in% prior) &&
    all(form$decision %in% c("accept","reject","defer")) &&
    all(nzchar(trimws(form$reason))) && all(nchar(form$reason)<=500),"Invalid or repeated response")
  q <- trusted$queue
  checked <- q[match(form$decision_id,q$decision_id),]
  # Endorsing a pending suggestion never overrides a failed evidence check.
  # The team must supply corrected reference evidence or a new approved rule.
  display_change <- checked$reason=="display_change" & checked$relation=="display_label" &
                    checked$action=="pending"
  result <- ifelse(form$decision=="accept" & (checked$action=="accept" | display_change),"confirmed",
    ifelse(form$decision=="reject","rejected","deferred"))
  quality <- checked$action=="accept"
  suspended <- unique(checked$scope[quality & result=="rejected"])
  held <- unique(checked$scope[quality & result!="confirmed"])
  listing <- data.frame(form,result=result,scope=checked$scope,scope_revision=checked$scope_revision,
                        check=ifelse(quality,"quality sample","exception"),stringsAsFactors=FALSE)
  # Keep the legacy scheduling field limited to actual checks. Neither an
  # unsampled peer nor a grouped exception inherits a reviewer's decision.
  ids <- function(k) as.character(unlist(trusted$audit[[k]],use.names=FALSE))
  peers <- ids("eligible")
  unverified <- peers[peers %in% q$decision_id[q$scope %in% held]]
  ledger <- list(review=listing,suspended=suspended,affected=q$decision_id[q$scope %in% held],
    covered=listing$decision_id,checked=listing$decision_id,eligible=setdiff(peers,unverified),
    grouped=ids("grouped"),pending=c(ids("pending"),unverified),previous=ids("previous"),
    proposal=trusted$audit$proposal)
  ledger$revision <- i25_hash(ledger)
  ledger
}
.i25_review_state <- function(batch,history) {
  .i25_frozen(batch)
  # A list of IDs cannot distinguish a veto from an endorsement on the
  # same sheet. A refresh also pins the complete ordered response prefix.
  pinned <- batch$audit$history
  i25_require(length(history)>=length(pinned) &&
    identical(pinned,unname(lapply(history[seq_along(pinned)],function(h)h$revision))),
    "Missing or substituted review history")
  q <- batch$queue
  automatic <- q$action=="accept"
  prior <- as.character(unlist(batch$audit$previous,use.names=FALSE))
  seen <- suspended <- passed <- held <- character()
  q$action[automatic] <- "awaiting_sample"
  for(h in history) {
    keys <- c("review","suspended","affected","covered","checked","eligible","grouped","pending","previous","proposal")
    i25_require(identical(names(h),c(keys,"revision")) &&
                identical(h$revision,i25_hash(h[keys])),"Altered review record")
    r <- h$review
    ids <- r[["decision_id"]]
    i25_require(identical(h$previous,sort(seen,method="radix")) &&
      is.character(ids) && length(ids)>0L && !anyNA(ids) && !any(ids %in% seen) &&
      identical(ids,h$checked) && identical(ids,h$covered) &&
      !anyDuplicated(c(ids,h$eligible,h$grouped,h$pending)) &&
      all(r$check %in% c("quality sample","exception")) &&
      sum(r$check=="quality sample")<=5L && sum(r$check=="exception")<=5L &&
      all(r$result %in% c("confirmed","rejected","deferred")),"Repeated or conflicting review history")
    # A valid response to a different draw or a hand-picked subset is
    # still the wrong response for this frozen batch. When replaying
    # subsequent rounds from the base, keep the original proposal fixed.
    if(length(seen)==length(prior)) {
      i25_require(identical(h$previous,prior) && all(r$batch_id==batch$batch_id) &&
                  identical(ids,batch$form$decision_id),"Wrong frozen review batch")
    }
    if(length(seen)>=length(prior))
      i25_require(identical(h$proposal,batch$audit$proposal),"Wrong frozen review proposal")
    seen <- c(seen,ids)
    suspended <- union(suspended,h$suspended)
    # A previous class revision can inform the audit but cannot pass a
    # replacement class. Scope suspensions persist across evidence updates.
    r <- r[ids %in% q$decision_id,,drop=FALSE]
    ix <- match(r$decision_id,q$decision_id)
    sample <- r$check=="quality sample"
    i25_require(all(r$scope==q$scope[ix] & r$scope_revision==q$scope_revision[ix]) &&
                all(sample==automatic[ix] | q$action[ix]=="suspended"),"Wrong review scope")
    passed <- union(passed,r$scope[sample & r$result=="confirmed"])
    held <- union(held,r$scope[sample & r$result!="confirmed"])
    q$action[ix[r$result=="deferred"]] <- "deferred"
    q$action[ix[r$result=="rejected"]] <- "rejected"
    q$action[ix[!sample & r$result=="confirmed"]] <- "confirmed_alias"
  }
  i25_require(all(prior %in% seen),"Missing previous checks")
  # Every sample for a class must pass. A deferral holds that revision and
  # a failed quality check suspends the entire scope, including later rounds.
  q$action[automatic & q$scope %in% setdiff(passed,held)] <- "accept"
  q$action[q$scope %in% suspended] <- "suspended"
  q
}
i25_display_revision <- function(batch,history=list()) {
  q <- .i25_review_state(batch,history)
  accepted <- q[q$action=="accept" & q$relation=="definition" & q$reason=="verified_exact",]
  labels <- accepted[,c("source","field","system","edition","code","day","specimen","evidence","proposed")]
  names(labels)[names(labels)=="proposed"] <- "label"
  # Approved display-only form. Never consume free text, add a mapping or
  # use a label to alter a collection rule. A suspended base removes its alias.
  aliases <- q[q$relation=="display_label" & q$reason=="display_change" &
               q$action=="confirmed_alias",]
  used <- accepted
  key <- function(x) with(x,i25_key(source,field,system,edition,code,day,specimen,evidence))
  if(nrow(aliases) && nrow(labels)) {
    ix <- match(key(aliases),key(labels))
    i25_require(!anyDuplicated(key(aliases)) && !anyDuplicated(key(labels)),"Ambiguous display change")
    for(i in which(!is.na(ix))) {
      j <- ix[i]
      i25_require(identical(aliases$proposed[i],paste0(labels$label[j]," (",labels$specimen[j],")")),
                  "Unapproved label transformation")
      labels$label[j] <- aliases$proposed[i]
      used <- rbind(used,aliases[i,])
    }
  }
  list(labels=labels,revision=i25_hash(list(used$decision_id,labels)),
       decisions=used$decision_id,scopes=used$scope)
}
i25_usage <- function(display,run,build,parent="") {
  data.frame(run_id=rep(run,length(display$decisions)),build_id=rep(build,length(display$decisions)),
    parent_build=rep(parent,length(display$decisions)),mapping_revision=rep(display$revision,length(display$decisions)),
    decision_id=display$decisions,scope=display$scopes,stringsAsFactors=FALSE)
}
i25_affected_builds <- function(history,response)
  unique(history$build_id[history$scope %in% response$suspended | history$decision_id %in% response$affected])

# Only eligible definitions and their actual display aliases leave the queue.
i25_backlog <- function(batch,history=list()) {
  q <- .i25_review_state(batch,history)
  used <- i25_display_revision(batch,history)$decisions
  q[!q$decision_id %in% used & q$action!="rejected",,drop=FALSE]
}

# Previous checks apply only to an exact frozen class.
i25_refresh_review <- function(before,decisions,source,field,seed,history,usage) {
  seen <- unlist(lapply(history,function(z)z$covered),use.names=FALSE)
  held <- union(unlist(before$audit$suspended,use.names=FALSE),
                unlist(lapply(history,function(z)z$suspended),use.names=FALSE))
  after <- i25_batch(decisions,source,field,seed,previous=seen,suspended=held,
                     prior_batch=before,history=history)
  retired <- setdiff(before$queue$decision_id,after$queue$decision_id)
  list(batch=after,backlog=i25_backlog(after,history),
    retired=retired,affected_builds=unique(usage$build_id[usage$decision_id %in% retired |
                                                          usage$scope %in% held]))
}
