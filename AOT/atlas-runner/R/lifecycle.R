atlas_recovery_instructions <- function(stage) {
  if(stage %in% c('startup','preflight')) return('Restore required runtime resources and dependencies; choose a writable output directory, then rerun the source entrypoint.')
  if(stage=='collection') return('Review retained source, access and memory diagnostics; correct access or resource limits, then rerun collection.')
  if(stage=='release_review') return('Retain the complete run in its private location. Resolve the hold before creating a release.')
  'Retain the inputs and logs. Resolve the failed check before rebuilding in a new directory.'
}

atlas_lifecycle_atomic_write <- function(path,writer) {
  stage <- tempfile('.atlas-state-',tmpdir=dirname(path))
  on.exit(if(file.exists(stage))unlink(stage),add=TRUE)
  writer(stage)
  if(!file.rename(stage,path)) stop('Cannot replace build status; previous status retained.',call.=FALSE)
  invisible(path)
}

atlas_lifecycle_save <- function(state) {
  rows <- data.frame(metric=c('run_id','run_status','failing_stage','current_stage','sanitised_error','error_code','error_resource',
    'recovery_instructions',paste0(names(state$outcomes),'_status')),
    value=c(state$run_id,state$status,if(state$status=='failed')state$stage else '',state$stage,state$error,state$error_code,state$error_resource,
      atlas_recovery_instructions(state$stage),unname(state$outcomes)),stringsAsFactors=FALSE)
  written <- character()
  for(path in state$log_dirs) {
    ok <- tryCatch({
      atlas_lifecycle_atomic_write(file.path(path,'atlas_build_status.tsv'),function(stage)
        utils::write.table(rows,stage,sep='\t',quote=TRUE,row.names=FALSE,fileEncoding='UTF-8'))
      atlas_lifecycle_atomic_write(file.path(path,'atlas_recovery.txt'),function(stage)
        writeLines(c(paste('Stage:',state$stage),paste('Status:',state$status),state$error,atlas_recovery_instructions(state$stage)),stage,useBytes=TRUE))
      TRUE
    },error=function(e) FALSE)
    if(ok) written <- c(written,path)
  }
  if(!length(written)) stop('Cannot persist build diagnostics.',call.=FALSE)
  diagnostics <- file.path(tail(written,1L),'atlas_build_status.tsv')
  if (!is.null(state$diagnostics_option)) options(setNames(list(diagnostics), state$diagnostics_option))
  invisible(diagnostics)
}

atlas_lifecycle_event <- function(state,level='info',message='Stage progress recorded',table_name='') {
  state$events <- rbind(state$events,data.frame(timestamp=format(Sys.time(),'%Y-%m-%dT%H:%M:%S%z'),
    level=if(level %in% c('info','warning','error'))level else 'info',table_name=table_name,stage=state$stage,
    message=message,stringsAsFactors=FALSE))
  for(path in state$log_dirs) tryCatch({
    log <- file.path(path,'atlas_execution_log.tsv')
    append <- file.exists(log)
    con <- file(log,if(append)'at' else 'wt',encoding='UTF-8')
    tryCatch({
      utils::write.table(if(append)tail(state$events,1L) else state$events,con,
        sep='\t',quote=TRUE,row.names=FALSE,col.names=!append)
      flush(con)
    },finally=close(con))
  },error=function(e) invisible(NULL))
  atlas_lifecycle_save(state)
}

atlas_lifecycle_stage <- function(state,stage,previous_status='complete') {
  if(state$stage %in% names(state$outcomes)) state$outcomes[[state$stage]] <- previous_status
  state$stage <- stage
  if(stage %in% names(state$outcomes)) state$outcomes[[stage]] <- 'running'
  atlas_lifecycle_event(state,'info','Stage started')
}

