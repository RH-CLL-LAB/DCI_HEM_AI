# Passive handoff from the FINAL screened rows. This writer has no connection,
# source-file, query, credential, row-sampling or raw payload interface.
atlas_meta_text <- function(v, fallback=NULL) {
  if(is.character(v) && length(v)==1L && !is.na(v) && nzchar(v)) v else fallback
}
atlas_meta_ids <- function(rows,key,unique=TRUE) {
  ids <- unname(vapply(rows,function(r) atlas_meta_text(r[[key]],""),character(1)))
  if(any(!nzchar(ids)) || (unique && anyDuplicated(ids)>0L))
    stop("Missing or duplicate metadata key: ",key,call.=FALSE)
  ids
}
atlas_meta_pair <- function(left,right) paste0(nchar(enc2utf8(left),type="bytes"),":",left,right)
atlas_meta_keys <- function(rows,allow_identical=FALSE) {
  if(!length(rows)) return(character())
  ids <- atlas_meta_pair(atlas_meta_ids(rows,"table_name",FALSE),atlas_meta_ids(rows,"column_name",FALSE))
  repeats <- which(duplicated(ids))
  if(length(repeats)) {
    if(!allow_identical) stop("Duplicate qualified field in metadata",call.=FALSE)
    # Compare complete screened rows, including support and privacy attributes
    # absent from the index. Keep the keys aligned with the original CSV rows.
    first <- match(ids[repeats],ids)
    for(i in seq_along(repeats))
      if(!identical(rows[[repeats[i]]],rows[[first[i]]]))
        stop("Conflicting duplicate qualified field in metadata",call.=FALSE)
  }
  ids
}
atlas_meta_graph <- function(canonical) {
  text <- atlas_meta_text
  src <- canonical$sources
  src_ids <- atlas_meta_ids(src,"table_name")
  source_index <- unname(lapply(src,function(r) list(table_name=r$table_name,
    load_status=text(r$load_status,"unknown"),profile_mode=text(r$profile_mode))))
  pf <- canonical$column_profiles
  inv <- canonical$columns
  pk <- atlas_meta_keys(pf,allow_identical=TRUE)
  ik <- atlas_meta_keys(inv,allow_identical=TRUE)
  keys <- union(pk,ik)
  pi <- match(keys,pk)
  ii <- match(keys,ik)
  protected <- function(r) isTRUE(r$is_sensitive) || identical(r$value_privacy_status,"protected_field")
  fields <- lapply(seq_along(keys),function(i) {
    p <- if(!is.na(pi[i])) pf[[pi[i]]]
    v <- if(!is.na(ii[i])) inv[[ii[i]]]
    row <- if(length(p)) p else v
    protection <- if(protected(p)||protected(v)) "protected_field" else if(
      identical(p$is_sensitive,FALSE) && identical(v$is_sensitive,FALSE) &&
      is.null(text(p$value_privacy_status)) && is.null(text(v$value_privacy_status))) "schema_only" else "unknown"
    list(table_name=row$table_name,column_name=row$column_name,column_type=text(row$column_type),
         source_listed=row$table_name %in% src_ids,has_profile=length(p)>0,has_inventory=length(v)>0,
         protection=protection,value_use_allowed=FALSE,review_required=TRUE,
         event_time="unresolved",citation_table=if(length(p)) "column_profiles" else "columns")
  })
  approved <- function(r) !identical(r$mapping_status,"definition_withheld")
  dict <- Filter(approved,canonical$semantic_dictionary)
  raw <- Filter(approved,canonical$panel_raw_fields)
  links <- canonical$semantic_panel_links
  concepts <- canonical$clinical_concepts
  ids <- atlas_meta_ids(dict,"semantic_id")
  raw_ids <- atlas_meta_ids(raw,"semantic_id")
  link_ids <- atlas_meta_ids(links,"semantic_id")
  concept_ids <- atlas_meta_ids(concepts,"clinical_concept_id")
  panel_ids <- atlas_meta_ids(canonical$domain_panels,"panel_id")
  ri <- match(ids,raw_ids)
  li <- match(ids,link_ids)
  ci <- atlas_meta_ids(dict,"clinical_concept_id",FALSE)
  match_field <- function(key) {
    if(!length(ids)) return(integer())
    match(atlas_meta_pair(atlas_meta_ids(dict,"source_name",FALSE),atlas_meta_ids(dict,key,FALSE)),keys)
  }
  fi <- match_field("raw_column")
  vi <- match_field("value_column")
  mappings <- lapply(seq_along(dict),function(i) {
    d <- dict[[i]]
    r <- if(!is.na(ri[i])) raw[[ri[i]]]
    l <- if(!is.na(li[i])) links[[li[i]]]
    for(k in c("source_name","raw_column","raw_descriptor","value_column","clinical_concept_id"))
      if(length(r) && !identical(text(r[[k]]),text(d[[k]]))) stop("Conflicting raw metadata lineage",call.=FALSE)
    if(length(l) && !identical(text(l$clinical_concept_id),ci[i])) stop("Conflicting panel concept",call.=FALSE)
    panel <- text(l$panel_id)
    virtual <- identical(panel,"data_dictionary")
    if(length(r) && length(l) && !identical(text(r$panel_id,"data_dictionary"),panel))
      stop("Conflicting metadata panel",call.=FALSE)
    state <- if(!d$source_name %in% src_ids) "missing_source" else if(is.na(fi[i])) "missing_field" else
      if(is.na(vi[i])) "missing_value_field" else if(!ci[i] %in% concept_ids) "missing_concept" else
      if(!length(r)) "missing_raw_lineage" else if(!length(l)) "missing_panel_link" else
      if(!virtual && (!length(panel) || !panel %in% panel_ids)) "missing_panel" else "resolved"
    list(semantic_id=ids[i],clinical_concept_id=ci[i],source_name=d$source_name,
         raw_column=d$raw_column,raw_descriptor=text(d$raw_descriptor),value_column=d$value_column,
         mapping_status=text(d$mapping_status,"unknown"),panel_id=panel,virtual_panel=virtual,
         state=state,observation_asserted=FALSE)
  })
  linked <- unique(ci[vapply(mappings,function(m) m$state=="resolved",logical(1))])
  concept_index <- unname(lapply(concepts,function(r) list(clinical_concept_id=r$clinical_concept_id,
    concept_status=text(r$concept_status,"unknown"),linked=r$clinical_concept_id %in% linked)))
  list(sources=source_index,fields=fields,mappings=mappings,concepts=concept_index,
       withheld_definitions=length(canonical$semantic_dictionary)-length(dict),
       withheld_raw_rows=length(canonical$panel_raw_fields)-length(raw),
       orphan_raw_rows=length(setdiff(raw_ids,ids)),orphan_link_rows=length(setdiff(link_ids,ids)),
       unlinked_code_rows=length(canonical$semantic_code_map))
}
atlas_meta_tables <- function(stage,tables) {
  text <- atlas_meta_text
  unname(lapply(tables,function(t) {
    csv <- paste0("downloads/",t$id,".csv")
    cols <- unname(lapply(t$columns,function(c) list(key=c$key,label=text(c$label,c$key),type=c$type,
      definition=text(c$definition,text(c$meaning)),unit=text(c$unit),denominator=text(c$denominator))))
    list(id=t$id,title=t$title,provenance=text(t$provenance,if(t$id=="npu_reference_search") "project_reference" else "unknown"),kind=text(t$kind,"reference_index"),status=t$status,reason=text(t$reason),
      row_grain=text(t$row_grain,if(t$id=="npu_reference_search") "Reference search entry" else "Unknown"),
      count_basis=text(t$count_basis,"No denominator established"),
      represented_row_count=t$represented_row_count,complete=isTRUE(t$complete),csv=csv,
      sha256=atlas_public_hash(file.path(stage,csv)),columns=cols)
  }))
}
atlas_meta_rules <- function() list(
  field_identity="Within a build, sources.table_name identifies a source. Match columns and column_profiles on (table_name, column_name). Never match a bare field name.",
  descriptor_identity="Match (source_name, raw_column) and (source_name, value_column) to qualified fields. Preserve raw_descriptor and value_column together. A shared column profile is not a descriptor distribution.",
  concept_identity="Match semantic_dictionary, panel_raw_fields and semantic_panel_links on semantic_id. Use clinical_concept_id for clinical_concepts. Only state resolved permits a metadata association. An unlinked or derived concept is not an observation.",
  panel_identity="panel_id references domain_panels except virtual data_dictionary, which has a blank raw panel. Unresolved and orphan records require curator review.",
  code_maps="Code maps and code distributions are deliberately unlinked. Never decode identifiers, infer categories or join these to fields by label.",
  field_denominator="column_profiles.n_rows counts source records in the profile scope. n_available and n_missing refer to records, not distinct people. Availability says nothing about validity. Capped distinct counts cannot establish a person denominator.",
  registry_denominator="Match registry_field_summaries on (table_name, source_column). For v2, denominator_n counts assessed distinct people partitioned into n_valid, n_missing, n_unrecognised and n_conflicting. Only effective_action=cite_assessed_counts permits that partition alone. Check effective_action before interpreting any scope. unavailable has no usable denominator.",
  missingness="JSON null or a blank CSV cell conveys no usable value. Consult status and reason. Missing, conflicting, unrecognised, suppressed, absent and unassessed differ. Never impute zero. A missing definition is unknown.",
  time="A date candidate or recorded year does not identify an event, baseline or treatment sequence. The source owner must confirm meaning, grain and time window.",
  unit="Configured units are hints only. For a published numeric distribution require the exact verified unit and matching policy identity, checksum and band level. Use only its approved group bounds. Never transfer authority across sources, fields, periods or runs.",
  reference="Pinned NPU entries are reference definitions only. They prove neither observed use nor the stored unit of a local field.",
  interval="Each released band includes lower and excludes upper. A null upper bound is open. Do not recover individual values, tails or exact means.",
  disclosure="Only screened schema and scoped aggregate evidence for supervised review. Use registry.effective_action and decision_reason for each assessment. Protected, unknown and conflicting permissions prohibit all aggregate citation for that field. Only a custodian can change that rule. Protected fields are identity metadata only. Clinical and data owners must resolve meaning and linkage. A custodian must separately approve any release.",
  citation="Keep run_id, build_id, table id, CSV SHA-256 and exact selectors. Paths start at the site root. Paste table / source / field / run_id / build build_id into Home for scoped registry evidence. For a measurement include semantic_id, source_name, raw_column, raw_descriptor and value_column. Do not substitute a broader citation.",
  availability="available describes the screened output, empty_output a produced zero-row table, limited a partial view. metadata_only, unavailable and not_produced give no row evidence. Ignore placeholder files. complete applies only to the represented output."
)
# Recheck serialized data. The site manifest binds these files to the same
# build as the browser and the exact CSVs. Never accept a path from the JSON.
atlas_check_csv_shape <- function(path,keys,rows,expected_hash) {
  # Count logical records without loading any column of observations. Hash and
  # inspect the very same bounded bytes, so a change between passes cannot win.
  raw <- atlas_public_bytes(path)
  if(!identical(digest::digest(raw,algo="sha256",serialize=FALSE),expected_hash))
    stop("Metadata CSV mismatch",call.=FALSE)
  fail <- function(...) stop("Metadata CSV shape mismatch",call.=FALSE)
  if(!length(raw)) fail()
  # count.fields tolerates a dangling final quote. Reject that explicitly.
  # Bound the temporary comparison vectors for the largest permitted CSV.
  quotes <- 0L
  for(start in seq.int(1L,length(raw),by=1048576L)) {
    part <- raw[start:min(start+1048575L,length(raw))]
    if(any(part==as.raw(0))) fail()
    quotes <- quotes+sum(part==as.raw(34))
  }
  if(quotes%%2L) fail()
  conn <- rawConnection(raw)
  on.exit(close(conn))
  withCallingHandlers({
    header <- readLines(conn,n=1L,encoding="UTF-8",warn=FALSE)
    if(length(header)!=1L) fail()
    fields <- scan(text=header,what=character(),sep=",",quote='"',comment.char="",
                   na.strings=character(),quiet=TRUE)
    if(!identical(fields,unname(keys))) fail()
    widths <- utils::count.fields(conn,sep=",",quote='"',comment.char="",blank.lines.skip=FALSE)
    # NA denotes a physical newline within a quoted field.
    widths <- widths[!is.na(widths)]
    if(length(widths)!=rows || any(widths!=length(keys))) fail()
  },warning=fail)
  invisible(TRUE)
}

