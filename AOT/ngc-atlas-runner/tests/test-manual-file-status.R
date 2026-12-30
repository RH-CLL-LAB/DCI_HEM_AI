source('tests/helper.R')
source_test_runtime()
# A successful file run must remain distinguishable from the default manual skip.
local({
  statuses <- function(status, strategy, type='file', n='20'){
    src <- data.frame(table_name='DANRICHT',canonical_resource_id='DANRICHT',
        source_type=type,chosen_strategy=strategy,resolver_type='manual_file',
        load_status=status,n_rows=n,n_cols='2',resolution_status='not_applicable',
        attempted_in_current_run='FALSE',profiled_in_current_run='FALSE',
        activation_status='special_manual',stringsAsFactors=FALSE)
    normalize_special_manual_run_statuses(sources=src)$sources
  }
  good <- statuses('ok','file_full_load')
  stopifnot(good$load_status=='ok',good$chosen_strategy=='file_full_load',
            good$attempted_in_current_run=='TRUE',good$profiled_in_current_run=='TRUE')
  stopifnot(statuses('ok','file_full_load',n=1e5)$load_status=='ok')
  for(s in list(statuses('ok','file_full_load',n='-1'),statuses('ok','file_full_load',n='2.5'),statuses('skipped','skip'),statuses('failed','file_full_load'),
                statuses('ok','file_full_load','dataset'),statuses('ok','file_full_load',n=''),
                statuses('ok','skip'))) {
    stopifnot(s$load_status=='manual_file_not_available',s$profiled_in_current_run=='FALSE')
  }
  plan <- read.delim('config/source-map.dalycare73.tsv',stringsAsFactors=FALSE)
  row <- plan[plan$table_name=='DANRICHT',]
  stopifnot(nrow(row)==1L,row$load_strategy=='skip',row$resolver_type=='manual_file')
})
cat('PASS explicit successful file, skipped, failed, unresolved and manual defaults\n')
