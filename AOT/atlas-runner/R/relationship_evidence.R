relationship_terminal_status <- function() {
  c('needs_review','requires_bridge','source_unavailable','binding_mismatch','incomplete_keys',
    'query_failed','budget_skipped','invalid_evidence')
}

# The eight cells partition distinct nonmissing keys by side and multiplicity.
# Even a qualitative multiplicity label can disclose a small repeated group.
relationship_cells <- function() {
  c('left_one','left_repeated','right_one','right_repeated','both_one',
    'left_repeated_match','right_repeated_match','both_repeated')
}

relationship_outcome <- function(pair_id,status,cardinality=NULL,left=NULL,right=NULL,matched=NULL) {
  list(pair_id=pair_id,status=status,cardinality=cardinality,
       left_people=left,right_people=right,matched_people=matched)
}

relationship_release <- function(pair_id,cells,k) {
  expected <- relationship_cells()
  invalid <- relationship_outcome(pair_id,'invalid_evidence')
  if (!is.numeric(k) || length(k)!=1L || !is.finite(k) || k<5 || k!=floor(k)) return(invalid)
  if (!is.numeric(cells) || length(cells)!=length(expected) || !setequal(names(cells),expected) ||
      any(!is.finite(cells)) || any(cells<0 | cells!=floor(cells)) || sum(cells)>2^53-1) return(invalid)
  if (any(cells>0 & cells<k)) return(relationship_outcome(pair_id,'withheld_privacy'))
  matched <- sum(cells[c('both_one','left_repeated_match','right_repeated_match','both_repeated')])
  left <- matched + sum(cells[c('left_one','left_repeated')])
  right <- matched + sum(cells[c('right_one','right_repeated')])
  if (min(left,right)==0) return(relationship_outcome(pair_id,'empty_source'))
  cardinality <- if (matched==0) 'no_matches' else if (cells[['both_repeated']]>0) 'many_to_many' else
    if (cells[['left_repeated_match']]>0 && cells[['right_repeated_match']]>0) 'mixed_direction' else
    if (cells[['left_repeated_match']]>0) 'many_to_one' else
    if (cells[['right_repeated_match']]>0) 'one_to_many' else 'one_to_one'
  relationship_outcome(pair_id,'published',cardinality,left,right,matched)
}

# Derived private review metrics use the same all-or-nothing disclosure test
# as the public reader. An unsuccessful check never yields a rate or a zero.
relationship_support <- function(pair_id,result,k) {
  release <- if (identical(result$status,'complete')) relationship_release(pair_id,result$cells,k) else
    if (is.character(result$status) && length(result$status)==1L && result$status %in% relationship_terminal_status())
      relationship_outcome(pair_id,result$status) else relationship_outcome(pair_id,'invalid_evidence')
  fields <- c('left_people','right_people','matched_people','left_unmatched','right_unmatched',
              'left_repeated_people','right_repeated_people','matched_left_fraction','matched_right_fraction')
  out <- data.frame(pair_id=pair_id,status=release$status,cardinality=NA_character_)
  for (field in fields) out[[field]] <- NA_real_
  out$time_status <- 'not_measured_source_wide_only'
  if (!identical(release$status,'published')) return(out)
  cells <- result$cells
  out$cardinality <- release$cardinality
  out$left_people <- release$left_people
  out$right_people <- release$right_people
  out$matched_people <- release$matched_people
  out$left_unmatched <- sum(cells[c('left_one','left_repeated')])
  out$right_unmatched <- sum(cells[c('right_one','right_repeated')])
  out$left_repeated_people <- sum(cells[c('left_repeated','left_repeated_match','both_repeated')])
  out$right_repeated_people <- sum(cells[c('right_repeated','right_repeated_match','both_repeated')])
  out$matched_left_fraction <- release$matched_people / release$left_people
  out$matched_right_fraction <- release$matched_people / release$right_people
  out
}

# Each grouped table contributes one row per key before the two sides meet.
# Only bounded category names and aggregate counts cross the DB connection.
relationship_sql <- function(conn,left,right) {
  grouped <- function(side) {
    ref <- DBI::dbQuoteIdentifier(conn,DBI::Id(schema=side$schema,table=side$table))
    key <- DBI::dbQuoteIdentifier(conn,side$key)
    paste('SELECT',key,'AS k, COUNT(*) AS n FROM',ref,'GROUP BY',key)
  }
  paste0('WITH l AS (',grouped(left),'), r AS (',grouped(right),'), ',
    'sides AS (SELECT k,n AS lcount,0 AS rcount FROM l UNION ALL SELECT k,0,n FROM r), ',
    'keys AS (SELECT k,MAX(lcount) AS lcount,MAX(rcount) AS rcount FROM sides GROUP BY k), ',
    "classified AS (SELECT CASE WHEN k IS NULL THEN 'incomplete_keys' ",
    "WHEN rcount=0 AND lcount=1 THEN 'left_one' WHEN rcount=0 THEN 'left_repeated' ",
    "WHEN lcount=0 AND rcount=1 THEN 'right_one' WHEN lcount=0 THEN 'right_repeated' ",
    "WHEN lcount=1 AND rcount=1 THEN 'both_one' WHEN rcount=1 THEN 'left_repeated_match' ",
    "WHEN lcount=1 THEN 'right_repeated_match' ELSE 'both_repeated' END AS cell FROM keys) ",
    'SELECT cell,COUNT(*) AS n FROM classified GROUP BY cell')
}

relationship_groups <- function(groups) {
  fields <- relationship_cells()
  invalid <- list(status='invalid_evidence',cells=NULL)
  if (!is.data.frame(groups) || !identical(names(groups),c('cell','n')) ||
      anyNA(groups$cell) || anyDuplicated(groups$cell) ||
      any(!groups$cell %in% c(fields,'incomplete_keys'))) return(invalid)
  n <- suppressWarnings(as.numeric(as.character(groups$n)))
  if (any(!is.finite(n)) || any(n<1 | n!=floor(n)) || sum(n)>2^53-1) return(invalid)
  if ('incomplete_keys' %in% groups$cell) return(list(status='incomplete_keys',cells=NULL))
  cells <- setNames(numeric(length(fields)),fields)
  cells[groups$cell] <- n
  list(status='complete',cells=cells)
}
