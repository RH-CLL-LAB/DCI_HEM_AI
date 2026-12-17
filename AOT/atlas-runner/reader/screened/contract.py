"""Typed references to one validated return. No queries, inferred joins or imputation.

Use Lookup only with the unmodified output of validate() following manifest
verification. Supply an independently trusted decision digest for ordinary
retrieval. A digest read from the same untrusted file cannot grant approval.
References preserve exact CSV spelling, including leading zeroes.
An answer describes one cell at its published grain, never a pooled estimate.
"""
from dataclasses import dataclass
from hashlib import sha256
import re
from types import MappingProxyType

from .package import encode, require
from .validate import (SCHEMAS, PAIR_MATCHED, PAIR_UNASSESSED, PAIR_USE, _json,
                       _pair_permissions, _pairs, _coverage, coverage_availability, coverage_receipts, recording_bounds,
                       disclosure_review_required, _ValidatedTables)


COVERAGE_TABLES = {
    "atlas_temporal_coverage_years": ("date_column", "year"),
    "atlas_date_quality_counts": ("date_column", "date_quality"),
    "atlas_spatial_region_counts": ("region_column", "region"),
}


# Physical row grain, authority of the row and scope of any quantitative evidence.
GRAINS = {
    "source-evidence": ("logical source", "inventory", "stored_source_rows"),
    "field-evidence": ("column within logical source", "profile", "stored_source_rows_including_repeats"),
    "source-populations": ("supported population in one source", "population", "eligible_source_records"),
    "measurement-operations": ("source, dimension and optional value field", "original_assessment",
                               "source_population_when_released"),
    "collection-outcomes": ("supplementary assessment", "release_decision", "declared_scope"),
    "aggregate-products": ("assessment, descriptor and representation group", "group",
                           "eligible_source_records_or_encoding_people"),
    "test-coverage": ("source, result field, descriptor, observed scope, metric and group",
                      "breakdown", "one_availability_owner"),
    "resource-guide": ("resource", "documentation", "none"),
    "unassigned-sources": ("unassigned source", "documentation", "none"),
    "resource-pairs": ("configured ordered pair", "documentation", "none"),
    "relationship-evidence": ("ordered pair permission decision", "restriction", "none"),
    "relationship-coverage": ("ordered resource pair over all time", "overlap", "each_side_separately"),
    "registry_field_summaries": ("registered field", "summary", "distinct_assessed_people"),
    "registry-definition-review": ("registered field definition", "documentation", "none"),
    "registry-definition-sources": ("reference document", "documentation", "none"),
    "npu_display_dictionary": ("reference code", "terminology_only", "none"),
    "npu_dictionary_summary": ("dictionary metric", "terminology_only", "dictionary_entries"),
    "atlas_temporal_coverage": ("selected date per source", "date_inventory", "stored_source_rows"),
    "atlas_temporal_coverage_years": ("source, selected date and year label", "year", "stored_source_rows"),
    "atlas_temporal_date_quality": ("CSV row of potentially repeated privacy context", "context_only", "none"),
    "atlas_date_quality_counts": ("source, date and parsing class", "date_quality", "stored_source_rows"),
    "atlas_coverage_status": ("source, optional field and dimension", "release_decision", "none"),
    "atlas_spatial_region_coverage": ("domain and region", "regional_inventory", "declared_domain_basis"),
    "atlas_spatial_region_counts": ("source, region field and region", "region", "stored_source_rows"),
}

