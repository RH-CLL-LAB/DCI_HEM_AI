atlas_bundle_json <- function(x) {
  encoded<-as.character(jsonlite::toJSON(x,auto_unbox=TRUE,null='null',na='null',digits=NA))
  # Some jsonlite/R combinations round finite DBL_MAX past the JSON/browser
  # boundary. Repair by encoding the original scalar graph at 17 digits, never
  # by clamping the rounded wire token or relaxing the browser finite check.
  if(grepl('e[+]?308',encoded)) {
    pattern<-'"(?:[^"\\\\]|\\\\.)*"(*SKIP)(*F)|-?[0-9]+(?:[.][0-9]+)?e[+]?308'
    tokens<-regmatches(encoded,gregexpr(pattern,encoded,perl=TRUE))[[1]]
    if(any(!is.finite(suppressWarnings(as.numeric(tokens))))) {
      precise<-function(v){
        if(is.null(v))return('null')
        if(is.list(v)&&identical(class(v),'list')&&all(names(attributes(v))%in%'names')){
          members<-vapply(v,precise,character(1));keys<-names(v)
          if(is.null(keys))return(paste0('[',paste(members,collapse=','),']'))
          if(anyNA(keys)||any(!nzchar(keys))||anyDuplicated(keys))stop('Extreme numeric JSON requires unique record keys',call.=FALSE)
          return(paste0('{',paste(paste0(vapply(keys,function(k)as.character(jsonlite::toJSON(k,auto_unbox=TRUE)),character(1)),':',members),collapse=','),'}'))
        }
        if(is.numeric(v)&&is.null(attributes(v))){
          values<-vapply(v,function(n)if(is.na(n))'null' else if(is.finite(n))sprintf('%.17g',n)else stop('Invalid finite transport number',call.=FALSE),character(1))
          return(if(length(values)==1L)values else paste0('[',paste(values,collapse=','),']'))
        }
        if(is.atomic(v)&&typeof(v)%in%c('character','logical')&&is.null(attributes(v)))return(as.character(jsonlite::toJSON(v,auto_unbox=TRUE,null='null',na='null')))
        stop('Extreme numeric JSON shape unsupported; use scalar records',call.=FALSE)
      }
      encoded<-precise(x)
    }
  }
  encoded
}

atlas_transport_limit <- function(max_bytes) {
  if(!is.numeric(max_bytes) || length(max_bytes)!=1L || !is.finite(max_bytes) ||
     max_bytes<=0 || max_bytes!=floor(max_bytes)) stop('Invalid transport byte limit',call.=FALSE)
  min(67108864,max_bytes)
}

atlas_transport_record <- function(x) {
  is.list(x) && identical(class(x),'list') &&
    all(names(attributes(x)) %in% 'names') && !is.null(names(x)) &&
    !anyNA(names(x)) && all(nzchar(names(x))) && !anyDuplicated(names(x))
}

atlas_transport_named_list <- function(x) {
  is.list(x) && identical(class(x),'list') &&
    all(names(attributes(x)) %in% 'names') && !is.null(names(x))
}

atlas_transport_wire_keys <- function(x) {
  keys <- names(x)
  missing <- is.na(keys) | !nzchar(keys)
  keys[missing] <- as.character(seq_along(keys))[missing]
  make.unique(keys)
}

atlas_transport_array <- function(x) is.list(x) && is.null(attributes(x))

atlas_transport_alias_record <- function(x) {
  keys <- names(x)
  if(!is.list(x) || is.null(keys) || anyNA(keys) || any(!nzchar(keys)) || anyDuplicated(keys)) return(FALSE)
  if(atlas_transport_record(x)) return(TRUE)
  # Compare the complete record spelling to prove exact ordered key identities,
  # rather than accepting any attribute-bearing value that merely starts with '{'.
  members <- vapply(seq_along(x),function(i)
    paste0(atlas_bundle_json(keys[[i]]),':',atlas_bundle_json(x[[i]])),character(1))
  identical(atlas_bundle_json(x),paste0('{',paste(members,collapse=','),'}'))
}

atlas_transport_alias_array_json <- function(x) {
  if(!is.list(x) || !is.null(names(x))) return(NULL)
  encoded <- atlas_bundle_json(x)
  if(!startsWith(encoded,'[') || !endsWith(encoded,']')) return(NULL)
  encoded
}