atlas_lifecycle_fail <- function(state,error=NULL) {
  state$status <- 'failed'
  known <- inherits(error,c('atlas_preflight_error','atlas_publication_error','atlas_integrity_error'))
  safe_field <- function(value,pattern) known && is.character(value) && length(value)==1L &&
    !is.na(value) && grepl(pattern,value)
  state$error_code <- if(safe_field(error$code,'^[a-z][a-z0-9_]{0,62}$')) error$code else 'unexpected_stage_error'
  state$error_resource <- if(safe_field(error$resource,'^[A-Za-z0-9_-]+[.](csv|json|tsv|txt)$')) error$resource else ''
  state$error <- paste0('Atlas ',state$stage,' failed: ',state$error_code,
    if(nzchar(state$error_resource))paste0(' (',state$error_resource,')') else '',
    '. Raw argument details withheld. Recovery status includes the safe cause and stage.')
  if(state$stage %in% names(state$outcomes)) state$outcomes[[state$stage]] <- 'failed'
  diagnostics <- atlas_lifecycle_event(state,'error',state$error)
  structure(list(message=paste0(state$error,' Diagnostics written to: ',diagnostics),call=NULL,
    stage=state$stage,code=state$error_code,resource=state$error_resource,diagnostics=diagnostics,run_dir=state$run_dir),class=c('atlas_build_error','error','condition'))
}

atlas_preflight_check <- function(code,resource,expr) {
  tryCatch(force(expr),error=function(e) stop(structure(list(message=paste(code,resource),call=NULL,
    code=code,resource=resource),class=c('atlas_preflight_error','error','condition'))))
}

atlas_execute_stages <- function(state, preflight, readiness, collect, preflight_only=FALSE, review=NULL) {
  tryCatch({
    map_path <- preflight()
    state$log_dirs <- c(state$log_dirs,file.path(state$run_dir,'logs'))
    if(preflight_only || !is.null(review)) {
      readiness_result <- readiness(map_path)
      if(preflight_only || !isTRUE(readiness_result$ready) || !isTRUE(review(readiness_result))) {
        state$status <- 'partial'
        state$stage <- 'preflight_finished'
        atlas_lifecycle_event(state,'info','Preflight finished. Collection and publication were not started.')
        return(invisible(c(list(preflight_only=TRUE,run_dir=state$run_dir,phase_outcomes=state$outcomes,
          overall_status='preflight_only',build_status=atlas_lifecycle_save(state)),readiness_result)))
      }
      atlas_lifecycle_event(state,'info','Operator confirmed collection after local review')
    }
    atlas_lifecycle_stage(state,'collection')
    result <- collect()
    if(isTRUE(result$release_held)) {
      state$status <- 'held'
      state$stage <- 'release_review'
      state$error_code <- 'release_held'
      state$error_resource <- ''
      state$error <- 'Release held. Review the private evidence before continuing.'
      state$outcomes[['collection']] <- 'partial'
      state$outcomes[['interpretation']] <- 'partial'
      state$outcomes[c('website','packaging')] <- 'held'
      result$build_status <- atlas_lifecycle_event(state,'warning',state$error)
      result$phase_outcomes <- state$outcomes
      result$overall_status <- 'held'
      return(invisible(result))
    }
    state$outcomes[['website']] <- 'complete'
    values <- setNames(result$completion$summary$value,result$completion$summary$metric)
    state$outcomes[['collection']] <- values[['collection_status']]
    state$outcomes[['interpretation']] <- values[['interpretation_status']]
    state$outcomes[['packaging']] <- 'complete'
    state$status <- if(all(state$outcomes=='complete'))'complete' else 'partial'
    state$stage <- 'finished'
    atlas_lifecycle_event(state,'info','Build finished; review separate phase outcomes')
    result$build_status <- atlas_lifecycle_save(state)
    result$phase_outcomes <- state$outcomes
    result$overall_status <- state$status
    invisible(result)
  },error=function(e) stop(atlas_lifecycle_fail(state,e)))
}

source_record_metadata <- function(record) {
  meta_names <- intersect(source_map_optional_metadata(), names(record))
  if (!length(meta_names)) return(data.frame(stringsAsFactors = FALSE))
  out <- as.data.frame(
    stats::setNames(lapply(meta_names, function(nm) as.character(record[[nm]][[1]] %||% "")), meta_names),
    stringsAsFactors = FALSE
  )
  out
}