# Counts are specific to their table. Do not assign semantics from a column
# name alone, e.g. a definition's codes and units never describe stored values.
COUNTS = {
    "source-evidence": "n_rows counted_rows n_cols",
    "field-evidence": "n_rows n_available n_missing",
    "source-populations": "records eligible excluded people repeated",
    "measurement-operations": "distinct_people eligible_records excluded_records",
    "aggregate-products": "record_count person_count repeated",
    "test-coverage": "record_count person_count",
    "relationship-coverage": "people_left people_right shared only_left only_right",
    "registry_field_summaries": "denominator_n n_valid n_missing n_unrecognised n_conflicting minimum_cell_count",
    "atlas_temporal_coverage": "n_rows",
    "atlas_temporal_coverage_years": "n_rows support_k",
    "atlas_date_quality_counts": "n_rows support_k",
    "atlas_spatial_region_coverage": "n_rows",
    "atlas_spatial_region_counts": "n_rows support_k",
}
# Ratio fields specify numerator, denominator, scale and maximum validation error.
RATIOS = {
    ("field-evidence", "pct_available"): ("n_available", "n_rows", 100, "1e-11"),
    ("field-evidence", "pct_missing"): ("n_missing", "n_rows", 100, "1e-11"),
    ("measurement-operations", "coverage_pct"): ("eligible_records", "source-populations.records", 100, "0.0005"),
    ("aggregate-products", "share_of_eligible"): ("record_count", "source-populations.eligible", 1, "0.0000005"),
    ("relationship-coverage", "coverage_left"): ("shared", "people_left", 1, "1e-11"),
    ("relationship-coverage", "coverage_right"): ("shared", "people_right", 1, "1e-11"),
    ("atlas_temporal_coverage", "pct_available"): ("field-evidence.n_available", "n_rows", 100, "1e-11"),
    ("atlas_temporal_coverage_years", "pct_rows"): ("n_rows", "source-evidence.n_rows", 100, "1e-11"),
    ("atlas_spatial_region_counts", "pct_rows"): ("n_rows", "source-evidence.n_rows", 100, "1e-11"),
}
REQUIRED = {
    "source-evidence": "source_id source_status count_rule",
    "field-evidence": "source_id availability_privacy_status denominator measurement_basis permitted_join",
    "source-populations": COUNTS["source-populations"] + " route denominator",
    "measurement-operations": "status denominator priority key_route",
    "collection-outcomes": "source field module state screen denominator basis review unit_decision comparison",
    "aggregate-products": "person_count scope basis terminology local_group unit_status",
    "test-coverage": "record_count person_count terminology_status local_group_status unit_status",
    "resource-pairs": "left right route_status",
    "relationship-evidence": "left right route_status permitted_use person_join_authorized",
    "relationship-coverage": "left right status cardinality time_scope study_join_authorised",
    "registry_field_summaries": ("minimum_cell_count kind count_basis collection_status data_status publication_status "
                                 "summary_status unit_status category_counts_json numeric_groups_json"),
    "atlas_date_quality_counts": "n_rows support_k partition_complete",
    "atlas_temporal_coverage_years": "support_k partition_complete count_privacy_status",
    "atlas_spatial_region_counts": "support_k partition_complete count_privacy_status",
    "atlas_coverage_status": "collection_status release_status",
}
OPTIONAL_KEYS = {("measurement-operations", "value_column"), ("atlas_coverage_status", "column_name")}

