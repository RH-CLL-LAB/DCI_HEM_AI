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
source(file.path("R", "relationship_adapter.R"), local = TRUE)
scratch <- tempfile("forest")
dir.create(scratch)
dir.create(file.path(scratch, "logs"))
ids <- c(names(cases), relationship_terminal_status(), "not_collected", "stricter")
route <- function(id) if (id %in% c("requires_bridge","needs_review")) id else "reviewed_same_database"
side <- function(name) list(source=name, database="fiction", schema="forest", table=name,
                            key="forest_key", type="integer")
resources <- list(list(id="A",sources=list("Oak")),list(id="B",sources=list("oak")))
pairs <- lapply(ids, function(id) list(id=id,left="A",right="B",route_status=route(id)))
bindings <- lapply(ids, function(id) list(id=id,reviewed=TRUE,left=side("Oak"),right=side("oak")))
jsonlite::write_json(list(version=1L,resources=resources,pairs=pairs),
                     file.path(scratch,"resource-relationships.json"), auto_unbox=TRUE)
jsonlite::write_json(list(version=1L,pairs=bindings),
                     file.path(scratch,"relationship-bindings.json"), auto_unbox=TRUE)
cfg <- relationship_read_config(".",scratch)
receipt <- function(id) {
  cells <- if (id=="stricter") cases$left else cases[[id]]
  complete <- !is.null(cells)
  if (!complete) cells <- rep(NA_real_,length(relationship_cells()))
  data.frame(run_id="mock",pair_id=id,policy_hash=cfg$hash,
             minimum_cell_count=if (id=="stricter") 11L else 5L,
             status=if (complete) "complete" else id,
             as.list(setNames(cells,relationship_cells())))
}
rows <- do.call(rbind,lapply(setdiff(ids,"not_collected"),receipt))
write.csv(rows,relationship_receipt_path(scratch),row.names=FALSE,na="")
release <- function(run) atlas_relationship_public(".",scratch,run,5L,config_directory=scratch)
public <- release("mock")
stopifnot(release("wrong")[[1L]]$status=="invalid_evidence")
# Adapt the public result into reader columns. Independently compare every
# common field with the producer's direct support calculation.
expected <- do.call(rbind,c(out,other))
project_public <- function(r) {
  visible <- identical(r$status,"published")
  if (!visible) stopifnot(is.null(r$left_people),is.null(r$right_people),
                          is.null(r$matched_people),is.null(r$cardinality))
  l <- if (visible) r$left_people else NA_real_
  right <- if (visible) r$right_people else NA_real_
  shared <- if (visible) r$matched_people else NA_real_
  data.frame(case=r$pair_id,status=r$status,
             cardinality=if (visible) r$cardinality else "unassessed",
             people_left=l,people_right=right,shared=shared,only_left=l-shared,
             only_right=right-shared,coverage_left=shared/l,coverage_right=shared/right)
}
actual <- do.call(rbind,lapply(public,project_public))
stopifnot(identical(actual[seq_len(nrow(expected)),],expected))
write.csv(actual,stdout(),row.names=FALSE,na="")
