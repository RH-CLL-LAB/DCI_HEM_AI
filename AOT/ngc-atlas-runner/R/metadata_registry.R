# A registry contract certifies the partition, not permission to cite it.
# Keep one decision for the published rows, browser and offline consumers.
atlas_registry_decision <- function(protection, scope) {
  result <- function(action, reason, evidence = "unavailable")
    list(effective_action = action, decision_reason = reason, evidence_scope = evidence)
  if (identical(protection, "protected_field"))
    return(result("abstain", "Protected field. Cite its identity only. Ask the data custodian before using counts."))
  if (!identical(protection, "schema_only"))
    return(result("abstain", "Field protection unresolved. Cite identity only until the data custodian confirms permission."))
  if (identical(scope, "distribution"))
    return(result("cite_grouped", "Cite only the approved groups and their assessed denominator for this exact field.", scope))
  if (identical(scope, "assessed_counts_only"))
    return(result("cite_assessed_counts", "Cite only the assessed counts for this field. No distribution is available.", scope))
  result("abstain", "No approved registry counts for this field. Check the assessment status with the data custodian.")
}

atlas_registry_protections <- function(rows, dictionary_fields) {
  index <- atlas_meta_keys(dictionary_fields)
  ids <- atlas_meta_pair(vapply(rows, `[[`, character(1), "table_name"),
                         vapply(rows, `[[`, character(1), "source_column"))
  unname(vapply(match(ids, index), function(i) {
    p <- if (!is.na(i)) dictionary_fields[[i]]$protection
    if (identical(p, "schema_only") || identical(p, "protected_field")) p else "unknown"
  }, character(1)))
}

# Apply the same dictionary rules as the final catalogue. Both inputs have
# already passed the privacy walk. Never infer permission from a registry name.
atlas_registry_dictionary <- function(safe) {
  atlas_meta_graph(list(sources = safe$sources, columns = safe$column_rows,
                        column_profiles = safe$column_profile_rows))$fields
}

# Before shards or downloads are written, replace even a safe assessed zero
# when the field is identity-only. Preserve honest nonquantitative statuses
# (field absent, collection failure, etc.) and the signed registry row shape.
atlas_screen_registry_authority <- function(safe, project_root) {
  rows <- safe$panels$registry_field_summaries
  if (!length(rows)) return(safe)
  protection <- atlas_registry_protections(rows, atlas_registry_dictionary(safe))
  restricted <- rows[protection != "schema_only"]
  if (!length(restricted)) return(safe)
  # Withhold alternate counts on these same fields only. Whole-source totals
  # and separately authorized fields with the same column name stay unchanged.
  sources <- vapply(restricted, `[[`, character(1), "table_name")
  keys <- atlas_meta_pair(sources, vapply(restricted, `[[`, character(1), "source_column"))
  measures <- c("n_rows", "n_available", "pct_available", "n_missing", "pct_missing", "n_distinct_capped",
                "min", "mean", "median", "max", "p25", "p75", "n", "pct_rows")
  mask <- function(records, field) lapply(records, function(r) {
    if (!isTRUE(r$table_name %in% sources) || !isTRUE(atlas_meta_pair(r$table_name, r[[field]]) %in% keys)) return(r)
    held <- intersect(measures, names(r))
    if (length(held)) {
      r[held] <- list(NULL)
      if (is.null(r$availability_privacy_status)) r$availability_privacy_status <- "registry_identity_only"
    }
    r
  })
  for (id in intersect(c("column_profile_rows", "column_rows", "column_top_value_rows"), names(safe)))
    safe[[id]] <- mask(safe[[id]], "column_name")
  for (id in intersect(c("damyda_numeric_fields", "damyda_clinical_profile", "lyfo_clinical_profile", "cll_clinical_profile"), names(safe$panels)))
    safe$panels[[id]] <- mask(safe$panels[[id]], "source_column")
  fields <- registry_v2_fields(project_root)
  keys <- vapply(fields, atlas_registry_privacy_identity, character(1))
  for (i in seq_along(rows)) {
    r <- rows[[i]]
    scope <- if (identical(r$summary_status, "published")) "distribution" else if (!is.null(r$denominator_n)) "assessed_counts_only" else next
    if (atlas_registry_decision(protection[i], scope)$effective_action != "abstain") next
    if (identical(r$contract_version, "registry-summary-v2")) {
      hit <- which(keys == atlas_registry_privacy_identity(r))
      if (length(hit) != 1L) stop("Unresolved registry policy", call. = FALSE)
      rows[[i]] <- registry_v2_row(fields[[hit]], "withheld_privacy", r$minimum_cell_count)
    } else {
      rows[[i]] <- atlas_registry_privacy_canonical(r, r$minimum_cell_count, "field_unavailable")
    }
  }
  safe$panels$registry_field_summaries <- rows
  safe
}

# Store the decision text once per rule in the existing lazy descriptor.
# Indices are zero-based and bound to the exact ordered shard field pairs.
atlas_registry_descriptor_decisions <- function(table, rows, safe, public_registry) {
  if (!length(rows)) return(table)
  pairs <- unlist(lapply(table$shards, `[[`, "fields"), recursive = FALSE, use.names = FALSE)
  if (!identical(pairs, unname(lapply(rows, function(r) list(r$table_name, r$source_column)))))
    stop("Registry decision index does not match the published fields", call. = FALSE)
  assessments <- atlas_metadata_registry(list(registry_field_summaries = rows), public_registry,
                                         atlas_registry_dictionary(safe))$assessments
  decisions <- lapply(assessments, function(a)
    a[c("field_protection", "effective_action", "decision_reason", "evidence_scope")])
  table$authority <- unique(decisions)
  table$decision_indices <- as.list(match(decisions, table$authority) - 1L)
  table
}

