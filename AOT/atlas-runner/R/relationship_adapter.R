# The local resource catalog is documentation. Only reviewed pair bindings
# can authorize database work; stored aggregate evidence is screened again.
relationship_read_config <- function(root,config_directory=file.path(root,'config')) {
  path <- file.path(config_directory,'resource-relationships.json')
  if (!file.exists(path)) return(NULL)
  bindings_path <- file.path(config_directory,'relationship-bindings.json')
  map <- jsonlite::read_json(path,simplifyVector=FALSE)
  bindings <- if(file.exists(bindings_path))jsonlite::read_json(bindings_path,simplifyVector=FALSE) else list(version=1L,pairs=list())
  ids <- vapply(map$resources,'[[','','id')
  pairs <- vapply(map$pairs,'[[','','id')
  bound <- vapply(bindings$pairs,'[[','','id')
  valid_pair <- function(p) p$left %in% ids && p$right %in% ids && p$left!=p$right &&
    p$route_status %in% c('reviewed_same_database','requires_bridge','needs_review')
  if (map$version!=1 || bindings$version!=1 || anyDuplicated(ids) || anyDuplicated(pairs) ||
      anyNA(pairs) || any(!grepl('^[[:alnum:]][[:alnum:]_.-]{0,127}$',pairs)) ||
      anyDuplicated(bound) || !all(bound %in% pairs) || !all(vapply(map$pairs,valid_pair,logical(1)))) {
    stop('Invalid relationship resource configuration',call.=FALSE)
  }
  for (binding in bindings$pairs) {
    pair <- map$pairs[[match(binding$id,pairs)]]
    for (side in c('left','right')) {
      specification <- binding[[side]]
      resource <- map$resources[[match(pair[[side]],ids)]]
      columns <- c('source','database','schema','table','key','type')
      if (!setequal(names(specification),columns) ||
          !all(vapply(specification,function(s) is.character(s) && length(s)==1L && nzchar(s),logical(1))) ||
          !specification$source %in% resource$sources)
        stop('Invalid relationship source binding',call.=FALSE)
    }
  }
  hash <- function(f) digest::digest(readBin(f,'raw',n=file.info(f)$size),algo='sha256',serialize=FALSE)
  binding_hash <- if(file.exists(bindings_path)) hash(bindings_path) else 'absent'
  list(map=map,bindings=setNames(bindings$pairs,bound),hash=paste(hash(path),binding_hash,sep='.'))
}

relationship_receipt_path <- function(run_dir,filename='relationship_evidence.csv') {
  if (!is.character(filename) || length(filename)!=1L ||
      !filename %in% c('relationship_evidence.csv','relationship-support.csv'))
    stop('Invalid relationship receipt name',call.=FALSE)
  if (length(run_dir)!=1L || is.na(run_dir) || !nzchar(run_dir)) return('')
  root <- normalizePath(run_dir,winslash='/',mustWork=TRUE)
  directory <- file.path(root,'logs')
  if (dir.exists(directory) && !identical(directory,normalizePath(directory,winslash='/',mustWork=TRUE)))
    stop('Relationship receipt directory must belong to selected run',call.=FALSE)
  receipt <- file.path(directory,filename)
  if (file.exists(receipt) && !identical(receipt,normalizePath(receipt,winslash='/',mustWork=TRUE)))
    stop('Relationship receipt cannot use an alias',call.=FALSE)
  if (!startsWith(receipt,paste0(root,'/'))) stop('Relationship receipt outside selected run',call.=FALSE)
  receipt
}

relationship_measure <- function(pair,binding,resolution,adapter,deadline,build_sql,group_counts,
                                 lookup_key=registry_summary_person_key_config,execute_query=atlas_clinical_probe_query) {
  stop_with <- function(status) list(status=status,cells=NULL)
  if (pair$route_status=='requires_bridge') return(stop_with('requires_bridge'))
  if (pair$route_status!='reviewed_same_database' || !isTRUE(binding$reviewed)) return(stop_with('needs_review'))
  a <- binding$left
  b <- binding$right
  if (!identical(a$database,b$database)) return(stop_with('requires_bridge'))
  # Production measurement accepts exact reviewed identity types. Textual
  # matching and collation transformations need their own reviewed contract.
  if (!identical(a$type,b$type) || !a$type %in% c('integer','bigint','smallint','uuid') ||
      identical(a$source,b$source)) return(stop_with('binding_mismatch'))
  if (deadline<=proc.time()[['elapsed']]) return(stop_with('budget_skipped'))
  if (is.null(adapter) || !a$database %in% names(adapter$connections)) return(stop_with('source_unavailable'))
  conn <- adapter$connections[[a$database]]
  if (registry_summary_db_dialect(conn)!='postgres') return(stop_with('source_unavailable'))
  for (side in list(a,b)) {
    row <- resolution[resolution$table_name==side$source,,drop=FALSE]
    if (nrow(row)!=1 || !identical(row$resolution_status[[1]],'resolved')) return(stop_with('source_unavailable'))
    if (!identical(row$db_name[[1]],side$database) || !identical(row$schema[[1]],side$schema) ||
        !identical(row$table[[1]],side$table)) return(stop_with('binding_mismatch'))
    key <- lookup_key(side$source)
    if (!isTRUE(key$reviewed) || !identical(key$key,side$key)) return(stop_with('needs_review'))
  }
  probe <- function(sql) {
    remaining <- floor((deadline-proc.time()[['elapsed']])*1000)/1000
    if (remaining<=0) return(list(status='budget_skipped',groups=NULL))
    execute_query(conn,sql,remaining)
  }
  failed <- function(query) stop_with(if (query$status %in% c('resource_limit','budget_skipped')) 'budget_skipped' else 'query_failed')
  quote <- function(value) as.character(DBI::dbQuoteString(conn,value))
  constraint <- function(side) paste0('(table_schema=',quote(side$schema),' AND table_name=',quote(side$table),
    ' AND column_name=',quote(side$key),' AND data_type=',quote(side$type),')')
  schema <- probe(paste('SELECT COUNT(*) AS n FROM information_schema.columns WHERE current_database() =',
                        quote(a$database),'AND (',constraint(a),'OR',constraint(b),')'))
  if (!identical(schema$status,'ok')) return(failed(schema))
  if (!is.data.frame(schema$groups) || !identical(names(schema$groups),'n') ||
      !identical(as.numeric(schema$groups$n),2)) return(stop_with('binding_mismatch'))
  query <- probe(build_sql(conn,a,b))
  if (identical(query$status,'ok')) return(group_counts(query$groups))
  failed(query)
}

