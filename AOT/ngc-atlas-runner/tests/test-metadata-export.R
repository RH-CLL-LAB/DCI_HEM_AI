# Unit and mutation checks. No database or project-local settings.
source("tests/helper.R"); source_test_runtime()
source("R/metadata_export.R")
fails <- function(expr) inherits(try(force(expr), silent=TRUE), "try-error")
row <- list(semantic_id="m", source_name="A", raw_column="name", raw_descriptor="Pulse",
            value_column="result", clinical_concept_id="pulse", mapping_status="reviewed_display_label")
canon <- list(sources=list(list(table_name="A", load_status="ok")),
  column_profiles=lapply(c("name","result"), function(id)
    list(table_name="A", column_name=id, column_type="character", is_sensitive=FALSE)),
  clinical_concepts=list(list(clinical_concept_id="pulse",concept_status="metadata_only"),
                         list(clinical_concept_id="bmi",concept_status="partial")),
  panel_raw_fields=list(row), semantic_dictionary=list(row),
  semantic_panel_links=list(list(semantic_id="m",clinical_concept_id="pulse",panel_id="data_dictionary")))
canon$columns <- canon$column_profiles
canon$columns[[1]]$is_sensitive <- TRUE
x <- atlas_meta_graph(canon)
stopifnot(length(x$fields)==2, x$fields[[1]]$protection=="protected_field",
          x$mappings[[1]]$state=="resolved", x$mappings[[1]]$virtual_panel,
          x$mappings[[1]]$raw_descriptor=="Pulse", x$mappings[[1]]$value_column=="result",
          !x$concepts[[2]]$linked, !x$fields[[2]]$value_use_allowed)
bad <- canon; bad$semantic_panel_links[[1]]$clinical_concept_id <- "bmi"
stopifnot(fails(atlas_meta_graph(bad)))
bad <- canon; bad$panel_raw_fields[[1]]$source_name <- "B"
stopifnot(fails(atlas_meta_graph(bad)))
bad <- canon; bad$columns <- NULL; bad$column_profiles <- bad$column_profiles[1]
stopifnot(atlas_meta_graph(bad)$mappings[[1]]$state=="missing_value_field")
# Identical screened evidence can recur, including before a different field.
# The graph has one identity per qualified field and retains the privacy union.
repeated <- canon
repeated$column_profiles[[1]]$n_available <- 80L
repeated$column_profiles <- repeated$column_profiles[c(1,1,2,1)]
repeated$columns <- repeated$columns[c(2,1,2,1)]
stopifnot(identical(atlas_meta_graph(repeated),x),
          length(repeated$column_profiles)==4L, length(repeated$columns)==4L)
# Conflicts on a later repeat must fail even when the changed property is
# absent from the field index or the other table already marks it protected.
for (table in c("column_profiles","columns")) {
  for (change in list(list(column_type="numeric"),list(value_privacy_status="protected_field"),
                      list(is_sensitive=identical(table,"column_profiles")))) {
    bad <- repeated
    bad[[table]][[4]] <- modifyList(bad[[table]][[4]],change)
    stopifnot(fails(atlas_meta_graph(bad)))
  }
}
bad <- repeated; bad$column_profiles[[4]]$n_available <- 79L
stopifnot(fails(atlas_meta_graph(bad)))
# A duplicated field in the serialized dictionary itself remains invalid.
stopifnot(fails(atlas_meta_keys(rep(x$fields,2))))
bad <- canon; bad$clinical_concepts <- NULL
stopifnot(atlas_meta_graph(bad)$mappings[[1]]$state=="missing_concept")
stopifnot(length(atlas_meta_graph(list())$fields)==0)
cat("PASS metadata graph, protected union, missing parents and conflicting lineage\n")
