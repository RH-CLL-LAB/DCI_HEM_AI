source('tests/helper.R')
source_test_runtime()

# Synthetic inputs only. The same raw spelling in a second source must never
# acquire the first source's clinical meaning or its privacy decisions.
sources <- data.frame(table_name=c('RKKP_LYFO','RKKP_DaMyDa','Mock','Other'),n_rows=40)
columns <- data.frame(table_name=c('RKKP_LYFO','RKKP_DaMyDa',rep('Mock',5),'Other'),
                      column_name=c('IPI','Reg_Knogleforandringer','IPI','name','a','b','assay','assay'),
                      profile_kind='numeric',is_sensitive=FALSE,n_available=40,n_missing=0,n_distinct_capped=11)
columns$profile_kind[7] <- 'sensitive'
histology <- c('Reg_WHOHistologikode1','Reg_WHOHistologikode2','Rec_WHOHistologikode')
histology_fields <- data.frame(table_name=c(rep('RKKP_LYFO',3),rep('RKKP_DaMyDa',3),'RKKP_LYFO'),
                               column_name=c(histology,histology,'Reg_WHOHistologikode3'),
                               profile_kind='metadata_only',is_sensitive=FALSE,n_available=40,n_missing=0,n_distinct_capped=11)
columns <- rbind(columns,histology_fields)
schema <- columns[c('table_name','column_name','is_sensitive','n_missing','n_distinct_capped')]
schema$is_sensitive[5] <- TRUE
schema$n_missing[6] <- 1
canary <- 'PRIVATE_FIXTURE_CODE_735'
panels <- list(vital_descriptors=data.frame(source_name='Mock',name_col='name',value_col=c('a','b'),descriptor='Puls'),
               lab_npu_code_coverage=data.frame(table_name='Mock',code_column='assay',lab_code=c(canary,'NPU04998')))
semantic <- build_semantic_outputs('.',sources,columns,panels)
product <- build_product_layer_outputs(semantic,sources=sources)
payload <- lapply(list(sources=sources,column_profile_rows=columns,column_rows=schema,
                       semantic_dictionary_rows=semantic$dictionary,panel_raw_field_rows=product$panel_raw_fields,
                       semantic_panel_links=semantic$panel_links,semantic_code_map_rows=semantic$code_map,
                       panel_distribution_rows=product$panel_distributions),atlas_evidence_rows)
