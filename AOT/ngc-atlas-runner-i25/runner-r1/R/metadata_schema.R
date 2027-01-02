# Closed Draft 7 schema. The offline validator below supports precisely the
# keywords emitted here. The dialect URI is an identifier, never fetched.
atlas_meta_schema <- function(version="2.1.0") {
  if(!identical(version,"2.0.0") && !identical(version,"2.1.0")) stop("Unsupported catalogue version")
  s <- list(type="string")
  opt <- list(type=list("string","null"))
  n <- list(type="number")
  lim <- list(type=list("number","null"))
  i <- list(type="integer",minimum=0L)
  b <- list(type="boolean")
  no <- list(const=FALSE)
  yes <- list(const=TRUE)
  enum <- function(...) list(enum=list(...))
  arr <- function(item) list(type="array",items=item)
  obj <- function(...) {
    parts <- list(...)
    list(type="object",additionalProperties=FALSE,required=as.list(names(parts)),properties=parts)
  }
  column <- obj(key=s,label=s,type=enum("number","boolean","string"),definition=opt,unit=opt,denominator=opt)
  table <- obj(id=s,title=s,kind=s,provenance=s,status=enum("available","empty_output","metadata_only","not_produced",
    "limited","unavailable"),reason=opt,row_grain=s,count_basis=s,represented_row_count=i,complete=b,
    csv=s,sha256=list(type="string",pattern="^[a-f0-9]{64}$"),columns=arr(column))
  field <- obj(table_name=s,column_name=s,column_type=opt,source_listed=b,has_profile=b,has_inventory=b,
    protection=enum("unknown","protected_field","schema_only"),value_use_allowed=no,review_required=yes,
    event_time=enum("unresolved"),citation_table=enum("column_profiles","columns"))
  mapping <- obj(semantic_id=s,clinical_concept_id=s,source_name=s,raw_column=s,raw_descriptor=opt,value_column=s,
    mapping_status=s,panel_id=opt,virtual_panel=b,state=enum("resolved","missing_source","missing_field",
    "missing_value_field","missing_concept","missing_raw_lineage","missing_panel_link","missing_panel"),
    observation_asserted=no)
  graph <- obj(sources=arr(obj(table_name=s,load_status=s,profile_mode=opt)),fields=arr(field),
    mappings=arr(mapping),concepts=arr(obj(clinical_concept_id=s,concept_status=s,linked=b)),
    withheld_definitions=i,withheld_raw_rows=i,orphan_raw_rows=i,orphan_link_rows=i,unlinked_code_rows=i)
  assessment <- obj(table_name=s,source_column=s,contract_version=s,kind=s,summary_status=s,count_basis=s,
    field_protection=enum("schema_only","protected_field","unknown"),
    effective_action=enum("cite_grouped","cite_assessed_counts","abstain"),decision_reason=s,
    evidence_scope=enum("distribution","assessed_counts_only","unavailable"),
    unit_status=enum("verified","unverified"),collection_status=opt,data_status=opt,publication_status=opt,
    policy_version=opt,policy_checksum=opt,configured_unit=opt,verified_unit=opt,numeric_policy_id=opt,
    numeric_policy_checksum=opt,band_level=opt)
  policy <- obj(table_name=s,source_column=s,numeric_policy_version=s,numeric_policy_id=s,numeric_policy_checksum=s,
    unit_code=s,unit_evidence_checksum=s,unit_binding_checksum=s,band_level=s,edges=arr(lim),levels=arr(arr(i)),
    bands=arr(obj(band_id=s,lower=n,upper=lim)),minimum_people=i,constant_policy=enum("withhold"))
  rules <- obj(field_identity=s,descriptor_identity=s,concept_identity=s,panel_identity=s,code_maps=s,
    field_denominator=s,registry_denominator=s,missingness=s,time=s,unit=s,reference=s,interval=s,
    disclosure=s,citation=s,availability=s)
  root <- obj(schema_version=enum(version),runner_release=enum(if(version=="2.1.0") "I25" else "I24"),run_id=s,build_id=list(type="string",pattern="^[a-f0-9]{32}$"),
    synthetic_validation=b,provenance=s,parent_build_id=opt,
    build_origin=enum("collection","offline_rebuild","screened_reconstruction","legacy_snapshot","retained_outputs"),
    outcomes=obj(collection=s,interpretation=s,website=s),
    terminology=obj(snapshot=opt,raw_sha256=opt),
    governance=obj(privacy_policy_version=s,minimum_cell_count=list(type="integer",minimum=5L),
      review_only=yes,training_allowed=no,patient_linkage_allowed=no,external_release_allowed=no,
      automatic_ingestion_allowed=no,feature_use_allowed=no),
    rules=rules,tables=arr(table),dictionary=graph,registry=obj(assessments=arr(assessment),policies=arr(policy)))
  if(version=="2.1.0") {
    # This profile publishes only definitions and existing screened registry
    # evidence. An absent collector must never be reported as a verified zero.
    root$properties$evidence <- obj(
      reference_use=enum("definition_only"),local_grouping=enum("separate_review"),
      code_people=enum("not_collected"),field_mapping_coverage=enum("not_collected"),
      reading_distributions=enum("not_collected"),person_medians=enum("not_collected"),
      annual_distributions=enum("not_collected"))
    root$required <- as.list(names(root$properties))
  }
  c(list('$schema'="http://json-schema.org/draft-07/schema#",title=paste("DALY-CARE screened metadata",version)),root)
}
atlas_meta_validate <- function(x,schema=atlas_meta_schema(),path="catalog") {
  error <- function() stop("Metadata schema mismatch at ",path,call.=FALSE)
  if("const" %in% names(schema) && !identical(x,schema$const)) error()
  if(length(schema$enum) && (!is.character(x)||length(x)!=1L||!x %in% unlist(schema$enum))) error()
  if(!length(schema$type)) return(invisible(TRUE))
  t <- if(is.null(x)) "null" else if(is.list(x)) {
    if(is.null(names(x))) "array" else "object"
  } else if(length(x)!=1L||is.na(x)) error() else if(is.character(x)) "string" else
    if(is.logical(x)) "boolean" else if(is.numeric(x)&&is.finite(x)) "number" else error()
  if(identical(schema$type,"integer") && t=="number" && x==floor(x)) t <- "integer"
  if(!t %in% unlist(schema$type)) error()
  if(length(schema$minimum) && x<schema$minimum) error()
  if(length(schema$pattern) && !grepl(schema$pattern,x)) error()
  if(t=="object") {
    if(anyDuplicated(names(x)) || !setequal(names(x),names(schema$properties))) error()
    for(k in names(x)) atlas_meta_validate(x[[k]],schema$properties[[k]],paste0(path,".",k))
  }
  if(t=="array") for(j in seq_along(x)) atlas_meta_validate(x[[j]],schema$items,paste0(path,"[]"))
  invisible(TRUE)
}
