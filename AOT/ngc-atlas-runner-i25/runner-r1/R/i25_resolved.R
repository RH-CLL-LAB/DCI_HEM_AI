# Second reviewed edition. A separate display layer preserves the retained evidence and v1 lookup.
i25_resolved_pin <- function() "9d24eb6b41d7dba776d46faf467e3a132a4cc76769a6ad46a6ce760c6f83b8a2"
i25_reader_pin <- function() "67c6634a5d09d0364abd28837a3f179d86ce68cc6561c54f7405fd36a5f3b671"

i25_open_resolved <- function(root=".") {
  previous <- i25_open_definitions(root)
  base <- file.path(root,"config","i25-resolved")
  manifest <- file.path(base,"manifest.json")
  file <- file.path(base,"definitions.csv")
  i25_require(identical(i25_sha(manifest),i25_resolved_pin()),"Unverified second edition")
  meta <- jsonlite::fromJSON(manifest)
  i25_require(identical(meta$schema,"i25.exact-reference.2") &&
    identical(meta$previous,i25_reference_digest()) && identical(meta$editions,previous$manifest$editions) &&
    identical(meta$local_mapping,"unapproved") && identical(meta$observations,"not_collected") &&
    identical(meta$csv_sha256,i25_sha(file)),"Unverified resolved definitions")
  source <- i25_read_text(file)
  i25_contract(source,c("system","edition","source_row","code","start","end","label","full",
                        "axis","unit","context","disposition","reason","notice"))
  i25_require(identical(i25_sha(manifest),i25_resolved_pin()) && identical(i25_sha(file),meta$csv_sha256) &&
    nrow(source)==meta$rows && sum(source$disposition=="display")==meta$eligible,"Changed resolved release")
  delta <- source[nzchar(source$notice),]
  rm(source)
  hidden <- delta$disposition=="hold"
  i25_require(nrow(delta)==709L && sum(hidden)==1L && identical(delta$code[hidden],"FE14K0") &&
    all(delta$label[hidden]=="" & delta$full[hidden]=="") &&
    all(nzchar(delta$label[!hidden]) & nzchar(delta$full[!hidden])),"Invalid reviewed scope")
  lookup <- function(system,edition,code,day=NULL){
    # The original resolver enforces the literal key, date, snapshot and non-observation policy.
    ans <- previous$lookup(system,edition,code,day)
    ans$notice <- ""
    pending <- which(ans$state=="held")
    if(!length(pending))return(ans)
    event <- if(!is.null(day))rep_len(day,length(code)) else NULL
    for (i in pending) {
      rows <- which(delta$system==system & delta$edition==edition & delta$code==code[i])
      if(system=="DK-PATO")
        rows <- rows[delta$start[rows]<=event[i] & event[i]<=delta$end[rows]]
      i25_require(length(rows)==1L,"Review row missing or ambiguous")
      r <- delta[rows,]
      ans$notice[i] <- r$notice
      ans$reason[i] <- r$reason
      if(r$disposition=="display"){
        fields <- c("source_row","start","end","label","full","axis","unit","context")
        ans[i,fields] <- r[,fields]
        ans$state[i] <- "defined"
        if(r$context=="yes")ans$warning[i] <- "context_required"
      }
    }
    ans
  }
  lockEnvironment(environment(lookup),bindings=TRUE)
  list(lookup=lookup,manifest=meta)
}

i25_stage_reference <- function(root,stage,pin,synthetic,origin) {
  # Only an explicit offline rebuild can include this edition. Never use a folder sweep.
  i25_require(isTRUE(synthetic) && identical(origin,"offline_rebuild") &&
              identical(pin,i25_resolved_pin()),"Reference staging is limited to verified synthetic upgrades")
  verified <- i25_open_resolved(root)$manifest
  base <- file.path(root,"config","i25-resolved","web")
  path <- file.path(base,"manifest.json")
  i25_require(identical(i25_sha(path),i25_reader_pin()),"Unverified reader resource inventory")
  assets <- jsonlite::fromJSON(path,simplifyVector=FALSE)
  files <- c("index.html","index.js","reader.js",paste0("data/n",0:63,".js"),paste0("data/p",0:63,".js"))
  i25_require(identical(assets$pack,pin) && !anyDuplicated(names(assets$files)) &&
    setequal(names(assets$files),files) && assets$max_exact<=524288L,"Unexpected reference web contract")
  target <- file.path(stage,"reference")
  i25_require(!file.exists(target) && dir.create(file.path(target,"data"),recursive=TRUE),"Unsafe reference stage")
  for(name in c(files,"manifest.json")){
    from <- file.path(base,name)
    to <- file.path(target,name)
    expected <- if(name=="manifest.json") i25_reader_pin() else assets$files[[name]]
    i25_require(identical(i25_sha(from),expected) && file.copy(from,to,overwrite=FALSE) &&
                identical(i25_sha(to),expected),"Reference asset mismatch")
  }
  # The atlas home and clinical explorer can also stand alone with the option disabled.
  for(name in c("DALYCARE_atlas.html","DALYCARE_clinical.html","DALYCARE_outputs.html")){
    page <- file.path(stage,name)
    html <- paste(readLines(page,encoding="UTF-8",warn=FALSE),collapse="\n")
    insert <- function(text,anchor,value) {
      pos <- gregexpr(anchor,text,fixed=TRUE)[[1L]]
      i25_require(length(pos)==1L && pos[1L]>0L,"Reference integration anchor changed")
      sub(anchor,paste0(value,anchor),text,fixed=TRUE)
    }
    link <- '<a id="i25-terminology" href="reference/index.html">Code definitions</a>'
    html <- insert(html,"</div></nav>",link)
    if(name!="DALYCARE_atlas.html"){
      panel <- paste0('<p id="i25-terms-panel" hidden><a href="reference/index.html">Code definitions</a>',
        ' · January 2027 reference. Collection tables retain their original definitions and counts.</p>')
      html <- insert(html,'<p id="fixture-notice">',panel)
      html <- sub(">Search NPU reference<",">Search retained NPU reference<",html,fixed=TRUE)
    }
    writeBin(charToRaw(enc2utf8(paste0(html,"\n"))),page)
  }
  invisible(verified)
}
