# Fictional decisions and simulated responses only. No forms are persisted.
for (m in c("i25_terminology","i25_review_fixture","i25_curation","i25_pilot"))
  source(paste0("R/",m,".R"),encoding="UTF-8")
fails <- function(expr) stopifnot(inherits(try(force(expr),silent=TRUE),"try-error"))
simulate <- function(b,choices=rep("accept",nrow(b$form))) {
  f <- b$form
  f$decision <- choices
  f$reason <- "Fictional control"
  i25_import(b,b$sheet,f,b)
}
auto <- subset(i25_pilot_decisions(),action=="accept")
classes <- paste0("TEST-CLASS-",seq_len(nrow(auto)))
make <- function(d=auto,s=classes,prior=character(),seed="fixture") {
  i25_batch(d,s,"analysiscode",seed,previous=prior)
}
check_partition <- function(b,h) {
  ids <- unlist(h[c("checked","eligible","grouped","pending")],use.names=FALSE)
  stopifnot(!anyDuplicated(ids),setequal(ids,b$queue$decision_id),
            identical(h$checked,h$review$decision_id),identical(h$checked,h$covered),
            length(h$checked)<=10L,sum(h$review$check=="quality sample")<=5L,
            sum(h$review$check=="exception")<=5L)
}

# Six new classes compete for five places. A draw alone cannot enable display.
b <- make()
stopifnot(identical(b$batch_id,make(auto[6:1,],rev(classes))$batch_id),
          nrow(b$sheet)==5L,nrow(i25_backlog(b))==6L,
          nrow(i25_display_revision(b)$labels)==0L)
h <- simulate(b)
check_partition(b,h)
outside <- match(setdiff(b$queue$source,b$sheet$source),classes)
handpicked <- make(auto[outside,,drop=FALSE],classes[outside])
fails(i25_display_revision(b,list(simulate(handpicked))))
fails(i25_display_revision(b,list(simulate(make(seed="different")))))
first <- i25_display_revision(b,list(h))
stopifnot(nrow(first$labels)==5L,length(h$pending)==1L,
          identical(i25_backlog(b,list(h))$decision_id,h$pending))
usage <- i25_usage(first,"FICT","ONE")
second <- i25_refresh_review(b,auto,classes,"analysiscode","next",list(h),usage)
stopifnot(identical(second$batch$sheet$decision_id,h$pending),nrow(second$backlog)==1L)
h2 <- simulate(second$batch)
hist <- list(h,h2)
fails(i25_display_revision(b,list(h,simulate(make(auto[outside,,drop=FALSE],
                                                classes[outside],h$covered)))))
all_six <- i25_display_revision(second$batch,hist)
stopifnot(identical(i25_display_revision(b,hist),all_six))
stopifnot(nrow(all_six$labels)==6L,nrow(i25_backlog(second$batch,hist))==0L,
          nrow(make(prior=c(h$covered,h2$covered))$sheet)==0L)
fails(i25_display_revision(b,c(hist,list(h))))
fails(i25_display_revision(second$batch,list(h2)))
fails(i25_display_revision(second$batch,rev(hist)))

# Oversized classes cannot crowd other classes out. An unsampled member of
# an automatically eligible class is distinguishable from a checked item.
s <- c(rep("BIG",5L),"SMALL")
mixed <- make(s=s)
ok <- simulate(mixed)
check_partition(mixed,ok)
stopifnot(setequal(mixed$sheet$source,unique(s)),length(ok$eligible)==1L,
          nrow(i25_display_revision(mixed,list(ok))$labels)==6L)
