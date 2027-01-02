# All inputs are manufactured. No credentials, source callbacks or imported
# references are used. Derived review state lives beside each immutable site.
i25_pilot_batch <- function(seed="e87afa6d368e9c3d",previous=character(),suspended=character()) {
  pilot <- i25_pilot_decisions()
  # Local relationship proposal, outside the two reference-only reviews.
  # The conflicting specimen is a hard stop, even after human endorsement.
  local <- pilot[pilot$task=="Q-7",]
  local$task <- "Q-LOCAL"; local$relation <- "local_group"
  local$proposed <- "Amber series"; local$alternative <- "Reference requires green"
  local$critique_a <- local$critique_b <- local$adjudication <- "Local proposal outside review"
  local$decision_id <- paste0("D-",i25_hash(local))
  alias <- pilot[pilot$task=="Q-1",]
  alias$task <- "Q-DISPLAY"; alias$relation <- "display_label"
  alias$alternative <- alias$proposed
  alias$proposed <- paste0(alias$proposed," (",alias$specimen,")")
  alias$action <- "pending"; alias$reason <- "display_change"
  alias$critique_a <- alias$critique_b <- alias$adjudication <- "Curator decides display wording"
  alias$decision_id <- paste0("D-",i25_hash(alias))
  i25_batch(rbind(pilot,local,alias),"FICT-LAB","analysiscode",seed,previous,suspended)
}
i25_pilot_measurement_policy <- function() {
  list(stream="FICT-S",result_scope="valid_uncensored",
    basis=list(person_median="One median per person per period after unit conversion",
               reading="Each valid uncensored reading after unit conversion"),
    denominator=list(person_median="people_with_valid_readings",reading="valid_readings"),
    denominator_n="Sum of screened band counts for this period and basis",
    quantile_method="nearest_rank_ceiling_np",rank="ceiling(denominator_n * p)",
    bounds_type7=FALSE,
    spread="Bounds apply only to nearest-rank Q3 minus nearest-rank Q1. They do not bound the interpolated type 7 IQR.",
    intervals="Bands include the lower edge and exclude the upper edge. Blank outer edges and blank upper spread bounds are open.")
}

# This closed pilot requests a joint grant for both bases, their bands and
# totals. Derive N only from those screened counts, never from internal data.
i25_pilot_distributions <- function(m) {
  # A status string alone cannot establish that the submitted tables still
  # match every authorised period, count, bound and current threshold.
  fresh <- i25_measurement_pilot(i25_measurement_pilot_release("joint"))$researcher
  i25_require(identical(fresh$status,"screened_synthetic") && identical(m,fresh),"withheld")
  q <- m$estimates
  b <- m$bands
  policy <- i25_pilot_measurement_policy()
  i25_require(identical(names(q),c("period","basis","unit","q1_band","median_band","q3_band",
      "nearest_rank_iqr_lower","nearest_rank_iqr_upper","quantile_method","denominator","result_scope")) &&
    identical(names(b),c("period","basis","unit","band","lower","upper","n")) &&
    all(q$quantile_method==policy$quantile_method) && all(q$result_scope==policy$result_scope) &&
    identical(q$denominator,unname(unlist(policy$denominator[q$basis]))),
    "Unverified measurement scope")
  q <- q[order(match(q$period,unique(q$period)),match(q$basis,names(policy$basis))),]
  id <- function(x) with(x,i25_key(period,basis,unit))
  key <- id(q)
  groups <- match(id(b),key)
  i25_require(!anyDuplicated(key) && !anyNA(groups) &&
    setequal(groups,seq_len(nrow(q))),"Mismatched measurement bands")
  q$denominator_n <- vapply(seq_len(nrow(q)),function(i)sum(b$n[groups==i]),numeric(1))
  for(column in c("quantile_method","denominator","result_scope","denominator_n"))
    b[[column]] <- q[[column]][groups]
  list(quartiles=q,bands=b[order(groups),])
}