atlas_transport_string_codes <- function(x) {
  codes <- suppressWarnings(utf8ToInt(enc2utf8(x)))
  if(anyNA(codes) || any(codes>=55296L & codes<=57343L)) stop('Invalid transport Unicode',call.=FALSE)
  codes
}

atlas_transport_string_usage <- function(x) {
  codes <- atlas_transport_string_codes(x)
  2+sum(ifelse(codes %in% c(34L,92L,8L,9L,10L,12L,13L),2,
    ifelse(codes<32L,6,ifelse(codes<128L,1,ifelse(codes<2048L,2,ifelse(codes<65536L,3,4))))))
}

atlas_transport_json_usage <- function(text,max_bytes=67108864,depth=0L,reject_proto=FALSE) {
  limit <- atlas_transport_limit(max_bytes); codes <- atlas_transport_string_codes(text)
  n <- length(codes); pos <- 1L; total <- 0
  add <- function(amount) {
    total <<- total+amount
    if(total>limit) stop('Transport normalized byte budget exceeded',call.=FALSE)
  }
  skip <- function() while(pos<=n && codes[[pos]] %in% c(9L,10L,13L,32L)) pos <<- pos+1L
  take <- function(code) {
    skip()
    if(pos>n || codes[[pos]]!=code) stop('Invalid serialized transport shape',call.=FALSE)
    pos <<- pos+1L
  }
  string <- function(key=FALSE) {
    take(34L); add(2); key_codes <- integer()
    while(pos<=n && codes[[pos]]!=34L) {
      code <- codes[[pos]]; pos <<- pos+1L
      if(code==92L) {
        if(pos>n) stop('Invalid serialized transport string',call.=FALSE)
        escape <- codes[[pos]]; pos <<- pos+1L
        if(escape==117L) {
          hex <- function() {
            if(pos+3L>n) stop('Invalid serialized transport Unicode',call.=FALSE)
            digits <- intToUtf8(codes[pos:(pos+3L)]); pos <<- pos+4L
            if(!grepl('^[0-9a-fA-F]{4}$',digits)) stop('Invalid serialized transport Unicode',call.=FALSE)
            strtoi(digits,16L)
          }
          code <- hex()
          if(code>=55296L && code<=56319L) {
            if(pos+1L>n || codes[[pos]]!=92L || codes[[pos+1L]]!=117L) stop('Invalid transport Unicode',call.=FALSE)
            pos <<- pos+2L; low <- hex()
            if(low<56320L || low>57343L) stop('Invalid transport Unicode',call.=FALSE)
            code <- 65536L+(code-55296L)*1024L+low-56320L
          } else if(code>=56320L && code<=57343L) stop('Invalid transport Unicode',call.=FALSE)
        } else {
          escaped <- c(`34`=34L,`92`=92L,`47`=47L,`98`=8L,`116`=9L,`110`=10L,`102`=12L,`114`=13L)
          code <- escaped[[as.character(escape)]]
          if(is.null(code)) stop('Invalid serialized transport string',call.=FALSE)
        }
      } else if(code<32L) stop('Invalid serialized transport string',call.=FALSE)
      add(if(code %in% c(34L,92L,8L,9L,10L,12L,13L)) 2 else if(code<32L) 6 else
        if(code<128L) 1 else if(code<2048L) 2 else if(code<65536L) 3 else 4)
      if(key && reject_proto) key_codes <- c(key_codes,code)
    }
    take(34L)
    if(key && reject_proto && identical(key_codes,utf8ToInt('__proto__'))) stop('Unsafe classic-script __proto__ property',call.=FALSE)
  }
  value <- function(level) {
    if(level>128L) stop('Transport JSON depth exceeded',call.=FALSE)
    skip()
    if(pos>n) stop('Invalid serialized transport value',call.=FALSE)
    code <- codes[[pos]]
    if(code==34L) return(string())
    if(code %in% c(91L,123L)) {
      object <- code==123L; close <- if(object)125L else 93L
      pos <<- pos+1L;add(2);skip()
      if(pos<=n && codes[[pos]]==close) {pos <<- pos+1L;return(invisible(NULL))}
      repeat {
        if(object) {string(TRUE);take(58L);add(1)}
        value(level+1L);skip()
        if(pos<=n && codes[[pos]]==close) {pos <<- pos+1L;break}
        take(44L);add(1)
      }
      return(invisible(NULL))
    }
    start <- pos
    while(pos<=n && !codes[[pos]] %in% c(9L,10L,13L,32L,44L,93L,125L)) pos <<- pos+1L
    token <- intToUtf8(codes[start:(pos-1L)])
    if(token %in% c('null','true','false')) add(if(token=='false')5 else 4) else {
      if(!grepl('^-?(0|[1-9][0-9]*)(\\.[0-9]+)?([eE][+-]?[0-9]+)?$',token) ||
         !is.finite(suppressWarnings(as.numeric(token)))) stop('Invalid finite transport number',call.=FALSE)
      add(32)
    }
  }
  value(depth);skip()
  if(pos<=n) stop('Invalid serialized transport suffix',call.=FALSE)
  total
}