# Closed vocabularies come from the supported contracts, never an observed
# list. All other text remains descriptive and cannot grant permission.
SCOPE = "whole_source linked_only"
STATES = {
    "source-evidence": dict(source_status="profiled helper alias embedded manual_unavailable",
                            count_rule="stored_rows_once_per_inventory excluded_repeated_inventory no_independent_count"),
    "field-evidence": dict(denominator="stored_source_rows_including_repeats no_field_profile",
                           availability_privacy_status="screened_counts withheld_small_complementary_cells not_profiled",
                           measurement_basis="source_records schema_only", stored_unit_status="unverified",
                           permitted_join="none_from_metadata_alone"),
    "source-populations": dict(route="direct indirect", denominator=SCOPE),
    "measurement-operations": dict(
        dimension="year date_quality date_format region vital laboratory date_agreement",
        priority="P0 P1 P2 standard", key_route="direct indirect none reference",
        denominator=SCOPE + " unassessed records_only",
        status="published withheld_privacy incomplete_support no_usable_values unavailable failed budget_skipped "
               "inapplicable assessed completed"),
    "collection-outcomes": dict(
        state="complete field_absent timeout failed budget_skipped source_unavailable binding_unavailable "
              "no_support combined_capacity category_overflow empty_source construction_failed query_failed unavailable",
        screen="screened partial withheld requires_band_review withheld_sibling private_comparison unavailable",
        denominator=SCOPE, unit_decision="unverified not_applicable requires_source_evidence",
        comparison="unchanged changed_check_registry_outcome additional absent_or_unavailable"),
    "aggregate-products": dict(scope=SCOPE, basis="source_records_and_distinct_people candidate_year_only "
                               "distinct_people_encoding_only", unit_status="no_unit_inference",
                               terminology="matched not_applicable", local_group="matched outside_local_group not_applicable"),
    "test-coverage": dict(metric="frequency year scope", unit_status="unresolved observed_unverified",
                          terminology_status="matched not_applicable",
                          local_group_status="matched outside_local_group not_applicable"),
    "relationship-coverage": dict(
        status="published " + " ".join(sorted(PAIR_UNASSESSED)),
        cardinality="unassessed no_matches " + " ".join(sorted(PAIR_MATCHED)),
        time_scope="all_time_no_clinical_window", study_join_authorised="FALSE"),
    "resource-pairs": dict(route_status=" ".join(sorted(PAIR_USE))),
    "relationship-evidence": dict(route_status=" ".join(sorted(PAIR_USE)),
                                  permitted_use=" ".join(sorted(set(PAIR_USE.values()))),
                                  person_join_authorized="FALSE"),
    "registry_field_summaries": dict(
        kind="categorical numeric", unit_status="unverified", collection_status="complete field_absent",
        publication_status="published withheld_privacy needs_unit_evidence needs_mapping not_applicable",
        data_status="usable_values unknown all_missing all_unrecognised no_usable_values",
        summary_status="published withheld_privacy needs_unit_evidence field_absent all_missing all_unrecognised no_usable_values"),
    "atlas_coverage_status": dict(dimension="date_quality date_format year region",
        collection_status="complete no_approved_key absent needs_semantics inapplicable reference_records "
                          "query_failed budget_skipped",
        release_status="published no_approved_key absent missing_person_key partial_labels_counts_withheld "
                       "query_failed budget_skipped "
                       "withheld_privacy needs_semantics inapplicable reference_records"),
}
for _name in ("atlas_temporal_coverage_years", "atlas_spatial_region_counts"):
    STATES[_name] = dict(count_privacy_status="published withheld_partition_counts", partition_complete="true false")


def _field(table, column, keys):
    required = column in REQUIRED.get(table, "").split() or column in {"contract", "run_id", "build_id"}
    if column in keys and (table, column) not in OPTIONAL_KEYS:
        required = True
    spec = dict(type="text", nullable=not required, precision="exact_spelling", role="identity" if column in keys else "context")
    if column in COUNTS.get(table, "").split():
        spec.update(type="nonnegative integer", precision="exact", minimum=0, maximum=2**53-1, role="count")
        if column in {"n_cols", "support_k", "minimum_cell_count"}:
            spec["role"] = "policy_or_structure"
        if column in {"person_count", "people", "distinct_people", "repeated", "people_left", "people_right", "denominator_n",
                      "only_left", "only_right", "shared"} or (table == "registry_field_summaries" and column.startswith("n_")):
            spec["role"] = "scoped_people"
        if column == "repeated":
            spec["definition"] = "Two or more records within this exact scope."
    elif (table, column) in RATIOS:
        numerator, denominator, scale, tolerance = RATIOS[table, column]
        spec.update(type="percentage" if scale == 100 else "fraction", precision="released_decimal",
                    role="ratio", numerator=numerator, denominator=denominator, scale=scale,
                    absolute_tolerance=tolerance, rounded_zero_is_exact=False)
    elif table == "registry_field_summaries" and column in {"category_counts_json", "numeric_groups_json"}:
        spec.update(type="JSON array", precision="screened_only", role="distribution",
                    denominator="n_valid", empty_array="no_released_distribution")
    if column in STATES.get(table, {}):
        spec["allowed"] = STATES[table][column].split()
    return spec


