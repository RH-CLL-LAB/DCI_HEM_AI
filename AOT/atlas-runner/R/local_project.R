# The optional profile has the same config/, inst/config/ and clinical_questions/
# layout as the installed project. Keep the executable implementation from the
# runner and select all deployment resources together for a run or rebuild.
atlas_with_local_project <- function(project, action, profile=Sys.getenv("ATLAS_CONFIG_DIR")) {
  project <- normalizePath(project, winslash="/", mustWork=TRUE)
  configuration_error <- function(message) {
    stop(structure(list(message=paste("Local configuration:", message), call=NULL),
                   class=c("atlas_configuration_error", "error", "condition")))
  }
  if (!nzchar(profile)) {
    if (!dir.exists(file.path(project,"config"))) {
      configuration_error("missing config/ in the project; supply ATLAS_CONFIG_DIR or restore the matching local profile")
    }
    return(action(project))
  }
  if (!dir.exists(profile)) configuration_error("ATLAS_CONFIG_DIR does not exist")
  profile <- normalizePath(profile, winslash="/", mustWork=TRUE)
  resources <- c("config", "inst/config", "clinical_questions")
  if (!all(dir.exists(file.path(profile, resources)))) {
    configuration_error("expected config/, inst/config/ and clinical_questions/ under ATLAS_CONFIG_DIR")
  }
  if (identical(profile, project)) return(action(project))
  stage <- tempfile("atlas-configured-project-")
  dir.create(stage)
  previous <- getwd()
  on.exit({setwd(previous); unlink(stage, recursive=TRUE)}, add=TRUE)
  copy_part <- function(from, relative) {
    destination <- file.path(stage, dirname(relative))
    dir.create(destination, recursive=TRUE, showWarnings=FALSE)
    if (!file.copy(file.path(from, relative), destination, recursive=dir.exists(file.path(from, relative)))) {
      configuration_error("could not assemble the selected local project")
    }
  }
  for (part in c("DESCRIPTION", "R", "scripts", "inst/templates")) copy_part(project, part)
  for (part in resources) copy_part(profile, part)
  setwd(stage)
  action(normalizePath(stage, winslash="/"))
}