# Passive index of already screened registry_field_summaries. The input resource
# is the same validated registry_v2_public_resource used by the browser guard.
# Never hydrate a binding from a row, a column suffix or a reference dictionary.
atlas_metadata_registry <- function(canonical, resource, dictionary_fields = list()) {
  rows <- canonical[["registry_field_summaries"]]
  if (!length(rows)) return(list(assessments = list(), policies = list()))
  identities <- function(x) unname(vapply(x, atlas_registry_privacy_identity, character(1)))
  keys <- identities(rows)
  if (any(!nzchar(keys)) || anyDuplicated(keys))
    stop("Missing or duplicate registry assessment identity", call. = FALSE)
  protection <- atlas_registry_protections(rows, dictionary_fields)

  fields <- resource[["fields"]]
  field_keys <- identities(fields)
  if (anyDuplicated(field_keys)) stop("Duplicate registry policy identity", call. = FALSE)
  configured <- canonical[["damyda_numeric_fields"]]
  configured_keys <- identities(configured)
  assessments <- vector("list", length(rows))
  policies <- list()
  for (i in seq_along(rows)) {
    r <- rows[[i]]
    field_index <- match(keys[i], field_keys)
    field <- if (!is.na(field_index)) fields[[field_index]]
    numeric_field <- identical(r$kind, "numeric")
    configured_unit <- NULL
    hits <- which(configured_keys == keys[i])
    if (numeric_field && length(hits) == 1L) {
      unit <- configured[[hits]][["unit"]]
      if (is.character(unit) && length(unit) == 1L && !is.na(unit) && nzchar(unit))
        configured_unit <- unit
    }

    scope <- "unavailable"
    verified <- FALSE
    level <- NULL
    if (identical(r$contract_version, "registry-summary-v2") &&
        identical(resource$version, r$contract_version) && length(field)) {
      # Reuse the release guard to bind all metadata, partition, cells and
      # estimates to the selected policy. The public field carries the checksum
      # once at resource level rather than once per field.
      field$policy_checksum <- resource$checksum
      checked <- registry_v2_validate(r, field, atlas_registry_privacy_floor(r$minimum_cell_count))
      if (!is.null(checked)) {
        p <- field$binding$policy
        verified <- numeric_field && identical(checked$unit_status, "verified") &&
          identical(p$table_name, r$table_name) && identical(p$source_column, r$source_column) &&
          identical(p$unit_code, r$unit_code)
        if (identical(checked$publication_status, "published") && (!numeric_field || verified)) {
          scope <- "distribution"
        } else if (isTRUE(checked$n_valid == 0) && identical(checked$collection_status, "complete")) {
          scope <- "assessed_counts_only"
        }
      }
    } else if (identical(r$contract_version, "registry-summary-v1") &&
               identical(r$kind, "categorical") && identical(r$summary_status, "published") &&
               length(field) && atlas_registry_privacy_schema_ok(r, field)) {
      field$categories <- field$legacy_categories
      if (!is.null(atlas_registry_privacy_published(r, field, r$minimum_cell_count)))
        scope <- "distribution"
    }

    decision <- atlas_registry_decision(protection[i], scope)
    scope <- decision$evidence_scope
    if (protection[i] != "schema_only") {
      verified <- FALSE
      configured_unit <- NULL
    }

    # Emit no grouped policy unless this exact row passed the numeric release
    # checks. Band IDs retain their original edge indices after coarsening.
    if (verified && scope == "distribution") {
      level <- as.character(r$band_level)
      bands <- lapply(registry_v2_bands(p, r$band_level), function(b)
        list(band_id = b$id, lower = b$lower, upper = b$upper))
      policies[[length(policies) + 1L]] <- list(
        table_name = r$table_name, source_column = r$source_column,
        numeric_policy_version = "registry-numeric-policy-v1",
        numeric_policy_id = p$numeric_policy_id, numeric_policy_checksum = p$checksum,
        unit_code = p$unit_code, unit_evidence_checksum = r$unit_evidence_checksum,
        unit_binding_checksum = r$unit_binding_checksum, band_level = level,
        edges = p$edges, levels = p$levels, bands = bands,
        minimum_people = p$minimum_people, constant_policy = p$constant_policy
      )
    }
    assessments[[i]] <- list(
      table_name = r$table_name, source_column = r$source_column, contract_version = r$contract_version,
      kind = r$kind, summary_status = r$summary_status, count_basis = r$count_basis,
      collection_status = r$collection_status, data_status = r$data_status,
      publication_status = r$publication_status, policy_version = r$policy_version,
      policy_checksum = r$policy_checksum, evidence_scope = scope,
      field_protection = protection[i], effective_action = decision$effective_action,
      decision_reason = decision$decision_reason,
      configured_unit = configured_unit, unit_status = if (verified) "verified" else "unverified",
      verified_unit = if (verified) r$unit_code,
      numeric_policy_id = if (!is.null(level)) r$numeric_policy_id,
      numeric_policy_checksum = if (!is.null(level)) r$numeric_policy_checksum,
      band_level = level
    )
  }
  list(assessments = assessments, policies = policies)
}