atlas_transport_usage <- function(x,max_bytes=67108864,reject_proto=FALSE) {
  limit <- atlas_transport_limit(max_bytes); total <- 0
  add <- function(amount) {
    total <<- total+amount
    if(total>limit) stop('Transport normalized byte budget exceeded',call.=FALSE)
  }
  walk <- function(value,depth) {
    if(depth>128L) stop('Transport JSON depth exceeded',call.=FALSE)
    if(is.null(value)) {add(4);return(invisible(NULL))}
    if(is.numeric(value) && (any(is.nan(value)) || any(!is.na(value) & !is.finite(value)))) stop('Invalid finite transport number',call.=FALSE)
    if(is.character(value)) for(s in value[!is.na(value)]) atlas_transport_string_codes(s)
    record <- atlas_transport_named_list(value); array <- atlas_transport_array(value)
    if(record || array) {
      add(2+max(0,length(value)-1L))
      keys <- if(record) atlas_transport_wire_keys(value) else NULL
      for(i in seq_along(value)) {
        if(record) {
          key <- keys[[i]]
          if(reject_proto && identical(key,'__proto__')) stop('Unsafe classic-script __proto__ property',call.=FALSE)
          add(atlas_transport_string_usage(key)+1)
        }
        walk(value[[i]],depth+1L)
      }
    } else if(is.atomic(value) && is.null(attributes(value)) && length(value)==1L &&
              typeof(value) %in% c('character','logical','integer','double')) {
      if(is.na(value)) add(4) else if(is.character(value)) add(atlas_transport_string_usage(value)) else
        if(is.logical(value)) add(if(value)4 else 5) else add(32)
    } else {
      if(is.environment(value) || is.function(value) || is.language(value) || isS4(value)) stop('Invalid transport R shape',call.=FALSE)
      add(atlas_transport_json_usage(atlas_bundle_json(value),limit-total,depth,reject_proto))
    }
    invisible(NULL)
  }
  walk(x,0L);total
}

atlas_transport_scalar <- function(x) {
  is.null(x) || (is.atomic(x) && is.null(attributes(x)) && length(x)==1L && !is.na(x) &&
    (is.character(x) || is.logical(x) || (is.numeric(x) && is.finite(x))))
}

atlas_transport_pack <- function(payload,limits=list(tables=4096L,path_depth=16L,schemas_per_table=64L,
  keys_per_schema=64L,key_utf8_bytes=128L,rows=100000L,cells=1000000L)) {
  descriptors <- list(); packed_rows <- packed_cells <- 0
  safe_component <- function(key) nzchar(key) && !key %in% c('__proto__','constructor','prototype') &&
    nchar(enc2utf8(key),type='bytes')<=limits$key_utf8_bytes
  candidate <- function(rows,path) {
    if(!atlas_transport_array(rows) || length(rows)<2L || !length(path) ||
       length(path)>limits$path_depth || !all(vapply(path,safe_component,logical(1))) ||
       length(descriptors)>=limits$tables || length(rows)+packed_rows>limits$rows) return(NULL)
    schemas <- packed <- list();cells <- 0
    for(i in seq_along(rows)) {
      row <- rows[[i]]; keys <- names(row)
      if(!atlas_transport_record(row) || !length(row) || length(row)>limits$keys_per_schema ||
         !all(vapply(keys,safe_component,logical(1))) || !all(vapply(row,atlas_transport_scalar,logical(1)))) return(NULL)
      cells <- cells+length(row)
      if(cells+packed_cells>limits$cells) return(NULL)
      keys <- as.list(keys)
      index <- which(vapply(schemas,identical,logical(1),keys))
      if(!length(index)) {
        if(length(schemas)>=limits$schemas_per_table) return(NULL)
        schemas[[length(schemas)+1L]] <- keys;index <- length(schemas)
      }
      packed[[i]] <- c(list(as.integer(index-1L)),unname(row))
    }
    descriptor <- list(path=path,schemas=schemas,rows=packed)
    # Replacing the array costs null (4), the descriptor, and one array separator.
    before <- nchar(enc2utf8(atlas_bundle_json(rows)),type='bytes')
    after <- 4+nchar(enc2utf8(atlas_bundle_json(descriptor)),type='bytes')+as.integer(length(descriptors)>0L)
    if(after>=before) return(NULL)
    list(descriptor=descriptor,cells=cells)
  }
  visit <- function(node,path=list()) {
    if(!atlas_transport_record(node)) return(node)
    for(key in names(node)) {
      next_path <- c(path,list(key)); value <- node[[key]]
      selected <- candidate(value,next_path)
      if(!is.null(selected)) {
        descriptors[[length(descriptors)+1L]] <<- selected$descriptor
        packed_rows <<- packed_rows+length(value);packed_cells <<- packed_cells+selected$cells
        node[key] <- list(NULL)
      } else if(atlas_transport_record(value)) node[key] <- list(visit(value,next_path))
    }
    node
  }
  list(payload=visit(payload),row_tables=descriptors)
}