safe <- atlas_public_privacy(payload)
failures <- character()
check <- function(name,expr) {
  tryCatch(force(expr),error=function(e)failures <<- c(failures,paste(name,conditionMessage(e))))
}
check('exact concepts', {
  ids <- vapply(safe$semantic_dictionary_rows,`[[`,character(1),'clinical_concept_id')
  stopifnot(identical(ids[1:3],c('ipi','myeloma_bone_disease',semantic_exact_id('Mock','IPI'))))
  stopifnot(all(ids %in% product$clinical_concepts$clinical_concept_id))
  for(rows in list(safe$panel_raw_field_rows,safe$semantic_panel_links)) {
    keys <- vapply(rows,`[[`,character(1),'semantic_id')
    stopifnot(identical(vapply(rows,`[[`,character(1),'clinical_concept_id'),ids[match(keys,semantic$dictionary$semantic_id)]))
  }
  long <- Filter(function(r)identical(r$raw_descriptor,'Puls'),safe$semantic_dictionary_rows)
  stopifnot(identical(vapply(long,`[[`,character(1),'value_column'),c('a','b')),all(tail(ids,2)=='pulse'))
})
check('only the three exact LYFO histology fields share a subtype concept before and after screening', {
  for(i in seq_len(nrow(histology_fields))) {
    source_name <- histology_fields$table_name[i]
    field <- histology_fields$column_name[i]
    key <- semantic_exact_id(source_name,field)
    expected <- if(source_name=='RKKP_LYFO' && field %in% histology) 'lymphoma_subtype_code' else key
    for(stage in list(payload,safe)) {
      for(table in c('semantic_dictionary_rows','panel_raw_field_rows','semantic_panel_links')) {
        rows <- Filter(function(r)identical(r$semantic_id,key),stage[[table]])
        if(length(rows)!=1L || !identical(rows[[1]]$clinical_concept_id,expected))
          stop(paste(table,source_name,field,'expected one mapping to',expected))
      }
    }
  }
})
check('conflicting saved links', {
  bad <- semantic$panel_links
  bad$clinical_concept_id[1] <- 'unrelated'
  stopifnot(inherits(try(product_panel_raw_fields(semantic$dictionary,bad),silent=TRUE),'try-error'))
})
check('rebuild superseded inferences', {
  field <- data.frame(table_name='RKKP_LYFO',column_name='subtype')
  current <- build_semantic_outputs('.',sources,field)
  stopifnot(identical(current$dictionary$clinical_concept_id,semantic_exact_id('RKKP_LYFO','subtype')))
  old <- list(sources=sources,column_profiles=field,semantic_dictionary=current$dictionary,
              semantic_panel_links=current$panel_links)
  old$semantic_dictionary$clinical_concept_id <- 'lymphoma_subtype'
  old$semantic_panel_links$clinical_concept_id <- 'lymphoma_subtype'
  rebuilt <- semantic_rehydrate_args(old)
  for(table in c('semantic_dictionary','semantic_panel_links','panel_raw_fields'))
    stopifnot(identical(rebuilt[[table]]$clinical_concept_id,current$dictionary$clinical_concept_id))
  old$semantic_panel_links$clinical_concept_id <- 'unrelated'
  stopifnot(inherits(try(semantic_rehydrate_args(old),silent=TRUE),'try-error'))
})
check('most restrictive status', {
  for(rows in list(safe$column_rows,safe$column_profile_rows)) {
    for(i in c(5,7)) stopifnot(isTRUE(rows[[i]]$is_sensitive),identical(rows[[i]]$value_privacy_status,'protected_field'),
                             is.null(rows[[i]]$n_distinct_capped))
    stopifnot(is.null(rows[[6]]$n_missing),is.null(rows[[6]]$n_distinct_capped),
              identical(rows[[6]]$availability_privacy_status,'withheld_small_complementary_cells'),
              identical(rows[[8]]$n_distinct_capped,11))
  }
})
check('opaque inventory identity', {
  suffix <- paste(format(charToRaw(canary)),collapse='')
  ids <- c(semantic$code_map$semantic_id,semantic$code_map$clinical_concept_id)
  stopifnot(!any(grepl(suffix,ids,fixed=TRUE)),!any(grepl(canary,ids,fixed=TRUE)),
            !anyDuplicated(semantic$code_map$semantic_id))
})
check('screened code maps', {
  old <- payload
  old$semantic_code_map_rows[[1]]$semantic_id <- semantic_exact_id('Mock','assay',canary)
  old$semantic_code_map_rows[[1]]$clinical_concept_id <- semantic_exact_id('NPU',canary)
  old$panel_distribution_rows[[1]]$clinical_concept_id <- semantic_exact_id('NPU',canary)
  cleaned <- atlas_public_privacy(old)
  for(row in c(cleaned$semantic_code_map_rows,Filter(function(r)identical(r$distribution_type,'code_map'),cleaned$panel_distribution_rows))) {
    stopifnot(is.null(row$clinical_concept_id),is.null(row$semantic_id),is.null(row$clinical_variable),
              identical(row$value_privacy_status,'withheld_unvalidated_distribution'))
  }
  bytes <- as.character(jsonlite::toJSON(cleaned,auto_unbox=TRUE))
  stopifnot(!grepl(canary,bytes,fixed=TRUE),!grepl(paste(format(charToRaw(canary)),collapse=''),bytes,fixed=TRUE))
})
check('repeat screening',stopifnot(identical(safe,atlas_public_privacy(safe))))
if(length(failures))stop(paste(failures,collapse='\n'),call.=FALSE)
cat('Synthetic projection, concept, descriptor, privacy and inventory checks passed.\n')
# A saved descriptor can outlive local vocabulary approval. It must not be
# copied through labels or encoded lineage on a subsequent rebuild.
source('tests/helper.R');source_test_runtime();source('R/metadata_export.R')
s<-data.frame(table_name='Mock',n_rows=40)
col<-data.frame(table_name='Mock',column_name=c('d','r'),profile_kind='numeric',is_sensitive=FALSE,n_available=40,n_missing=0,n_distinct_capped=11)
token<-'UNKNOWN_CANARY_001'
panel<-list(vital_descriptors=data.frame(source_name='Mock',name_col='d',value_col='r',descriptor=token))
sem<-build_semantic_outputs('.',s,col,panel)
prod<-semantic_rehydrate_args(list(sources=s,column_profiles=col,semantic_dictionary=sem$dictionary,
  semantic_panel_links=sem$panel_links,panels=list()))
