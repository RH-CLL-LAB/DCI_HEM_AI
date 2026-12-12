# Keep released registry results on the first themed page, including across lazy shard boundaries.
atlas_order_registry_outcomes <- function(rows) {
  if (is.data.frame(rows)) {
    sources <- rows$table_name
    states <- rows$summary_status
  } else {
    sources <- vapply(rows, function(r) r$table_name, character(1))
    states <- vapply(rows, function(r) r$summary_status, character(1))
  }
  rank <- order(match(sources, unique(sources)), states != 'published', method='radix')
  if (is.data.frame(rows)) rows[rank, , drop=FALSE] else rows[rank]
}

# Reader information comes from project references and screened year/quality rows.
atlas_reader_year_limits <- function(canonical) {
  key <- function(source, field) paste(source, field, sep = "\n")
  years <- vapply(canonical$atlas_temporal_coverage_years, function(r) key(r$table_name, r$date_column), character(1))
  complete <- Filter(function(r) identical(r$dimension, 'year') && identical(r$collection_status, 'complete'), canonical$atlas_coverage_status)
  scoped <- setdiff(vapply(complete, function(r) key(r$table_name, r$column_name), character(1)), years)
  limitations <- Filter(function(r) key(r$table_name, r$date_column) %in% scoped &&
    identical(r$quality_state, 'unrecognised') && length(r$n_rows) == 1L && !is.na(r$n_rows), canonical$atlas_date_quality_counts)
  unname(lapply(limitations, function(r) list(source=r$table_name, field=r$date_column, records=r$n_rows)))
}

atlas_emit_reader_reference <- function(name,key,data,build_id,write) {
  write(paste0(name,'.js'), paste0('window.',key,' = ', atlas_bundle_json(list(build_id=build_id,data=data)),';\n'))
}