atlas_bundle_field_labels <- function(dictionary) {
  labels <- list()
  for(row in dictionary) {
    if(!is.list(row) || !identical(row[['kind']],'field')) next
    values <- lapply(c('system','code','label'),function(key)row[[key]])
    valid <- vapply(values,function(v)is.character(v) && length(v)==1L && !is.na(v) && nzchar(trimws(v,whitespace='[\\h\\v]')),logical(1))
    if(!all(valid)) stop('Invalid field label dictionary row',call.=FALSE)
    source <- values[[1]];field <- values[[2]];label <- values[[3]]
    if(source %in% c('__proto__','constructor','prototype') || field %in% c('__proto__','constructor','prototype')) stop('Unsafe field label dictionary key',call.=FALSE)
    fields <- labels[[source]]
    if(field %in% names(fields) && !identical(fields[[field]],label)) stop('Conflicting field label dictionary pair',call.=FALSE)
    if(is.null(fields)) fields <- list()
    fields[[field]] <- label;labels[[source]] <- fields
  }
  labels
}

atlas_site_destination <- function(site_dir) {
  if(!is.character(site_dir) || length(site_dir)!=1L || is.na(site_dir) || !nzchar(site_dir))
    stop('Unsafe site destination',call.=FALSE)
  path <- gsub('\\\\','/',path.expand(site_dir))
  if(basename(path) %in% c('','.','..') || grepl('(^|/)\\.\\.(/|$)',path)) stop('Unsafe site destination',call.=FALSE)
  if(!grepl('^/|^[A-Za-z]:/',path)) path <- file.path(getwd(),path)
  path <- gsub('/\\./','/',path)
  path <- sub('/+$','',path)
  ancestor <- path
  repeat {
    link <- suppressWarnings(Sys.readlink(ancestor))
    if(any(!is.na(link) & nzchar(link))) stop('Unsafe linked site destination',call.=FALSE)
    if(dir.exists(ancestor)) {
      canonical <- normalizePath(ancestor,winslash='/',mustWork=TRUE)
      expected <- ancestor
      if(.Platform$OS.type=='windows') {canonical <- tolower(canonical);expected <- tolower(expected)}
      if(!identical(sub('/+$','',canonical),sub('/+$','',expected))) stop('Unsafe linked site destination',call.=FALSE)
    } else if(file.exists(ancestor)) stop('Unsafe file destination',call.=FALSE)
    parent <- dirname(ancestor)
    if(identical(parent,ancestor)) break
    ancestor <- parent
  }
  parent <- dirname(path)
  if(!dir.exists(parent) && !dir.create(parent,recursive=TRUE,showWarnings=FALSE)) stop('Site parent is not writable',call.=FALSE)
  probe <- tempfile('.atlas-write-check-',tmpdir=parent)
  on.exit(if(dir.exists(probe)) unlink(probe,recursive=TRUE),add=TRUE)
  if(!dir.create(probe,showWarnings=FALSE) ||
     !isTRUE(suppressWarnings(file.create(file.path(probe,'probe'))))) stop('Site parent is not writable',call.=FALSE)
  file.path(normalizePath(parent,winslash='/',mustWork=TRUE),basename(path))
}