sem$dictionary <- prod$semantic_dictionary
sem$panel_links <- prod$semantic_panel_links
stopifnot("saved_definition_inventory_unassessed" %in% sem$dictionary$mapping_status)
p<-lapply(list(sources=s,column_profile_rows=col,semantic_dictionary_rows=sem$dictionary,panel_raw_field_rows=prod$panel_raw_fields,semantic_panel_links=sem$panel_links,clinical_concept_rows=prod$clinical_concepts,domain_panel_rows=prod$domain_panels,panel_distribution_rows=prod$panel_distributions),atlas_evidence_rows)
p$review_clinical_variables <- review_clinical_variables(prod$clinical_concepts,prod$panel_raw_fields,prod$panel_distributions,prod$panel_kpis)
safe<-atlas_public_privacy(p)
g<-atlas_meta_graph(list(sources=safe$sources,column_profiles=safe$column_profile_rows,semantic_dictionary=safe$semantic_dictionary_rows,panel_raw_fields=safe$panel_raw_field_rows,semantic_panel_links=safe$semantic_panel_links,clinical_concepts=safe$clinical_concept_rows,domain_panels=safe$domain_panel_rows))
suffix<-paste(format(charToRaw(token)),collapse='')
exposed <- function(x) any(grepl(paste(token,suffix,sep='|'),as.character(unlist(x)),ignore.case=TRUE))

stopifnot(!exposed(safe),!exposed(g),g$withheld_definitions==1L)
stopifnot(identical(safe,atlas_public_privacy(safe)))
domain_sources <- data.frame(table_name=c("T","O"),n_rows=40)
domain_fields <- data.frame(table_name=c("T","O"),column_name=c("dose","status"),domain=c("Treatment","Outcomes"))
sem <- build_semantic_outputs(".",domain_sources,domain_fields)
prod <- build_product_layer_outputs(sem,sources=domain_sources)
q <- atlas_public_privacy(lapply(list(sources=domain_sources,column_profile_rows=domain_fields,
  semantic_dictionary_rows=sem$dictionary,panel_raw_field_rows=prod$panel_raw_fields,
  semantic_panel_links=sem$panel_links,clinical_concept_rows=prod$clinical_concepts,
  domain_panel_rows=prod$domain_panels),atlas_evidence_rows))
g <- atlas_meta_graph(list(sources=q$sources,column_profiles=q$column_profile_rows,
  semantic_dictionary=q$semantic_dictionary_rows,panel_raw_fields=q$panel_raw_field_rows,
  semantic_panel_links=q$semantic_panel_links,clinical_concepts=q$clinical_concept_rows,
  domain_panels=q$domain_panel_rows))
stopifnot(all(vapply(g$mappings,function(m)m$state=="resolved",logical(1))),
          setequal(vapply(g$mappings,function(m)m$panel_id,character(1)),c("treatment","diagnosis_atlas")))
cat("PASS unapproved saved descriptor removed from labels and identifiers, supported panel aliases resolved\n")