bad_index <- which(mixed$sheet$source=="BIG")[1L]
for(vote in c("reject","defer")) {
  votes <- rep("accept",5L)
  votes[bad_index] <- vote
  held <- simulate(mixed,votes)
  stopifnot(identical(i25_display_revision(mixed,list(held))$labels$source,"SMALL"),
            nrow(i25_backlog(mixed,list(held)))==5L)
}
changed <- auto
changed$adjudication[1] <- "Fictional evidence revision"
usage <- i25_usage(i25_display_revision(mixed,list(ok)),"FICT","PRIOR")
next_round <- i25_refresh_review(mixed,changed,s,"analysiscode","recheck",list(ok),usage)
stopifnot(identical(next_round$affected_builds,"PRIOR"),
          nrow(next_round$backlog)==5L,all(next_round$batch$sheet$source=="BIG"),
          identical(i25_display_revision(next_round$batch,list(ok))$labels$source,"SMALL"),
          nrow(i25_display_revision(next_round$batch,list(ok,simulate(next_round$batch)))$labels)==6L)
revert <- i25_refresh_review(next_round$batch,auto,s,"analysiscode","again",list(ok),usage)
stopifnot(nrow(revert$backlog)==5L,nrow(revert$batch$form)==5L,
          identical(i25_display_revision(revert$batch,list(ok))$labels$source,"SMALL"))
stable <- i25_refresh_review(revert$batch,auto,s,"analysiscode","again",list(ok),usage)
stopifnot(identical(stable$batch$batch_id,revert$batch$batch_id))
rejected <- simulate(mixed,replace(rep("accept",5L),bad_index,"reject"))
blocked <- i25_refresh_review(mixed,changed,s,"analysiscode","again",list(rejected),usage)
stopifnot(nrow(blocked$batch$form)==0L,nrow(blocked$backlog)==5L,
          all(blocked$backlog$action=="suspended"),
          identical(i25_display_revision(blocked$batch,list(rejected))$labels$source,"SMALL"))
# The same selected IDs can have a conflicting answer. Neither omission nor
# substitution is permitted, including after a class disappears and returns.
for (stale in list(list(),list(ok))) {
  fails(i25_display_revision(blocked$batch,stale))
  fails(i25_refresh_review(blocked$batch,changed,s,"analysiscode","again",stale,usage))
}
absent <- i25_refresh_review(blocked$batch,auto[6,,drop=FALSE],"SMALL","analysiscode",
                             "again",list(rejected),usage)
back <- i25_refresh_review(absent$batch,auto,s,"analysiscode","again",list(rejected),usage)
stopifnot(nrow(back$batch$form)==0L,nrow(back$backlog)==5L,
          all(back$backlog$action=="suspended"))

# A grouped exception stays pending until independently resolved. Display
# changes may only apply to the particular alias the reviewer actually saw.
aliases <- auto
aliases$relation <- "display_label"
aliases$action <- "pending"
aliases$reason <- "display_change"
aliases$proposed <- paste0(aliases$proposed," (",aliases$specimen,")")
aliases$decision_id <- paste0("alias-",seq_len(nrow(aliases)))
pair <- rbind(auto,aliases)
g <- make(pair,"ONE")
gh <- simulate(g)
check_partition(g,gh)
stopifnot(length(gh$grouped)==5L,nrow(i25_backlog(g,list(gh)))==5L,
          sum(grepl("[(]",i25_display_revision(g,list(gh))$labels$label))==1L)
g2 <- make(pair,"ONE",gh$covered)
stopifnot(nrow(g2$sheet)==1L,g2$sheet$decision_id %in% gh$grouped,
          nrow(i25_backlog(g2,list(gh,simulate(g2))))==4L)
tampered <- gh
tampered$covered <- c(gh$covered,gh$grouped)
fails(i25_display_revision(g,list(tampered)))
tampered <- g
tampered$queue$reason[1] <- "tampered"
fails(i25_display_revision(tampered))
fails(i25_import(g,g$sheet,g$form,tampered))
tampered <- g
tampered$sheet$proposed[1] <- "Substitution"
fails(simulate(tampered))
cat("PASS D10 scope sampling, backlog, independent exceptions, invalidation and replay\n")