def _join(name, source, target, key, *, unique=False):
    return dict(name=name, source=source, target=target, source_columns=key.split(),
                cardinality="one_to_one" if unique else "many_to_one",
                max_matches_per_source_row=1, on_missing_or_duplicate="reject",
                use="metadata_only", study_join_authorised=False)


def _joins(keys):
    joins = [
        _join("assessment", "aggregate-products", "collection-outcomes", "id"),
        _join("population", "source-populations", "source-evidence", "table_name", unique=True),
        _join("field", "field-evidence", "source-evidence", "source_name"),
        _join("test_owner", "test-coverage", "aggregate-products", "table_name value_column descriptor"),
        _join("pair_permission", "resource-pairs", "relationship-evidence", "id", unique=True),
        _join("pair_outcome", "relationship-evidence", "relationship-coverage", "id", unique=True),
        _join("left_resource", "relationship-coverage", "resource-guide", "left"),
        _join("right_resource", "relationship-coverage", "resource-guide", "right"),
        _join("definition", "registry_field_summaries", "registry-definition-review",
              "table_name source_column", unique=True),
        _join("document", "registry-definition-review", "registry-definition-sources", "source_id"),
        _join("source", "collection-outcomes", "source-evidence", "source"),
        _join("operation", "measurement-operations", "source-evidence", "table_name"),
    ]
    for join in joins:
        join["target_columns"] = keys[join["target"]]
        if join["name"] == "test_owner":
            join["via"] = dict(table="collection-outcomes", match={"source": "table_name", "field": "value_column"},
                               where={"module": "availability", "state": "complete", "screen": ["partial", "screened"]},
                               max_matches=1)
            join["target_key"] = {"id": "via.id", "descriptor": "source.descriptor", "group_value": "availability"}
    return joins


REASONS = {
    "disclosure_hold": "The package is held. Refer it for independent disclosure review.",
    "release_unresolved": "Verify the current decision against the exact return and reader before retrieval.",
    "review_required": "Use a separately authorised private review context for this candidate.",
    "wrong_version": "Select the exact verified run and build.",
    "unsupported_use": "Use a single released metadata cell. Obtain separate review for any study use.",
    "no_binding": "Check the complete case-sensitive key, including every scope component.",
    "context_only": "Use the source context for review only. No unique analytical key is available.",
    "no_value": "Check release and support states. Do not estimate a missing value.",
    "not_released": "Review the release decision. Never reconstruct a suppressed result.",
    "unverified_unit": "Obtain a reviewed stored-unit binding before interpreting measurements.",
    "uncertain_timing": "Obtain confirmation of the event definition and date convention.",
    "conflicting_definition": "Resolve documentary conflicts with the source custodian.",
}


def _digest(obj):
    return sha256(encode(obj).encode("utf-8")).hexdigest()


def _evidence_digest(t):
    # Bind the actual validated rows as well as the two contracts and the
    # input manifest. Hash each table separately to bound temporary memory.
    return _digest({name: _digest(value) for name, value in t.items()})


def _pin(value):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def release_decision(t, *, revision, input_sha256, profile_sha256,
                     review_only, disclosure_hold, approved=False, registry_review=None):
    """Bind the caller's verified decision to a single candidate.

    The digest detects drift. Authorisation must come from the trusted
    caller after independent review, never from a self-declared archive.
    Automatic screening can require a hold, never grant permission.
    """
    require(all(type(v) is bool for v in (review_only, disclosure_hold, approved)),
            "Invalid release flags")
    require(type(revision) is str and revision.strip() and _pin(input_sha256) and _pin(profile_sha256),
            "Invalid decision provenance")
    held = disclosure_review_required(t, registry_review=registry_review) or disclosure_hold
    require(type(t) is _ValidatedTables, "Missing validated registry binding")
    proof = t.registry_review
    if any(row["summary_method"] == "complete_reviewed_recorded_codes"
                        and row["policy_version"] == "registry-summary-v2"
                        for row in t["registry_field_summaries"]):
        require(proof.archive and proof.profiles, "Missing authenticated registry settings")
    require((not proof.archive or input_sha256 == proof.archive)
            and (not proof.profiles or profile_sha256 in proof.profiles), "Wrong registry review profile")
    require(not (approved and (review_only or held)), "Approval conflicts with review restrictions")
    state = "held" if held else "review_only" if review_only else "approved" if approved else "unresolved"
    manifest = t["public-manifest"]
    record = dict(version=1, run=manifest["run_id"], build=manifest["build_id"], revision=revision,
                  input_sha256=input_sha256, profile_sha256=profile_sha256, evidence_sha256=_evidence_digest(t),
                  disclosure_hold=held, review_only=state != "approved", state=state)
    if proof.policy != "null":
        record["registry_policy_sha256"] = _digest(proof.policy)
    return dict(record, decision_sha256=_digest(record))


