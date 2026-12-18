# S09
x <- trimws(scores)
kind <- ifelse(is.na(x) | x=="", "missing",
               ifelse(grepl("^[+-]?[0-9]+([.][0-9]+)?$",x),"parsed",
                      ifelse(grepl("^[+-]?[0-9]+,[0-9]+$",x),"candidate","other")))
emit("S09", tabulate(match(kind,c("parsed","candidate","missing","other")),4))
# S10
classify <- function(x) {
  items <- unique(x[!is.na(x) & x!=""])
  if (!length(items)) return("missing")
  if (any(!items %in% c("Y","N"))) return("unknown")
  if (length(items)>1) return("conflict")
  "valid"
}
states <- vapply(votes,classify,"")
emit("S10", tabulate(match(states,c("valid","missing","unknown","conflict")),4))
# S11
consensus <- function(years) {
  observed <- unique(years[!is.na(years)])
  if (length(observed)==1) observed else NA_integer_
}
result <- vapply(candidate,consensus,0L)
emit("S11",result[!is.na(result)])
# S12
eligible <- with(bands,eligible >= 20 & smallest >= 5 & approved & complete)
emit("S12",bands$id[which(eligible)])
# S13
same <- with(units,verified & observed==reference)
emit("S13",units$id[which(same)])
# S14
shared <- length(intersect(teamA,teamB))
emit("S14",c(shared,100*shared/length(unique(teamA)),100*shared/length(unique(teamB))))
# S15
valid <- subset(sessions,linked & !is.na(member))
counts <- table(valid$member)
emit("S15",c(nrow(valid),length(counts),sum(counts>=2),sum(is.na(valid$year))))