append_source_metadata <- function(source_row, record) {
  metadata <- source_record_metadata(record)
  if (!ncol(metadata)) return(source_row)
  for (nm in names(metadata)) {
    source_row[[nm]] <- metadata[[nm]][[1]]
  }
  source_row
}

append_runtime_source_context <- function(source_row, plan_row, resolution_row) {
  source_row$chosen_strategy <- plan_row$chosen_strategy[[1]] %||% ""
  source_row$memory_status <- plan_row$memory_status[[1]] %||% ""
  source_row$resolution_status <- resolution_row$resolution_status[[1]] %||% ""
  source_row$db_name <- resolution_row$db_name[[1]] %||% ""
  source_row$schema <- resolution_row$schema[[1]] %||% ""
  source_row$table <- resolution_row$table[[1]] %||% ""
  source_row
}

failed_source_row <- function(record, message) {
  append_source_metadata(data.frame(
    table_name = record$table_name[[1]],
    source_type = record$source_type[[1]],
    source = record$source[[1]],
    profile_mode = record$profile_mode[[1]],
    load_status = "failed",
    n_rows = NA_integer_,
    n_cols = NA_integer_,
    id_column_guess = NA_character_,
    date_column_guess = NA_character_,
    min_date = NA_character_,
    max_date = NA_character_,
    schema_signature = NA_character_,
    profiled_at = atlas_timestamp(),
    message = message,
    stringsAsFactors = FALSE
  ), record)
}

skipped_source_row <- function(record, message) {
  append_source_metadata(data.frame(
    table_name = record$table_name[[1]],
    source_type = record$source_type[[1]],
    source = record$source[[1]],
    profile_mode = record$profile_mode[[1]],
    load_status = "skipped",
    n_rows = NA_integer_,
    n_cols = NA_integer_,
    id_column_guess = NA_character_,
    date_column_guess = NA_character_,
    min_date = NA_character_,
    max_date = NA_character_,
    schema_signature = NA_character_,
    profiled_at = atlas_timestamp(),
    message = message,
    stringsAsFactors = FALSE
  ), record)
}

safe_read_output_csv <- function(path, fallback = data.frame(stringsAsFactors = FALSE)) {
  if (is.null(path) || !length(path) || !nzchar(path[[1]] %||% "")) return(fallback)
  if (!file.exists(path)) return(fallback)
  tryCatch(read_delimited_file(path), error = function(e) fallback)
}

resource_catalog <- function(sources) {
  if (!nrow(sources)) return(sources)
  sources[, intersect(
    c(
      "table_name", "source_type", "source", "domain", "subdomain", "atlas_role",
      "load_status", "chosen_strategy", "memory_status", "resolution_status",
      "db_name", "schema", "table", "n_rows", "n_cols", "min_date", "max_date",
      "id_column_guess", "date_column_guess"
    ),
    names(sources)
  ), drop = FALSE]
}

add_source_context_to_column_outputs <- function(rows, sources) {
  if (!nrow(rows) || !nrow(sources)) return(rows)
  meta_names <- intersect(c("domain", "subdomain", "atlas_role"), names(sources))
  if (!length(meta_names)) return(rows)
  match_idx <- match(rows$table_name, sources$table_name)
  for (nm in rev(meta_names)) {
    rows[[nm]] <- ifelse(is.na(match_idx), NA_character_, as.character(sources[[nm]][match_idx]))
    rows <- rows[c(nm, setdiff(names(rows), nm))]
  }
  rows
}

source_availability_panel <- function(sources) {
  if (!nrow(sources)) {
    return(empty_df(source_type = character(), load_status = character(), n_sources = integer()))
  }
  aggregate(
    list(n_sources = sources$table_name),
    by = list(source_type = sources$source_type, load_status = sources$load_status),
    FUN = length
  )
}

