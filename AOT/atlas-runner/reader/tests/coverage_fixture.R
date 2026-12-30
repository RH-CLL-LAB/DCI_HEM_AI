# Portable, fictional examples of the v1 column and outcome contract.
# A status is the complete coverage output for an unmeasured field.
states <- c("query_failed","budget_skipped")
rows <- data.frame(table_name="Oak",column_name="When",dimension="year",
                   collection_status=states,release_status=states,
                   operation=c("failed","budget_skipped"))
write.csv(rows,stdout(),row.names=FALSE)