@dataclass(frozen=True)
class ReviewContext:
    """Explicit local review intent, supplied only after external authorisation."""

    decision_sha256: str
    purpose: str

    def __post_init__(self):
        require(_pin(self.decision_sha256) and type(self.purpose) is str
                and self.purpose in ("verification", "disclosure_review", "clinical_review"),
                "A current private review decision and purpose are required")

    @classmethod
    def for_private_review(cls, decision, *, purpose):
        require(type(decision) is dict and decision.get("state") in ("held", "review_only")
                and decision.get("review_only") is True and "decision_sha256" in decision,
                "A current private review decision is required")
        return cls(decision["decision_sha256"], purpose)


def _checked_decision(t, decision, expected_pin, *, registry_review=None):
    """Never echo untrusted or stale decision fields into responses."""
    if type(decision) is dict and (
            (expected_pin is None and decision.get("state") != "approved") or
            (_pin(expected_pin) and decision.get("decision_sha256") == expected_pin)):
        try:
            expected = release_decision(
                t, revision=decision["revision"], input_sha256=decision["input_sha256"],
                profile_sha256=decision["profile_sha256"], review_only=decision["state"] == "review_only",
                disclosure_hold=decision["disclosure_hold"], approved=decision["state"] == "approved",
                registry_review=registry_review)
            # Compare JSON types strictly. Python alone equates 1 with True.
            if expected.keys() == decision.keys() and all(
                    type(decision[k]) is type(v) and decision[k] == v for k, v in expected.items()):
                return expected
        except (ValueError, KeyError, TypeError):
            pass
    manifest = t["public-manifest"]
    try:
        held = disclosure_review_required(t, registry_review=registry_review) or (type(decision) is dict and decision.get("disclosure_hold") is True)
    except (ValueError, KeyError, TypeError):
        # The evidence may have changed since validation. No access is safe.
        held = True
    return dict(version=1, run=manifest["run_id"], build=manifest["build_id"],
                state="held" if held else "unresolved", review_only=True, disclosure_hold=held)