i25_pilot_tables <- function(display) {
  # Generic code is an intentional decoy. Check that the selected field is stable.
  candidate <- data.frame(code="F1234",analysiscode="F01234")
  field <- npu_code_column(candidate)
  i25_require(identical(field,npu_code_column(candidate[2:1])) && field=="analysiscode",
              "Ambiguous laboratory field")
  schema <- list("FICT-LAB"=names(candidate),"FICT-COUNTS"=c("analysiscode","code"),
    "FICT-PATH"=c("snomed","sks"),"FICT-DRUG"=c("atc","varenummer"),"FICT-NONE"="other")
  discovery <- i25_discover_fields(schema,c(names(schema),"FICT-UNAVAILABLE"))
  discovery$status[discovery$source=="FICT-LAB" & discovery$field==field] <- "definition_only"
  discovery$status[discovery$source=="FICT-COUNTS" & discovery$field==field] <- "eligible_synthetic"
  labels <- display$labels
  labels$observation <- rep("not_collected",nrow(labels))
  counts <- i25_code_collection("FICT-COUNTS",list("FICT-COUNTS"=i25_code_fixture()),
                                i25_code_release())$by_field
  i25_require(length(counts)==1L && identical(counts[[1L]]$status,"screened_synthetic"),"withheld")
  counts <- counts[[1L]]
  measurements <- i25_measurement_pilot(i25_measurement_pilot_release("joint"))$researcher
  distributions <- i25_pilot_distributions(measurements)
  context <- function(x) data.frame(source="FICT-SOURCE",field="result",code="FICT-S",
    specimen="FICT-SAMPLE",method="FICT-METHOD",context="FICT-BASE",context_version="v1",x)
  list(definitions=labels[order(labels$code),,drop=FALSE],
       discovery=discovery,code_inventory=counts$inventory,field_coverage=counts$coverage,
       code_union=counts$combined,
       quartiles=context(distributions$quartiles),bands=context(distributions$bands))
}
i25_pilot_html <- function(catalog,tables,template) {
  esc <- function(x) {
    x <- gsub("&","&amp;",as.character(x),fixed=TRUE)
    x <- gsub("<","&lt;",x,fixed=TRUE); x <- gsub(">","&gt;",x,fixed=TRUE)
    gsub('"',"&quot;",x,fixed=TRUE)
  }
  tab <- function(x) {
    labels <- gsub("_"," ",names(x),fixed=TRUE)
    head <- paste0('<th scope="col">',esc(labels),'</th>',collapse="")
    rows <- vapply(seq_len(nrow(x)),function(i) {
      values <- vapply(x,function(y) if(is.na(y[i])) "open" else esc(y[i]),character(1))
      paste0("<tr>",paste0("<td>",values,"</td>",collapse=""),"</tr>")
    },character(1))
    paste0('<div class="scroll"><table><thead><tr>',head,'</tr></thead><tbody>',
           paste(rows,collapse=""),'</tbody></table></div>')
  }
  content <- paste(readLines(template,encoding="UTF-8",warn=FALSE),collapse="\n")
  defs <- tables$definitions[c("code","label","specimen","evidence","observation")]
  defs$observation <- gsub("_"," ",defs$observation,fixed=TRUE)
  measurement <- function(x,columns) {
    x$denominator <- paste(x$denominator_n,ifelse(x$basis=="reading","readings","people"))
    x$basis <- ifelse(x$basis=="reading","Readings","Person medians")
    x[c("period","basis","denominator","unit",columns)]
  }
  q <- measurement(tables$quartiles,c("q1_band","median_band","q3_band",
                                        "nearest_rank_iqr_lower","nearest_rank_iqr_upper"))
  names(q)[8:9] <- c("Nearest-rank IQR lower","Nearest-rank IQR upper")
  b <- measurement(tables$bands,c("band","lower","upper","n"))
  files <- vapply(catalog$tables,function(t)
    paste0('<li><a href="',esc(t$file),'">',esc(gsub("_"," ",t$id)),'</a> <small>',
           t$rows,' rows</small><code>',esc(t$sha256),'</code></li>'),character(1))
  subs <- list(DEFINITIONS=tab(defs),INVENTORY=tab(tables$code_inventory[
      c("code","records","record_denominator","people","person_denominator")]),
    COVERAGE=tab(tables$field_coverage[c("category","distinct_codes","distinct_denominator",
      "records","record_denominator","people","person_denominator")]),
    UNION=tab(tables$code_union[c("group","records","record_denominator","people","person_denominator")]),
    DISCOVERY=tab(tables$discovery),ESTIMATES=tab(q),
    BANDS=tab(b),
    BUILD=esc(catalog$build_id),RUN=esc(catalog$run_id),FILES=paste(files,collapse=""))
  for(k in names(subs)) content <- sub(paste0("{{",k,"}}"),subs[[k]],content,fixed=TRUE)
  i25_require(!grepl("{{",content,fixed=TRUE),"Unresolved pilot template")
  content
}
i25_pilot_verify <- function(site,expected_manifest,run,build) {
  sha <- file.path(site,"manifest.json")
  i25_require(identical(i25_sha(sha),expected_manifest),"Changed pilot manifest")
  manifest <- jsonlite::read_json(sha)
  allowed <- c("definitions","discovery","code_inventory","field_coverage","code_union","quartiles","bands")
  paths <- c("index.html","catalog.json",paste0(allowed,".csv"))
  i25_require(identical(names(manifest$files),paths) &&
    setequal(list.files(site,all.files=TRUE,no..=TRUE),c(paths,"manifest.json")) &&
    identical(manifest$run_id,run) && identical(manifest$build_id,build),"Unexpected build or files")
  for(p in paths) i25_require(identical(i25_sha(file.path(site,p)),manifest$files[[p]]),"Changed pilot asset")
  catalog <- jsonlite::read_json(file.path(site,"catalog.json"))
  i25_require(identical(catalog$schema_version,"pilot-3") &&
    identical(catalog$measurement,i25_pilot_measurement_policy()) &&
    identical(catalog$run_id,run) && identical(catalog$build_id,build) &&
    isTRUE(catalog$synthetic_only) && identical(vapply(catalog$tables,function(t)t$id,character(1)),allowed),
    "Wrong pilot catalogue")
  for(t in catalog$tables) {
    p <- paste0(t$id,".csv")
    x <- i25_read_text(file.path(site,p))
    i25_require(identical(t$file,p) && identical(t$sha256,manifest$files[[p]]) &&
      identical(t$rows,nrow(x)) && identical(unlist(t$columns),names(x)) &&
      !any(c("person_id","record_id","decision_id","critique","reason","alternative","proposed") %in% names(x)),
      "Invalid screened table")
    if(t$id=="definitions") i25_require(all(x$observation=="not_collected") &&
      identical(t$claims,jsonlite::fromJSON(jsonlite::toJSON(x,auto_unbox=TRUE),simplifyVector=FALSE)),
      "Unbound definition")
  }
  invisible(catalog)
}
# Count evidence is invariant across all eligible builds of this fictional
# pilot. Changes to reference-only display decisions cannot authorise a
# change in any count, denominator, band, estimate or discovery result.
# This deliberately narrow rule is no substitute for a real release ledger.
.i25_fixture_family <- function(tables) {
  expected <- c("definitions","discovery","code_inventory","field_coverage",
                "code_union","quartiles","bands")
  is.list(tables) && identical(names(tables),expected) &&
    identical(i25_hash(tables[-1L]),
      "a1619b560bc864fc6825db5874790165726e7cf6505ee744c0e38ffdc0814efa")
}
i25_write_pilot <- function(destination,root=".",history=list(),parent="",prior_usage=NULL) {
  i25_require(!file.exists(destination),"A fresh destination is required")
  run <- "FICT-I25-01"
  build <- paste(sample(c(0:9,letters[1:6]),32,replace=TRUE),collapse="")
  base <- i25_pilot_batch()
  display <- i25_display_revision(base,history)
  tables <- i25_pilot_tables(display)
  i25_require(.i25_fixture_family(tables),"withheld")
  previous <- unlist(lapply(history,function(h)h$covered),use.names=FALSE)
  suspended <- unlist(lapply(history,function(h)h$suspended),use.names=FALSE)
  batch <- i25_pilot_batch(previous=previous,suspended=suspended)
  dir.create(dirname(destination),showWarnings=FALSE,recursive=TRUE)
  stage <- tempfile("pilot-stage-",tmpdir=dirname(destination))
  site <- file.path(stage,"site")
  i25_require(dir.create(site,recursive=TRUE),"Staging unavailable")
  review <- file.path(stage,"review")
  i25_write_batch(batch,review)
  backlog <- i25_backlog(base,history)
  if(nrow(backlog)) backlog$code <- paste0("Code ",backlog$code)
  i25_sheet(backlog,file.path(review,"pending.csv"))
  usage <- rbind(prior_usage,i25_usage(display,run,build,parent))
  i25_sheet(usage,file.path(review,"build-history.csv"))
  saveRDS(history,file.path(review,"review-history.rds"))
  if(length(history)) {
    affected <- unique(unlist(lapply(history,function(h)i25_affected_builds(usage,h))))
    i25_sheet(data.frame(build_id=as.character(affected)),file.path(review,"affected-builds.csv"))
  }
  index <- lapply(names(tables),function(k) {
    frame <- tables[[k]]
    path <- paste0(k,".csv")
    if(k %in% c("bands","quartiles")) {
      bounds <- if(k=="bands") c("lower","upper") else "nearest_rank_iqr_upper"
      for(bound in bounds) {
        frame[[bound]] <- ifelse(is.na(frame[[bound]]),"",as.character(frame[[bound]]))
      }
    }
    i25_sheet(frame,file.path(site,path))
    info <- list(id=k,file=path,rows=nrow(frame),columns=as.list(names(frame)),sha256=i25_sha(file.path(site,path)))
    if(k=="definitions") info$claims <- frame
    info
  })
  cat <- list(schema_version="pilot-3",synthetic_only=TRUE,run_id=run,build_id=build,parent_build=parent,
    mapping_revision=display$revision,reference_revision=i25_fictional_review()$ref$revision,
    decisions="Scoped definitions only",observation="not_collected for FICT-LAB",
    inventory="FICT-COUNTS only. People may appear in multiple codes.",
    combined=list(group="FICT-PAIR",codes=list("F02000","F03000"),basis="Direct union on source record and person keys"),
    coverage="Distinct denominator counts valid code strings. The record denominator covers all records. Reference recognition includes locally grouped and reference-only codes.",
    measurement=i25_pilot_measurement_policy(),
    tables=index)
  jsonlite::write_json(cat,file.path(site,"catalog.json"),auto_unbox=TRUE,pretty=TRUE,na="null")
  html <- i25_pilot_html(cat,tables,file.path(root,"inst/templates/i25-pilot.html"))
  writeLines(enc2utf8(html),file.path(site,"index.html"),useBytes=TRUE)
  paths <- c("index.html","catalog.json",paste0(names(tables),".csv"))
  files <- setNames(lapply(paths,function(p)i25_sha(file.path(site,p))),paths)
  jsonlite::write_json(list(run_id=run,build_id=build,files=files),file.path(site,"manifest.json"),
                       auto_unbox=TRUE,pretty=TRUE)
  hash <- i25_sha(file.path(site,"manifest.json"))
  i25_pilot_verify(site,hash,run,build)
  receipt <- list(run_id=run,build_id=build,manifest_sha256=hash,
    history_sha256=i25_sha(file.path(review,"review-history.rds")),
    usage_sha256=i25_sha(file.path(review,"build-history.csv")),batch_id=batch$batch_id)
  jsonlite::write_json(receipt,file.path(stage,"receipt.json"),auto_unbox=TRUE,pretty=TRUE)
  i25_require(!file.exists(destination) && file.rename(stage,destination),"Could not promote pilot")
  invisible(receipt)
}
