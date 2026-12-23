# Passive index of already screened registry_field_summaries. The input resource
# is the same validated registry_v2_public_resource used by the browser guard.
# Never hydrate a binding from a row, a column suffix or a reference dictionary.
atlas_metadata_registry <- function(canonical, resource) {
  rows <- canonical[["registry_field_summaries"]]
  if (!length(rows)) return(list(assessments = list(), policies = list()))
  identities <- function(x) unname(vapply(x, atlas_registry_privacy_identity, character(1)))
  keys <- identities(rows)
  if (any(!nzchar(keys)) || anyDuplicated(keys))
    stop("Missing or duplicate registry assessment identity", call. = FALSE)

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
      configured_unit = configured_unit, unit_status = if (verified) "verified" else "unverified",
      verified_unit = if (verified) r$unit_code,
      numeric_policy_id = if (!is.null(level)) r$numeric_policy_id,
      numeric_policy_checksum = if (!is.null(level)) r$numeric_policy_checksum,
      band_level = level
    )
  }
  list(assessments = assessments, policies = policies)
}