class Lookup:
    """Bind exact CSV keys once. A successful resolution returns one cell, never a row set."""

    def __init__(self, t, *, decision=None, review_context=None, expected_decision_sha256=None, registry_review=None):
        from .project import KEYS
        self.keys = {name: key.split() for name, key in KEYS.items()}
        require(self.keys.keys() == SCHEMAS.keys() == GRAINS.keys(), "Inconsistent contract coverage")
        manifest = t["public-manifest"]
        self.run, self.build = manifest["run_id"], manifest["build_id"]
        files = {f["path"]: f["sha256"] for f in manifest["files"]}
        self.tables, self._rows = {}, {}
        for name, keys in self.keys.items():
            filename = "downloads/" + name + ".csv"
            rows = t[name]
            columns = list(rows[0]) if rows else SCHEMAS[name].split()
            require(set(columns) == set(SCHEMAS[name].split()), "Contract column mismatch")
            fields = {c: _field(name, c, keys) for c in columns}
            index = self._rows[name] = {}
            closed = {c: info["allowed"] for c, info in fields.items() if "allowed" in info}
            mandatory = [c for c in columns if not fields[c]["nullable"]]
            for row in rows:
                require(row.keys() == fields.keys() and all(row[c] != "" for c in mandatory),
                        "Incomplete contract row")
                require(all(not row[c] or row[c] in allowed for c, allowed in closed.items()), "Invalid contract state")
                require(row.get("run_id", self.run) == self.run and row.get("build_id", self.build) == self.build,
                        "Mixed release in catalogue")
                if keys:
                    key = tuple(row[c] for c in keys)
                    require(key not in index, "Duplicate catalogue key")
                    # Preserve the snapshot bound to the decision even if
                    # an input dictionary is later reused by another caller.
                    index[key] = MappingProxyType(row.copy())
            grain, role, denominator = GRAINS[name]
            self.tables[name] = dict(file=filename, sha256=files[filename], rows=len(rows), identity=keys,
                grain=grain, owner_role=role, denominator=denominator, lookup=bool(keys),
                columns=columns, fields=fields, types={c: info["type"] for c, info in fields.items()},
                states={c: sorted({r[c] for r in rows}) for c in columns if c in closed or c in
                        {"state", "screen", "summary_status", "route", "status", "denominator",
                         "unit_status", "scope", "metric", "release_status", "definition_status"}},
                allowed_states=closed)
        record = _checked_decision(t, decision, expected_decision_sha256, registry_review=registry_review)
        self._coverage_links, self._available, self._recording = {}, {}, {}
        # A stale decision can only abstain. Never derive new coverage
        # context from rows that no longer belong to that decision.
        if "decision_sha256" in record:
            _coverage(t, t["rebuild-contract"]["threshold"],
                      {src: row for (src,), row in self._rows["source-evidence"].items()},
                      self._rows["field-evidence"])
            self._coverage_links = coverage_receipts(t)
            self._available = coverage_availability(t)
            self._recording = recording_bounds(t)
        self.joins = _joins(self.keys)
        self._bind()
        self._rows = MappingProxyType({name: MappingProxyType(rows) for name, rows in self._rows.items()})
        self._release = MappingProxyType(record)
        self._review = None
        if type(review_context) is ReviewContext:
            try:
                context = ReviewContext.for_private_review(record, purpose=review_context.purpose)
                if context == review_context:
                    self._review = context
            except ValueError:
                pass
        self._blocked = None
        if review_context is not None and self._review is None:
            self._blocked = "review_required"
        elif record["review_only"] and not self._review:
            self._blocked = {"held": "disclosure_hold", "review_only": "review_required"}.get(
                record["state"], "release_unresolved")
        if self._blocked:
            self._rows = MappingProxyType({})
        else:
            # A caller cannot turn a changed relationship into trusted
            # metadata merely by computing a fresh decision digest.
            _pairs(t, t["rebuild-contract"]["threshold"],
                   {key: row for (key,), row in self._rows["resource-guide"].items()},
                   {key: row for (key,), row in self._rows["source-populations"].items()})

    @property
    def rows(self):
        """Read-only verified rows for authorised reconciliation only."""
        require(not self._blocked, "No current access decision for this package")
        return self._rows

    def _restriction(self):
        return dict(release_decision=dict(self._release), release_state=self._release["state"],
                    review_only=self._release["review_only"], disclosure_hold=self._release["disclosure_hold"],
                    review_purpose=self._review.purpose if self._review else None)

    def _bind(self):
        for join in self.joins:
            source, target = self._rows[join["source"]], self._rows[join["target"]]
            if join["name"] == "test_owner":
                continue
            resolved = [tuple(row[c] for c in join["source_columns"]) for row in source.values()]
            require(all(key in target for key in resolved), "Unbound catalogue relationship")
            if join["cardinality"] == "one_to_one":
                require(len(set(resolved)) == len(resolved), "Ambiguous catalogue relationship")
        # An allowed literal can still be wrong for its specific route.
        pair_rows = self._rows["resource-pairs"]
        permissions = self._rows["relationship-evidence"]
        require(pair_rows.keys() == permissions.keys(), "Unmatched relationship permission")
        for key, original in pair_rows.items():
            _pair_permissions(original, permissions[key], self._rows["relationship-coverage"][key])
        self.channels = {}
        for (job_id,), job in self._rows["collection-outcomes"].items():
            if job["module"] == "availability" and job["state"] == "complete" and job["screen"] in {"screened", "partial"}:
                key = (job["source"], job["field"])
                require(key not in self.channels, "Ambiguous result channel")
                self.channels[key] = job_id
        seen = set()
        for job_id, code, group in self._rows["aggregate-products"]:
            job = self._rows["collection-outcomes"][job_id,]
            require(job["state"] == "complete" and job["screen"] in {"screened", "partial"}
                    and (job["source"],) in self._rows["source-populations"],
                    "Unreleased assessment cannot supply a product")
            if group != "availability":
                continue
            source, field = job["source"], job["field"]
            require(self.channels.get((source, field)) == job_id and (source, code) not in seen,
                    "Ambiguous or unreleased descriptor owner")
            seen.add((source, code))
        for key in self._rows["test-coverage"]:
            owner = self._owner(key)
            require(owner in self._rows["aggregate-products"]
                    and self._rows["aggregate-products"][owner]["scope"] == "whole_source",
                    "Missing exact test owner")

    def _owner(self, key):
        return self.channels.get(key[:2]), key[2], "availability"

    def _reference(self, table, key):
        info = self.tables[table]
        return dict(run=self.run, build=self.build, file=info["file"], sha256=info["sha256"],
                    key=dict(zip(info["identity"], key, strict=True)))

    def resolve(self, table, key, column, *, run, build, purpose="metadata"):
        """Request one exact cell, e.g. key={"source_name": "Example"}. Never execute returned text."""
        def stop(reason, reference=None):
            return dict(decision="abstain", reason=reason, next_step=REASONS[reason], reference=reference,
                        **self._restriction())

        if self._blocked:
            return stop(self._blocked)
        if (run, build) != (self.run, self.build):
            return stop("wrong_version")
        if not isinstance(purpose, str):
            return stop("unsupported_use")
        if purpose != "metadata":
            return stop({"stored_unit": "unverified_unit", "event_time": "uncertain_timing"}.get(purpose, "unsupported_use"))
        if (not isinstance(table, str) or not isinstance(column, str)
                or table not in self.tables or column not in self.tables[table]["fields"]):
            return stop("no_binding")
        info = self.tables[table]
        if not info["lookup"]:
            return stop("context_only")
        if (not isinstance(key, dict) or set(info["identity"]) != key.keys()
                or not all(isinstance(v, str) for v in key.values())):
            return stop("no_binding")
        identity = tuple(key[k] for k in info["identity"])
        row = self.rows[table].get(identity)
        if row is None:
            return stop("no_binding")
        ref = self._reference(table, identity)
        ref["column"] = column
        if (column in {"definition", "reference_codes", "form_codes"}
                and row.get("definition_status") == "conflicting_documentation"):
            return stop("conflicting_definition", ref)
        field = info["fields"][column]
        if field["role"] == "distribution":
            if row["publication_status"] != "published" or not _json(row[column]):
                return stop("not_released", ref)
        if not row[column]:
            if row.get("count_privacy_status") == "withheld_partition_counts" or any(
                row.get(k, "").startswith("withheld") for k in ("availability_privacy_status", "publication_status", "status")
            ):
                return stop("not_released", ref)
            return stop("no_value", ref)
        result = dict(decision="resolved", reference=ref, value=row[column], field=field, **self._restriction(),
                      grain=info["grain"], denominator=field.get("denominator", info["denominator"]),
                      study_join_authorised=False, sum_people=False,
                      unit_authority="none_for_stored_values", date_authority="descriptive_only",
                      states={c: row[c] for c in info["allowed_states"]})
        if table in {"field-evidence", "registry-definition-review", "registry_field_summaries"}:
            review = self.rows["registry-definition-review"].get(identity)
            if review:
                result["definition"] = self._reference("registry-definition-review", identity)
                result["document"] = self._reference("registry-definition-sources", (review["source_id"],))
                result["context"] = dict(definition_status=review["definition_status"],
                                         stored_evidence_status=review["stored_evidence_status"],
                                         phase=review["phase"], mapping_authorised=False)
        if table in COVERAGE_TABLES or table == "atlas_coverage_status":
            if table == "atlas_coverage_status":
                binding = identity
            else:
                col, dimension = COVERAGE_TABLES[table]
                binding = row["table_name"], row[col], dimension
            status = self.rows["atlas_coverage_status"][binding]
            result["context"] = dict(collection_status=status["collection_status"],
                                     release_status=status["release_status"],
                                     availability_comparison=self._available.get(binding, "not_compared"),
                                     operation_status="not_bound")
            result["assessment"] = self._reference("atlas_coverage_status", binding)
            operation = self._coverage_links.get(binding)
            if operation is not None:
                result["operation"] = self._reference("measurement-operations", operation)
                result["context"]["operation_status"] = self.rows["measurement-operations"][operation]["status"]
        if table in {"relationship-evidence", "resource-pairs"}:
            outcome = self.rows["relationship-coverage"][identity]
            result["outcome"] = self._reference("relationship-coverage", identity)
            result["context"] = dict(route_status=row["route_status"], status=outcome["status"],
                                     cardinality=outcome["cardinality"], study_join_authorised=False)
        if table in {"aggregate-products", "test-coverage"}:
            owner = self._owner(identity) if table == "test-coverage" else identity
            if table == "test-coverage":
                result["owner"] = self._reference("aggregate-products", owner)
            job_key = owner[:1]
            job = self.rows["collection-outcomes"][job_key]
            result["assessment"] = self._reference("collection-outcomes", job_key)
            result["context"] = {c: job[c] for c in ("source", "field", "screen", "module", "denominator", "review")}
            result["context"]["recording_bound"] = self._recording.get(job_key[0], "not_compared")
            result["context"]["key_route"] = self.rows["source-populations"][job["source"],]["route"]
            result["population"] = self._reference("source-populations", (job["source"],))
            if table == "aggregate-products" and field["role"] in {"count", "scoped_people"}:
                result["denominator"] = ("distinct_assessed_people" if job["module"] == "encoding"
                                         else "eligible_source_records" if field["role"] == "count"
                                         else "distinct_people_in_exact_group")
        return result