atlas_write_reader_guides <- function(stage, project_root, build_id, write, run_dir, run_id, minimum,
                                     config_directory=file.path(project_root,'config'), emit_reference=NULL,
                                     coverage=list()) {
  config <- function(name) {
    if(!dir.exists(config_directory))return(list())
    path <- atlas_confined_path(config_directory, paste0(name,'.json'))
    if(!file.exists(path)) return(list())
    if(file.info(path)$size > 2097152) stop('Reader reference exceeds the configuration budget',call.=FALSE)
    jsonlite::fromJSON(path,simplifyVector=FALSE)
  }
  emit <- if(is.null(emit_reference)) function(name,key,data) atlas_emit_reader_reference(name,key,data,build_id,write) else emit_reference
  flatten <- function(columns, rows, name) {
    csv_rows <- lapply(rows, function(r) lapply(r, function(v) if(is.list(v)) paste(unlist(v),collapse=' | ') else v))
    atlas_public_csv(file.path(stage,'downloads',name), columns, csv_rows)
  }
  text_value <- function(v)is.character(v) && length(v)==1L && !is.na(v)
  project <- function(rows, keys, list_key='') unname(lapply(rows, function(r) {
    if(!all(keys %in% names(r))) stop('Incomplete reader reference',call.=FALSE)
    valid <- vapply(keys,function(k)if(k==list_key)is.list(r[[k]]) && is.null(names(r[[k]])) && all(vapply(r[[k]],text_value,logical(1))) else text_value(r[[k]]),logical(1))
    if(!all(valid))stop('Invalid reader reference field',call.=FALSE)
    r[keys]
  }))
  guides <- config('study-guides')
  if(length(guides)) {
    reviewed <- list()
    for(audience in c('clinician','researcher',intersect('checklist',names(guides)))) {
      guide <- guides[[audience]]
      reviewed[[audience]] <- project(list(guide),c('title','intro'))[[1]]
      reviewed[[audience]]$steps <- lapply(guide$steps,function(step)
        project(list(step),intersect(c('heading','body','source','field','view','pair','action'),names(step)))[[1]])
    }
    if(length(guides$checklist$requirements)) {
      reviewed$checklist$requirements <- project(guides$checklist$requirements,c('left','right','dates','repeat','check'))
    }
    reviewed$operator <- lapply(guides$operator[c('rstudio','terminal','preflight')], function(v) project(list(v),c('title','steps','command'),'steps')[[1]])
    guides <- reviewed
  }
  emit('reader-guides','ATLAS_STUDY_GUIDES',guides)
  mapping <- config('resource-relationships')
  resource_keys <- c('id','label','domain','sources','row_grain','role','derivation','time_anchor','evidence')
  pair_keys <- c('id','left','right','label','basis','scope','route_status')
  resources <- project(mapping$resources, resource_keys,'sources')
  pairs <- project(mapping$pairs, pair_keys)
  unassigned_keys <- c('source','role','reason')
  unassigned <- project(mapping$unassigned_sources,unassigned_keys)
  measured <- list()
  if(length(pairs)) {
    source(file.path(project_root,'R/relationship_adapter.R'), local=TRUE, encoding='UTF-8')
    measured <- atlas_relationship_public(project_root,run_dir,run_id,minimum,config_directory)
  }
  limits <- Filter(function(r) r$dimension %in% c('year','region') &&
    r$collection_status != 'complete', coverage)
  emit('reader-resources','ATLAS_RESOURCES',list(resources=resources,pairs=pairs,measured=measured,
    unassigned_sources=unassigned,limits=project(limits,c('table_name','dimension','collection_status'))))
  flatten(resource_keys, resources, 'resource-guide.csv')
  flatten(pair_keys, pairs, 'resource-pairs.csv')
  flatten(unassigned_keys, unassigned, 'unassigned-sources.csv')
  review <- config('registry-field-review')
  keys <- c('table_name','source_column','label','topic','phase','definition_status','definition','source_id','locator','form_unit','form_codes','stored_evidence_status','review_action')
  fields <- project(review$fields, keys)
  ref_keys <- c('id','title','url','revision')
  refs <- project(review$sources, ref_keys)
  display <- config('reader-display')
  synonyms <- project(display$synonyms,c('table_name','source_column','terms'),'terms')
  suggestions <- project(display$search_routes,c('terms','label','route'),'terms')
  for(item in suggestions) {
    if(!grepl('^[a-z0-9-]+/[a-z0-9-]+$',item$route)) stop('Invalid search route',call.=FALSE)
  }
  index <- list()
  if(length(fields)) for(offset in seq(1L,length(fields),by=32L)) {
    page <- (offset-1L) %/% 32L+1L
    chunk <- fields[offset:min(offset+31L,length(fields))]
    emit(paste0('reader-review-',page), paste0('ATLAS_REVIEW_PAGE_',page), chunk)
    index <- c(index,lapply(chunk,function(r)c(r[c(keys[1:5],'definition')],list(page=page))))
  }
  emit('reader-review','ATLAS_REGISTRY_REVIEW',list(index=index,sources=refs,synonyms=synonyms,suggestions=suggestions))
  flatten(keys,fields,'registry-definition-review.csv')
  flatten(ref_keys,refs,'registry-definition-sources.csv')
  tables <- display$field_tables
  if(length(tables) && (!is.list(tables) || !is.null(names(tables)) ||
     !all(vapply(tables,function(v) text_value(v) && grepl('^[A-Za-z0-9_-]+$',v),logical(1)))))
    stop('Invalid reader display table reference', call.=FALSE)
  titles <- lapply(guides[intersect(c('clinician','researcher'),names(guides))], function(g) g$title)
  routes <- project(display$guide_routes,c('topic','audience','pair','pair_label'))
  pair_ids <- vapply(pairs,function(p) p$id,character(1))
  for(r in routes) {
    if(!grepl('^[a-z0-9-]+$',r$topic) || !r$audience %in% names(titles) ||
       nzchar(r$pair)!=nzchar(r$pair_label) || (nzchar(r$pair) && !r$pair %in% pair_ids))
      stop('Invalid walkthrough route reference',call.=FALSE)
  }
  notes <- project(display$date_notes,c('table','field','label','note'))
  list(date_notes=notes, sources=project(display$sources,c('table','label')), field_tables=as.list(tables),
       guide_titles=titles, guide_routes=routes)
}