atlas_check_metadata <- function(site,manifest=NULL) {
  read <- function(name) jsonlite::fromJSON(file.path(site,"metadata",name),simplifyVector=FALSE)
  x <- read("catalog.json")
  schema <- atlas_meta_schema(x$schema_version)
  if(!identical(read("schema.json"),schema)) stop("Metadata schema differs from this runner")
  atlas_meta_validate(x,schema)
  if(!is.null(x$parent_build_id) && (!grepl("^[0-9a-f]{32}$",x$parent_build_id) ||
      x$parent_build_id==x$build_id || x$build_origin=="collection")) stop("Invalid parent build")
  if(length(manifest)) {
    atlas_check_site_claims(site,manifest,x)
    if(!identical(x$governance$privacy_policy_version,manifest$privacy_policy_version))
      stop("Metadata policy does not match manifest")
    paths <- vapply(manifest$files,function(r)r$path,character(1))
    if(!setequal(grep("^downloads/.*[.]csv$",paths,value=TRUE),vapply(x$tables,function(t)t$csv,character(1))))
      stop("Incomplete metadata catalogue")
  }
  ids <- atlas_meta_ids(x$tables,"id")
  for(t in x$tables) {
    if(!grepl("^[A-Za-z0-9_-]+$",t$id) || !identical(t$csv,paste0("downloads/",t$id,".csv")))
      stop("Metadata CSV mismatch")
    if(!t$status %in% c("available","limited") && t$represented_row_count!=0)
      stop("Unexpected rows in a non-data output")
    atlas_check_csv_shape(file.path(site,t$csv),atlas_meta_ids(t$columns,"key"),
                          t$represented_row_count,t$sha256)
  }
  d <- x$dictionary
  sources <- atlas_meta_ids(d$sources,"table_name")
  keys <- atlas_meta_keys(d$fields)
  concepts <- atlas_meta_ids(d$concepts,"clinical_concept_id")
  atlas_meta_ids(d$mappings,"semantic_id")
  ok <- Filter(function(m) m$state=="resolved",d$mappings)
  if(length(ok)) {
    names <- atlas_meta_ids(ok,"source_name",FALSE)
    if(!all(names %in% sources) || !all(atlas_meta_ids(ok,"clinical_concept_id",FALSE) %in% concepts))
      stop("Unresolved metadata parent")
    for(k in c("raw_column","value_column"))
      if(!all(atlas_meta_pair(names,atlas_meta_ids(ok,k,FALSE)) %in% keys)) stop("Invalid field reference")
  }
  p <- x$registry$policies
  used <- integer()
  identities <- character()
  assessments <- x$registry$assessments
  if(length(assessments)) {
    file <- file.path(site,"table-descriptors","registry_field_summaries.js")
    script <- paste(readLines(file,encoding="UTF-8",warn=FALSE),collapse="")
    prefix <- "window.DALYCARE_OUTPUTS.registerDescriptor("
    if(!startsWith(script,prefix) || !endsWith(script,");")) stop("Invalid registry descriptor")
    desc <- jsonlite::fromJSON(substr(script,nchar(prefix)+1L,nchar(script)-2L),simplifyVector=FALSE)
    t <- desc$table
    pairs <- unlist(lapply(t$shards,function(s)s$fields),recursive=FALSE,use.names=FALSE)
    if(!identical(desc$build_id,x$build_id) || !identical(t$id,"registry_field_summaries") ||
       length(t$decision_indices)!=length(assessments) || length(pairs)!=length(assessments))
      stop("Registry decision index incomplete or stale")
    for(j in seq_along(assessments)) {
      z <- assessments[[j]]
      index <- t$decision_indices[[j]]
      if(!identical(pairs[[j]],list(z$table_name,z$source_column)) ||
         !is.integer(index) || index<0L || index>=length(t$authority) ||
         !identical(t$authority[[index+1L]],z[c("field_protection","effective_action","decision_reason","evidence_scope")]))
        stop("Browser and catalogue disagree on registry authority")
    }
  }
  for(a in assessments) {
    id <- atlas_meta_pair(a$table_name,a$source_column)
    if(id %in% identities) stop("Duplicate registry selector")
    identities <- c(identities,id)
    i <- match(id,keys)
    protection <- if(is.na(i)) "unknown" else d$fields[[i]]$protection
    decision <- atlas_registry_decision(protection,a$evidence_scope)
    if(!identical(protection,a$field_protection) ||
       !all(vapply(c("effective_action","decision_reason","evidence_scope"),
                   function(k)identical(a[[k]],decision[[k]]),logical(1))))
      stop("Registry decision disagrees with field protection or scope")
    if(a$evidence_scope=="distribution" && a$kind=="numeric") {
      hit <- which(vapply(p,function(b) identical(b$table_name,a$table_name) &&
        identical(b$source_column,a$source_column) && identical(b$numeric_policy_id,a$numeric_policy_id) &&
        identical(b$numeric_policy_checksum,a$numeric_policy_checksum) &&
        identical(b$band_level,a$band_level) && identical(b$unit_code,a$verified_unit),logical(1)))
      if(length(hit)!=1L || a$unit_status!="verified") stop("Unbound numeric policy")
      used <- c(used,hit)
    }
  }
  if(anyDuplicated(used)||!setequal(seq_along(p),used)) stop("Orphaned or reused numeric policy")
  if(!identical(x$rules,atlas_meta_rules())) stop("Metadata rules differ from this runner")
  invisible(x)
}
atlas_write_metadata <- function(stage,write,canonical,tables,directory,policy,provenance,outcomes,
                                 resource,project_root,build_origin,parent_build_id) {
  path <- file.path(project_root,"config/terminology/manifest.json")
  term <- if(file.exists(path)) jsonlite::fromJSON(path,simplifyVector=FALSE)
  dic <- atlas_meta_graph(canonical)
  registry <- atlas_metadata_registry(canonical,resource,dic$fields)
  index <- atlas_meta_tables(stage,tables)
  document <- list(schema_version="2.1.0",runner_release="I25",run_id=directory$run_id,build_id=directory$build_id,
    evidence=list(reference_use="definition_only",local_grouping="separate_review",
      code_people="not_collected",field_mapping_coverage="not_collected",
      reading_distributions="not_collected",person_medians="not_collected",annual_distributions="not_collected"),
    synthetic_validation=directory$synthetic_validation,provenance=provenance,outcomes=outcomes,
    build_origin=build_origin,parent_build_id=parent_build_id,
    terminology=list(snapshot=term$snapshot,raw_sha256=term$raw_sha256),
    governance=list(privacy_policy_version=policy,minimum_cell_count=directory$minimum_cell_count,
      review_only=TRUE,training_allowed=FALSE,patient_linkage_allowed=FALSE,external_release_allowed=FALSE,
      automatic_ingestion_allowed=FALSE,feature_use_allowed=FALSE),
    rules=atlas_meta_rules(),tables=index,dictionary=dic,registry=registry)
  if(!dir.create(file.path(stage,"metadata"))) stop("Cannot stage metadata")
  write("metadata/schema.json",paste0(atlas_bundle_json(atlas_meta_schema()),"\n"))
  write("metadata/catalog.json",paste0(atlas_bundle_json(document),"\n"))
  verified <- atlas_check_metadata(stage)
  write("metadata/index.html",paste0(atlas_meta_page(verified,project_root),"\n"))
  invisible(verified)
}