atlas_collect_relationships <- function(project_root,run_dir,run_id,resolution,adapter,k,
                                        config_directory=file.path(project_root,'config'),
                                        lookup_key=registry_summary_person_key_config,query=atlas_clinical_probe_query) {
  source(file.path(project_root,'R','relationship_evidence.R'),local=environment())
  cfg <- relationship_read_config(project_root,config_directory)
  if (is.null(cfg) || !length(cfg$map$pairs)) return(invisible(NULL))
  deadline <- proc.time()[['elapsed']] + 60
  support <- list()
  rows <- lapply(cfg$map$pairs,function(pair) {
    result <- tryCatch(relationship_measure(pair,cfg$bindings[[pair$id]],resolution,adapter,deadline,
                                            relationship_sql,relationship_groups,lookup_key,query),
                       error=function(e) {
                         if (inherits(e,'atlas_snapshot_error')) stop(e)
                         list(status='query_failed',cells=NULL)
                       })
    support[[length(support)+1L]] <<- relationship_support(pair$id,result,k)
    row <- data.frame(run_id=run_id,pair_id=pair$id,policy_hash=cfg$hash,
                      minimum_cell_count=k,status=result$status,stringsAsFactors=FALSE)
    for (field in relationship_cells())
      row[[field]] <- if (is.null(result$cells)) NA_character_ else sprintf('%.0f',result$cells[[field]])
    row
  })
  path <- relationship_receipt_path(run_dir)
  utils::write.csv(do.call(rbind,rows),path,row.names=FALSE,na='',fileEncoding='UTF-8')
  metrics <- data.frame(run_id=run_id,policy_hash=cfg$hash,minimum_cell_count=k,do.call(rbind,support))
  utils::write.csv(metrics,relationship_receipt_path(run_dir,'relationship-support.csv'),
                   row.names=FALSE,na='',fileEncoding='UTF-8')
  invisible(path)
}

atlas_relationship_public <- function(project_root,run_dir,run_id,k,config_directory=file.path(project_root,'config')) {
  source(file.path(project_root,'R','relationship_evidence.R'),local=environment())
  cfg <- relationship_read_config(project_root,config_directory)
  if (is.null(cfg)) return(list())
  path <- relationship_receipt_path(run_dir)
  fields <- relationship_cells()
  columns <- c('run_id','pair_id','policy_hash','minimum_cell_count','status',fields)
  stored <- if (file.exists(path) && file.info(path)$size<=1048576)
    tryCatch(utils::read.csv(path,colClasses='character',check.names=FALSE,na.strings='',
                             fileEncoding='UTF-8',stringsAsFactors=FALSE,row.names=NULL,fill=FALSE),
             warning=function(w)NULL,error=function(e)NULL)
  valid <- is.character(run_id) && length(run_id)==1L && !is.na(run_id) && nzchar(run_id) &&
    is.numeric(k) && length(k)==1L && is.finite(k) && k>=5 && k==floor(k) &&
    !is.null(stored) && identical(names(stored),columns) && !anyDuplicated(stored$pair_id) &&
    !anyNA(stored[c('run_id','pair_id','policy_hash')]) && all(stored$run_id==run_id) &&
    all(stored$policy_hash==cfg$hash) && all(stored$pair_id %in% vapply(cfg$map$pairs,'[[','','id'))
  lapply(cfg$map$pairs,function(p) {
    blank <- function(state) relationship_outcome(p$id,state)
    if (p$route_status=='requires_bridge') return(blank('requires_bridge'))
    if (p$route_status!='reviewed_same_database' || !isTRUE(cfg$bindings[[p$id]]$reviewed)) return(blank('needs_review'))
    if (!file.exists(path)) return(blank('not_collected'))
    if (!valid) return(blank('invalid_evidence'))
    row <- stored[stored$pair_id==p$id,,drop=FALSE]
    if (!nrow(row)) return(blank('not_collected'))
    values <- unlist(row[fields],use.names=TRUE)
    if (row$status %in% relationship_terminal_status() && all(is.na(values))) return(blank(row$status))
    if (!identical(row$status,'complete') || anyNA(values) ||
        !all(grepl('^(0|[1-9][0-9]{0,15})$',values)) ||
        is.na(row$minimum_cell_count) || !grepl('^[1-9][0-9]{0,15}$',row$minimum_cell_count)) return(blank('invalid_evidence'))
    archived <- as.numeric(row$minimum_cell_count)
    if (archived<5 || !is.finite(archived)) return(blank('invalid_evidence'))
    relationship_release(p$id,setNames(as.numeric(values),fields),max(archived,k))
  })
}
