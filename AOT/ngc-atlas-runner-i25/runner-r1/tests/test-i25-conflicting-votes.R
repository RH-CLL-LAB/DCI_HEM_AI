for(m in c("i25_terminology","i25_curation","i25_review_fixture","i25_pilot"))
  source(paste0("R/",m,".R"),encoding="UTF-8")
b <- i25_pilot_batch()
f <- b$form
f$decision <- "accept"
f$reason <- "Fictional quality check"
acceptance <- i25_import(b,b$sheet,f,b)
f$decision[b$sheet$relation=="display_label"] <- "reject"
veto <- i25_import(b,b$sheet,f,b)
has_alias <- function(h)any(i25_display_revision(b,h)$labels$label=="Sky signal (blue)")
stopifnot(has_alias(list(acceptance)),!has_alias(list(veto)))
for(history in list(list(acceptance,veto),list(veto,acceptance),list(acceptance,acceptance))) {
  stopifnot(inherits(try(has_alias(history),silent=TRUE),"try-error"),
            inherits(try(i25_backlog(b,history),silent=TRUE),"try-error"))
}
cat("PASS conflicting and duplicate quality records cannot restore an alias\n")
