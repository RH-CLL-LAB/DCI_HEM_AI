# Synthetic cells ordered by the engine's relationship_cells contract.
# Emit the screened projection used by the reader, without private cell values.
source(file.path("R", "relationship_evidence.R"), local = TRUE)
cases <- list(
  single = c(0,40,20,20,40,0,0,0),
  left = c(10,30,20,20,30,10,0,0),
  right = c(0,40,30,10,30,0,10,0),
  mixed = c(10,30,30,10,20,10,10,0),
  both = c(10,30,30,10,30,0,0,10),
  none = c(40,40,60,20,0,0,0,0),
  withheld = c(1,39,20,20,39,1,0,0),
  empty = c(0,0,60,20,0,0,0,0)
)
project <- function(id, input) {
  result <- relationship_support(id, input, 5L)
  data.frame(case=id, status=result$status,
             cardinality=ifelse(is.na(result$cardinality),"unassessed",result$cardinality),
             people_left=result$left_people, people_right=result$right_people,
             shared=result$matched_people, only_left=result$left_unmatched,
             only_right=result$right_unmatched, coverage_left=result$matched_left_fraction,
             coverage_right=result$matched_right_fraction)
}
out <- lapply(names(cases), function(id) {
  project(id, list(status="complete", cells=setNames(cases[[id]], relationship_cells())))
})
other <- lapply(relationship_terminal_status(), function(s) project(s, list(status=s)))
write.csv(do.call(rbind, c(out, other)), stdout(), row.names=FALSE, na="")