atlas_write_table_shards <- function(table, rows, write, build_id, registration_object,
                                     row_limit=250L, target_bytes=262144L,
                                     source_of=NULL, locator=NULL, required=TRUE) {
  id <- table$id
  if (!grepl('^[A-Za-z0-9_-]+$',id)) stop('Invalid table identity',call.=FALSE)
  if (!grepl('^window[.][A-Za-z_][A-Za-z_0-9]*$',registration_object)) stop('Invalid registration object',call.=FALSE)
  total <- 0
  registration <- function(table_id,shard_id,rows) {
    data <- paste0('[',paste(unlist(rows,use.names=FALSE),collapse=','),']')
    script <- paste0(registration_object,'.register(',atlas_bundle_json(list(schema_version=1L,build_id=build_id,table_id=table_id,shard_id=shard_id,rows_json=data)),');\n')
    list(data=data,script=script,bytes=nchar(enc2utf8(data),type='bytes'))
  }
  fits <- function(x) x$bytes<=262144 && nchar(enc2utf8(x$script),type='bytes')<=262144
  table$rows <- NULL;table$shards <- list()
  if(identical(table$status,'snapshot_preview')) table$status <- 'limited'
  parts <- list();pending <- list();pending_bytes <- 2
  pending_script_bytes <- nchar(enc2utf8(registration(id,'s0001',list())$script),type='bytes')
  pending_source<-NULL
  for(row in rows) {
    for(column in table$columns) {
      v <- row[[column$key]]
      valid <- is.null(v) || (length(v)==1 && switch(column$type,string=is.character(v),boolean=is.logical(v),number=is.numeric(v) && is.finite(v),FALSE))
      if(!valid) stop('Typed evidence mismatch: ',id,call.=FALSE)
    }
    serialized <- atlas_bundle_json(row)
    # String escaping is additive across serialized row fragments. Count each
    # fragment once, plus the array's brackets and separators, rather than
    # serializing every growing pending shard again for its byte limits.
    row_bytes <- nchar(enc2utf8(serialized),type='bytes')
    escaped_bytes <- nchar(enc2utf8(atlas_bundle_json(serialized)),type='bytes')-2
    separator <- as.integer(length(pending)>0L)
    row_source <- if (is.null(source_of)) NULL else source_of(row)
    if((length(pending)>0L&&!is.null(source_of)&&!identical(row_source,pending_source)) || length(pending)>=row_limit || pending_bytes+separator+row_bytes>target_bytes ||
       pending_script_bytes+separator+escaped_bytes>target_bytes) {
      if(length(pending)) parts[[length(parts)+1L]] <- pending
      pending <- list();pending_bytes <- 2;separator <- 0L
      pending_script_bytes <- nchar(enc2utf8(registration(id,sprintf('s%04d',length(parts)+1L),list())$script),type='bytes')
      if(pending_bytes+row_bytes>262144 || pending_script_bytes+escaped_bytes>262144) {
        if(isTRUE(required)) stop('Required table row exceeds shard limit',call.=FALSE)
        parts <- list();rows <- list();table$status <- 'unavailable';table$reason <- 'Row exceeds public shard byte limit';table$complete <- FALSE;break
      }
    }
    pending_source<-row_source
    pending[[length(pending)+1L]] <- serialized
    pending_bytes <- pending_bytes+separator+row_bytes
    pending_script_bytes <- pending_script_bytes+separator+escaped_bytes
  }
  if(length(pending)) parts[[length(parts)+1L]] <- pending
  table$represented_row_count <- length(rows)
  for(i in seq_along(parts)) {
    shard_id <- sprintf('s%04d',i);item <- registration(id,shard_id,parts[[i]])
    if(!fits(item)) stop('Table shard exceeds byte limit',call.=FALSE)
    relative <- paste0('output-shards/',id,'-',shard_id,'.js');write(relative,item$script)
    total <- total+item$bytes
    table$shards[[i]] <- list(id=shard_id,src=relative,rows=length(parts[[i]]),bytes=item$bytes,asset_bytes=nchar(enc2utf8(item$script),type='bytes'))
    if(!is.null(locator)) table$shards[[i]]$fields <- lapply(jsonlite::fromJSON(item$data,simplifyVector=FALSE), locator)
  }
  descriptor <- list(schema_version=1L,build_id=build_id,table=table)
  write(paste0('table-descriptors/',id,'.js'),paste0(registration_object,'.registerDescriptor(',atlas_bundle_json(descriptor),');\n'))
  list(table=table,rows=rows,bytes=total)
}

