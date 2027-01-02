# A named local file or an unresolved database name is not a queryable relation.
source('tests/helper.R')
source_test_runtime()
local({
  location <- data.frame(table_name='SDS_pato', source='synthetic.csv', source_type='file',
                         db_name='', schema='', table='', stringsAsFactors=FALSE)
  visited <- FALSE
  never <- list(table_schema=function(...) {visited <<- TRUE; stop('unexpected lookup')})
  for (field in c('', ' ', NA_character_)) {
    location$schema <- field
    result <- patobank_ki67_build_outputs(source_resolution=location,db_adapter=never)
    context <- atlas_query_template_context(list(patobank_ki67_percent=result))
    stopifnot(isTRUE(context$empty), !visited, all(result$summary$status=='failed_closed'),
              all(result$denominator_counts$count_status=='failed_closed'))
  }
  location$schema <- 'public'
  location$table <- 'SDS_pato'
  result <- patobank_ki67_build_outputs(source_resolution=location,db_adapter=never)
  stopifnot(!visited, !length(result$query_templates))
  location$source_type <- 'dataset'
  result <- patobank_ki67_build_outputs(source_resolution=location)
  stopifnot(atlas_query_template_context(list(patobank_ki67_percent=result))$empty)
  result$denominator_counts$key_columns_used[1] <- 'fixture_key'
  result$query_templates <- patobank_ki67_query_templates_for_columns(key_columns=list(patient='fixture_key'))
  stopifnot(!atlas_query_template_context(list(patobank_ki67_percent=result))$empty)
  result$query_templates <- paste0(result$query_templates,' unexpected')
  stopifnot(inherits(try(atlas_query_template_context(list(patobank_ki67_percent=result)),silent=TRUE),'try-error'))
})
cat('PASS unbound file, unavailable relation, validated template and rejected custom text\n')