def describe(t, *, decision=None, expected_decision_sha256=None):
    lookup = Lookup(t, decision=decision, expected_decision_sha256=expected_decision_sha256)
    record = dict(lookup._release)
    return dict(version=2, run=lookup.run, build=lookup.build, tables=lookup.tables,
                decision=record, review_only=record["review_only"], disclosure_hold=record["disclosure_hold"],
                release_state=record["state"],
                contract=t["rebuild-contract"], joins=lookup.joins,
                use=dict(purposes=["metadata"], study_join_authorised=False, sum_people=False,
                         default_retrieval="abstain" if record["review_only"] else "metadata",
                         review_context="separate_authorisation_bound_to_decision_and_purpose",
                         unit_authority="none_for_stored_values", date_authority="descriptive_only",
                         join_policy="listed_exact_metadata_relations_only",
                         provenance=["run", "build", "file", "sha256", "key", "column"],
                         abstentions=REASONS, lookup="screened.contract.Lookup.resolve"),
                rules={"namespace": "One verified return. Use exact logical source and column spelling.",
                       "missing": "An empty cell is unavailable. Never coerce it to zero.",
                       "records": "Counts refer to the displayed scope. No population addition or intersection.",
                       "coverage": "Use the bound date receipt only. Unresolved or upper-bound-only comparisons "
                                   "cannot establish a complete partition of recorded values.",
                       "relationship": "Read the route and outcome together. Permission text alone grants no access. "
                                       "Coverage is directional. No study join is authorised.",
                       "encoding": "Finite syntax only. A token does not establish a clinical event.",
                       "shares": "Rounded fraction of eligible source records, including for a year.",
                       "numeric": "Parsing does not confirm units or clinical meaning.",
                       "types": "CSV stored as UTF-8 text. Types describe nonblank cells only. A text key preserves leading zeroes.",
                       "repeat": "People with two or more eligible records in the exact displayed scope.",
                       "status": "State describes assessment and screen governs release. Observed states are inventory only."})
