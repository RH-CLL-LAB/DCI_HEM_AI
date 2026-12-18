"""Read the screened v1 evidence tables from a previously verified site.

The caller must first verify the input's origin, archive digest and every
manifest asset with the matching trusted renderer. This module checks the
logical contracts of the screened projection. It never infers hidden cells,
joins people, parses raw clinical values, or grants release authorisation.
Only the unit-unverified profile is supported. A new approved band contract
requires a separate reader with a reviewed unit and band policy.
"""
from __future__ import annotations

import csv
import json
import re
from collections import Counter, defaultdict
from decimal import Decimal
from math import gcd
from pathlib import Path
from typing import NamedTuple

from hashlib import sha256
from .registry_bounds import assess_support, forced_small_tail
from .package import encode
from .joint import assess as _joint_assessment, assess_registry_partition


# Only contract column names, never any local source or field bindings.
SCHEMAS = {
    "collection-outcomes": (
        "contract run_id build_id source field module previous review id state denominator "
        "unit_decision basis screen comparison"),
    "source-populations": (
        "contract run_id build_id table_name route denominator records eligible excluded people repeated"),
    "aggregate-products": (
        "contract run_id build_id id descriptor group_value record_count person_count repeated scope "
        "share_of_eligible basis terminology local_group unit_status"),
    "test-coverage": (
        "contract run_id build_id table_name value_column descriptor specimen result_type observed_unit "
        "test_name metric group_value record_count person_count terminology_status local_group_status unit_status"),
    "relationship-coverage": (
        "contract run_id build_id pair left right status cardinality people_left people_right shared "
        "only_left only_right coverage_left coverage_right time_scope study_join_authorised"),
    "source-evidence": (
        "dictionary_version run_id build_id source_id source_name schema table database_status "
        "resource_id assigned_resource_id resource_label domain subdomain row_grain role derivation "
        "overlap_caveat n_rows n_cols profile_mode load_status alias_of source_status counted_rows "
        "count_rule key_status date_column date_status record_scope provenance date_meaning region_evidence "
        "year_evidence format_review parse_result regions_released years_released event_meaning_review "
        "region_meaning_review"),
    "field-evidence": (
        "dictionary_version run_id build_id source_id source_name schema table database_status "
        "resource_id assigned_resource_id resource_label domain subdomain row_grain role derivation "
        "overlap_caveat n_rows profile_mode load_status alias_of source_status key_status date_column "
        "date_status record_scope column_name column_type profile_kind is_sensitive clinical_concept_id "
        "concept_status denominator availability_privacy_status n_available n_missing pct_available "
        "pct_missing date_privacy_status numeric_privacy_status value_privacy_status display_name "
        "definition definition_status topic phase reference_id reference_locator reference_unit "
        "reference_codes coding_system confidence_level confidence provenance review_action "
        "stored_evidence_status stored_unit_status bound_display_unit registry_summary_status "
        "release_status registry_denominator distribution_denominator registry_mapping_status "
        "stored_code_status date_meaning barriers measurement_basis time_scope permitted_join"),
    "measurement-operations": (
        "table_name dimension value_column priority key_route date_column status denominator "
        "coverage_pct distinct_people excluded_records eligible_records reason"),
    "resource-guide": "id label domain sources row_grain role derivation time_anchor evidence",
    "resource-pairs": "id left right label basis scope route_status",
    "relationship-evidence": (
        "id left right label basis scope route_status run_id build_id permitted_use person_join_authorized"),
    "unassigned-sources": "source role reason",
    "registry_field_summaries": (
        "contract_version table_name source_column kind topic phase label policy_version policy_checksum "
        "mapping_status collection_status data_status publication_status summary_status minimum_cell_count "
        "count_basis summary_method unit_status unit_code unit_evidence_id unit_evidence_checksum "
        "numeric_policy_id numeric_policy_checksum band_level denominator_n n_valid n_missing n_unrecognised "
        "n_conflicting category_counts_json numeric_groups_json approximate_mean p25_band median_band "
        "p75_band iqr_lower iqr_upper modal_band unit_binding_checksum"),
    "registry-definition-review": (
        "table_name source_column label topic phase definition_status definition source_id locator form_unit "
        "form_codes stored_evidence_status review_action"),
    "registry-definition-sources": "id title url revision",
    "atlas_temporal_coverage": (
        "table_name domain subdomain atlas_role n_rows date_column pct_available selection_basis event_meaning "
        "availability_privacy_status date_privacy_status value_privacy_status"),
    "atlas_temporal_coverage_years": (
        "table_name domain subdomain atlas_role n_rows pct_rows date_column year coverage_basis partition_complete "
        "support_k person_support_safe outside_person_support_safe outside_record_support_safe count_privacy_status "
        "availability_privacy_status value_privacy_status"),
    "atlas_temporal_date_quality": (
        "table_name domain subdomain atlas_role availability_privacy_status date_privacy_status value_privacy_status"),
    "atlas_date_quality_counts": (
        "table_name date_column quality_state n_rows partition_complete support_k person_support_safe "
        "outside_person_support_safe outside_record_support_safe value_privacy_status"),
    "atlas_coverage_status": (
        "table_name column_name dimension collection_status release_status availability_privacy_status "
        "value_privacy_status"),
    "atlas_spatial_region_coverage": (
        "region_code region_name display_label domain coverage_status n_rows basis expected_remit"),
    "atlas_spatial_region_counts": (
        "table_name domain subdomain atlas_role region_code region_name n_rows pct_rows count_basis region_column "
        "partition_complete support_k person_support_safe outside_person_support_safe outside_record_support_safe "
        "count_privacy_status"),
    "npu_display_dictionary": (
        "code label label_da system system_spec unit definition property status source_url retrieved_on source_label note"),
    "npu_dictionary_summary": "metric label value",
}
_RUN = ("run_id", "build_id")
_UNSAFE = re.compile(r"[\x00-\x1f]|<[/!]?[a-z]+\b[^>]*>|javascript\s*:|^\s*[=+@-]", re.I)
_HEX = re.compile("[a-f0-9]{64}")
_RANGE = 2 ** 53 - 1
_RELEASED = {"screened", "partial"}
_UNKNOWN = {"unavailable", "unrecognised", "missing"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def _json(text):
    def checked(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs) and not {"__proto__", "prototype", "constructor"} & obj.keys(),
                "Duplicate or unsafe JSON key")
        return obj

    return json.loads(text, object_pairs_hook=checked, parse_float=Decimal,
                      parse_constant=lambda _: require(False, "Nonfinite JSON number"))


def _csv(path, name):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        parsed = csv.reader(stream, strict=True)
        header = next(parsed, [])
        require(sorted(header) == sorted(SCHEMAS[name].split()), "Unexpected header in " + name)
        rows = []
        for cells in parsed:
            require(len(cells) == len(header), "Wrong column count in " + name)
            row = dict(zip(header, cells))
            for key, value in row.items():
                if _UNSAFE.search(value):
                    # Some form definitions document a negative numeric sentinel.
                    require(key in {"reference_codes", "form_codes"}
                            and re.fullmatch(r"-[0-9]+(?: \([\w ]+\))?", value),
                            "Unexpected active or control text in " + name)
            rows.append(row)
        return rows


def _index(rows, names, *, blank=False):
    keys = names.split()
    result = {}
    for row in rows:
        identity = tuple(row[k] for k in keys)
        require(blank or all(k.strip() for k in identity), "Empty identity for " + names)
        key = identity[0] if len(identity) == 1 else identity
        require(key not in result, "Duplicate identity for " + names)
        result[key] = row
    return result


def _count(text):
    require(re.fullmatch(r"0|[1-9][0-9]{0,15}", text) and int(text) <= _RANGE, "Invalid integer count")
    return int(text)


def _safe(k, *values):
    # This is an inequality check only. Never return or print a residual.
    require(all(v == 0 or v >= k for v in values), "Unsafe count or complement")


def _counts(r, names, k):
    values = tuple(_count(r[key]) for key in names.split())
    _safe(k, *values)
    return values


def _blank(row, names):
    require(all(not row[k] for k in names.split()), "Unexpected value in an unreleased column")


def _ratio(text, n, d, *, scale=1, tolerance="1e-11"):
    require(d > 0 and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]{1,3})?", text),
            "Invalid fraction")
    value = Decimal(text)
    require(0 <= value <= scale and abs(value - Decimal(n * scale) / d) <= Decimal(tolerance),
            "Fraction and released denominator disagree")


def _label(vocabulary, key, value):
    require(re.fullmatch(r"[\w%][\w .%/^:+-]{0,79}", value)
            and (vocabulary is None or value in vocabulary.get(key, ())), "Unexpected label in " + key)


def _contracts(data):
    m, old, new = (data[key] for key in ("public-manifest", "evidence-contract", "rebuild-contract"))
    require(m["schema_version"] == 1 and old["contract"] == "atlas-evidence-v1"
            and new["version"] == "atlas-return-v1", "Unsupported contract")
    require("bands" not in old, "A reviewed band policy adapter is required")
    require(all(isinstance(m[k], str) and m[k].strip() and old[k] == new[k] == m[k] for k in _RUN),
            "Mixed run or build")
    lineage = new["collection"]
    require(set(lineage) == {"run_id", "software_sha256", "configuration_sha256"}
            and set(old["collection"]) == {"software_sha256", "configuration_sha256"}, "Unexpected provenance keys")
    require(lineage["run_id"] == m["run_id"] and
            all(_HEX.fullmatch(lineage[k]) and lineage[k] == old["collection"][k]
                for k in ("software_sha256", "configuration_sha256"))
            and _HEX.fullmatch(old["configuration_sha256"]) and _HEX.fullmatch(old["renderer_sha256"]),
            "Inconsistent provenance")
    require(old["source_key"] == new["source_key"] == "source_name"
            and old["profile_key"] == new["field_key"] == ["source_name", "column_name"]
            and new["product_key"] == ["id", "descriptor", "group_value"]
            and old["operation_interpretation"]["identity"] == ["table_name", "dimension", "value_column"]
            and new["inventory"] == "collection-outcomes.csv", "Unexpected identity contract")
    for key, target in (("sources", "source-evidence"), ("fields", "field-evidence"),
                        ("relationships", "relationship-evidence"), ("registry", "registry_field_summaries"),
                        ("definition_review", "registry-definition-review"), ("operations", "measurement-operations")):
        require(old[key] == target + ".csv", "Unexpected evidence binding")
    k, bands = new["threshold"], new["numeric_people"]
    require(type(k) is type(bands) is type(old["minimum_cell_count"]) is type(old["minimum_numeric_people"]) is int
            and k >= 5 and bands >= max(20, k)
            and k == old["minimum_cell_count"] and bands == old["minimum_numeric_people"],
            "Invalid threshold")
    for key, name in (("historical_operations", "measurement-operations"), ("additional_checks", "collection-outcomes")):
        require(type(new[key]) is int and new[key] == len(data[name]) > 0, "Inventory mismatch")
    for name in SCHEMAS:
        if "run_id" in SCHEMAS[name]:
            for r in data[name]:
                require(all(m[key] == r[key] for key in _RUN) and r.get("contract", new["version"]) == new["version"],
                        "Unexpected row version in " + name)
    return k


def _dictionary(data, k):
    sources = _index(data["source-evidence"], "source_name")
    _index(sources.values(), "source_id")
    fields = _index(data["field-evidence"], "source_name column_name")
    sizes = Counter(src for src, _ in fields)
    resources = _index(data["resource-guide"], "id")
    unassigned = _index(data["unassigned-sources"], "source")
    assigned = {}
    for rid, resource in resources.items():
        for name in resource["sources"].split(" | "):
            require(name in sources and name not in assigned and name not in unassigned, "Ambiguous resource")
            assigned[name] = rid
    require(sources.keys() == assigned.keys() | unassigned.keys(), "Unaccounted source assignment")
    for name, row in sources.items():
        status, target = row["source_status"], row["alias_of"]
        require(row["assigned_resource_id"] == assigned.get(name, "")
                and (not row["resource_id"] or row["resource_id"] in resources), "Wrong resource binding")
        require(row["dictionary_version"] == "evidence-dictionary-v1"
                and (not row["date_column"] or (name, row["date_column"]) in fields), "Invalid source dictionary")
        require((status == "alias") == bool(target), "Inconsistent alias")
        if status in {"embedded", "manual_unavailable"}:
            require(row["count_rule"] == "no_independent_count" and not sizes[name], "Independent volume unavailable")
            _blank(row, "n_rows counted_rows n_cols")
            continue
        require(row["load_status"] == "ok" and sizes[name] == _count(row["n_cols"]), "Source size mismatch")
        n, counted = _counts(row, "n_rows counted_rows", k)
        if target:
            require(target in sources and not sources[target]["alias_of"] and counted == 0
                    and row["count_rule"] == "excluded_repeated_inventory"
                    and sources[target]["n_rows"] == row["n_rows"], "Invalid alias volume")
        else:
            require(status in {"profiled", "helper"} and counted == n
                    and row["count_rule"] == "stored_rows_once_per_inventory", "Invalid counted volume")
    common = set(SCHEMAS["source-evidence"].split()) & set(SCHEMAS["field-evidence"].split())
    common -= {"date_meaning", "provenance"}
    for (name, _), row in fields.items():
        require(name in sources and all(row[x] == sources[name][x] for x in common), "Field and source disagree")
        expected = ("schema_only", "no_field_profile") if row["alias_of"] else (
            "source_records", "stored_source_rows_including_repeats")
        require(row["permitted_join"] == "none_from_metadata_alone" and row["stored_unit_status"] == "unverified"
                and (row["measurement_basis"], row["denominator"]) == expected
                and not row["bound_display_unit"] and row["value_privacy_status"] in {"no_release_in_dictionary", "protected_field"},
                "Unsupported field permission")
        status = row["availability_privacy_status"]
        if status == "screened_counts":
            a, b = _counts(row, "n_available n_missing", k)
            require(not row["alias_of"] and a + b == _count(row["n_rows"]), "Field counts do not reconcile")
            for key, n in (("pct_available", a), ("pct_missing", b)):
                _ratio(row[key], n, a + b, scale=100)
        else:
            require(status in {"withheld_small_complementary_cells", "not_profiled"}, "Unknown recording status")
            _blank(row, "n_available n_missing pct_available pct_missing")
    return sources, fields, resources


def _support(n, p, repeat, k):
    require(p >= k and (repeat > 0 or n == p), "Invalid repeat support")
    _safe(k, n, p, repeat, p - repeat, n - p, n - p - repeat)


def _operations(data, k, sources, fields):
    populations = _index(data["source-populations"], "table_name")
    for src, row in populations.items():
        total, included, excluded, people, repeat = _counts(row, "records eligible excluded people repeated", k)
        route, scope = row["route"], row["denominator"]
        require(src in sources and total == included + excluded == _count(sources[src]["n_rows"])
                and scope == ("linked_only" if excluded else "whole_source")
                and (route == "direct" or (route == "indirect" and scope == "linked_only"))
                and sources[src]["key_status"] == f"{route}_{scope}_aggregate_counts_only",
                "Invalid population scope or volume")
        _support(included, people, repeat, k)

    operations = _index(data["measurement-operations"], "table_name dimension value_column", blank=True)
    for (src, dim, col), row in operations.items():
        require(src in sources and dim in {"year", "date_quality", "date_format", "region", "vital",
                                           "laboratory", "date_agreement"}
                and (not col or (src, col) in fields)
                and (not row["date_column"] or (src, row["date_column"]) in fields)
                and row["priority"] in {"P0", "P1", "P2", "standard"}
                and row["key_route"] in {"direct", "indirect", "none", "reference"}
                and row["denominator"] in {"whole_source", "linked_only", "unassessed", "records_only"}
                and row["status"] in {"published", "withheld_privacy", "incomplete_support", "no_usable_values",
                                      "unavailable", "failed", "budget_skipped", "inapplicable", "assessed", "completed"},
                "Invalid operation identity or status")
        if src in populations:
            pop = populations[src]
            require((pop["route"], pop["denominator"]) == (row["key_route"], row["denominator"]),
                    "Operation and population scopes disagree")
        if row["eligible_records"]:
            require(src in populations and all(row[x] == populations[src][y] for x, y in (
                ("eligible_records", "eligible"), ("excluded_records", "excluded"), ("distinct_people", "people"))),
                "Operation and population counts disagree")
            _ratio(row["coverage_pct"], int(populations[src]["eligible"]), int(populations[src]["records"]),
                   scale=100, tolerance="0.0005")
        else:
            _blank(row, "coverage_pct distinct_people excluded_records")
    return populations, operations


def _prior_margins(populations, prior, k):
    """Check separately approved comparable totals. Never return or log differences."""
    counts = ("eligible", "excluded", "people")
    require(isinstance(prior, dict) and populations.keys() <= prior.keys(),
            "Prior population review incomplete")
    for source, current in populations.items():
        old = prior[source]
        require(isinstance(old, dict) and old.keys() == {"route", "denominator", *counts}
                and all(old[key] == current[key] for key in ("route", "denominator")),
                "Incomparable prior population scope")
        require(all(type(old[key]) is int and 0 <= old[key] <= _RANGE for key in counts)
                and old["eligible"] >= old["people"] >= k
                and old["eligible"] + old["excluded"] <= _RANGE
                and (old["excluded"] == 0) == (old["denominator"] == "whole_source"),
                "Invalid prior population")
        for key in counts:
            _safe(k, old[key], abs(old[key] - int(current[key])))


_REGISTRY_NULL_ONLY = {"smallint", "integer", "bigint", "boolean"}
_REGISTRY_RECORDED = _REGISTRY_NULL_ONLY | {"text", "character", "character varying", "varchar", "char"}
# A floating NaN can survive SQL text conversion but count as missing to
# a streaming field profiler. It is still one scalar per stored record.
_REGISTRY_SCALAR = _REGISTRY_RECORDED | {"real", "numeric", "double precision"}


def _registry_policy(policy, data, fields, summaries):
    """Bind optional, independently reviewed primary SQL NULL semantics.

    The settings pin covers the review, including the exact producer and
    collection configuration. Neither a CSV checksum alone nor a form code
    proves that the parser has no extra missing tokens.
    """
    if policy is None:
        return frozenset()
    reason = "Invalid registry missingness policy"
    collection = data["rebuild-contract"]["collection"]
    hashes = {"software_sha256", "configuration_sha256"}
    require(type(policy) is dict and policy.keys() == {"version", "fields", *hashes}
            and policy["version"] == "registry-v2-sql-null-v1"
            and all(policy[name] == collection[name] for name in hashes)
            and type(policy["fields"]) is list and 0 < len(policy["fields"]) <= len(summaries), reason)
    reviewed = set()
    required = {"table_name", "source_column", "column_type", "policy_checksum"}
    forms = {(j["source"], j["field"]) for j in data["collection-outcomes"]
             if j["module"] == "repeated_form" and j["state"] == "complete" and j["screen"] == "screened"}
    for rule in policy["fields"]:
        require(type(rule) is dict and rule.keys() in (required, required | {"repeated_form_coding"})
                and all(type(value) is str for value in rule.values()), reason)
        key = rule["table_name"], rule["source_column"]
        require(key in fields and key in summaries and key not in reviewed, reason)
        # Optional independent assertion in the pinned profile, never a
        # CSV label or an assumption implied by SQL NULL equivalence.
        if "repeated_form_coding" in rule:
            require(rule["repeated_form_coding"] == "canonical-integer-v1" and key in forms
                    and rule["column_type"] in {"smallint", "integer", "bigint"}, reason)
        field, summary = fields[key], summaries[key]
        require(field["column_type"] == rule["column_type"] in _REGISTRY_NULL_ONLY
                and field["profile_mode"] == "summary" and field["record_scope"] == "source_rows"
                and field["availability_privacy_status"] == "screened_counts"
                and summary["kind"] == "categorical" and summary["policy_version"] == "registry-summary-v2"
                and summary["summary_method"] == "complete_reviewed_recorded_codes"
                and summary["policy_checksum"] == rule["policy_checksum"] and _HEX.fullmatch(rule["policy_checksum"])
                and summary["denominator_n"], reason)
        reviewed.add(key)
    return frozenset(reviewed)


class RegistryResult(NamedTuple):
    status: str
    risk: bool


def registry_support(summary, field, population, policy) -> str:
    """Compatibility status only. The package decision also consumes risk."""
    return _registry_result(summary, field, population, policy, 1).status


def _registry_result(summary, field, population, policy, k) -> RegistryResult:
    """Check released margins of a validated v2 scalar and direct v1 population.

    The v2 CSV has no row-level run identity. Its binding to this snapshot
    requires the verified archive, manifest, contracts and exact field key.
    Pass only the reviewed keys from _registry_policy or None. Unresolved
    means at least one comparison lacks proof, even if another bound ran.
    """
    risk = False
    if summary["summary_status"] in {"withheld_privacy", "needs_unit_evidence", "field_absent"}:
        return RegistryResult("not_released", risk)
    key = summary["table_name"], summary["source_column"]
    if not (field and population and key == (field["source_name"], field["column_name"])
            and summary["contract_version"] == "registry-summary-v2" and summary["collection_status"] == "complete"
            and summary["count_basis"] == "distinct_people_one_unambiguous_value_per_field"
            and population["contract"] == "atlas-return-v1" and population["table_name"] == key[0]
            and all(field[k] and field[k] == population[k] for k in _RUN)
            and population["route"] == "direct" and population["denominator"] == "whole_source"
            and field["key_status"] == "direct_whole_source_aggregate_counts_only"
            and not field["alias_of"] and field["record_scope"] in {"", "source_rows"}
            and field["measurement_basis"] == "source_records"
            and field["denominator"] == "stored_source_rows_including_repeats"
            and field["n_rows"] == population["records"] == population["eligible"]
            and population["excluded"] == "0"):
        return RegistryResult("unresolved", risk)
    require(summary["denominator_n"] == population["people"], "Registry denominator mismatch")
    kind = field["column_type"].lower()
    if kind not in _REGISTRY_SCALAR:
        return RegistryResult("unresolved", risk)
    # Conflicting means more than one distinct nonmissing canonical token
    # for the same key. No field availability count is needed for this test.
    conflict = _count(summary["n_conflicting"])
    repeated = _count(population["repeated"])
    require(conflict <= repeated, "Insufficient repeated people for registry conflicts")
    floor = max(k, _count(summary["minimum_cell_count"]))
    risk = 0 < repeated - conflict < floor
    if field["availability_privacy_status"] != "screened_counts":
        return RegistryResult("not_released", risk)
    if kind not in _REGISTRY_RECORDED:
        return RegistryResult("unresolved", risk)
    nonmissing = _count(summary["n_valid"]) + _count(summary["n_unrecognised"]) + conflict
    available = _count(field["n_available"])
    require(nonmissing + conflict <= available, "Insufficient available field records for registry values")
    if not policy or key not in policy:
        return RegistryResult("unresolved", risk)
    # Under identical predicates, each missing person needs a missing row.
    # Each repeater beyond the nonmissing population needs a second one.
    # If all people are missing, no available row has a possible owner.
    missing_people = _count(summary["n_missing"])
    missing_rows = _count(field["n_missing"])
    require(missing_rows >= missing_people and missing_rows + nonmissing >= missing_people + repeated
            and (nonmissing > 0 or available == 0),
            "Insufficient missing field records for registry values")
    outcome = assess_support(people=_count(population["people"]), records=_count(population["records"]),
                             repeated=repeated, valid=_count(summary["n_valid"]),
                             unknown=_count(summary["n_unrecognised"]), missing=missing_people,
                             conflicts=conflict, available=available, k=floor)
    require(outcome != "invalid", "Impossible registry row support")
    return RegistryResult("validated", risk or outcome == "hold")


def _registry(data, k, fields, populations, vocabulary, missing_policy=None, *, flags=None):
    keys = "table_name source_column"
    summaries = _index(data["registry_field_summaries"], keys)
    definitions = _index(data["registry-definition-review"], keys)
    documents = _index(data["registry-definition-sources"], "id")
    require(summaries.keys() == definitions.keys(), "Definition coverage mismatch")
    require({key for key, r in fields.items() if r["registry_summary_status"]} == summaries.keys() & fields.keys(),
            "Registry field coverage mismatch")
    policy = _registry_policy(missing_policy, data, fields, summaries)
    # The producer binds a single registry policy file to all v2 rows.
    require(len({s["policy_checksum"] for s in summaries.values()}) <= 1, "Invalid registry contract")
    for key, row in summaries.items():
        review, state = definitions[key], row["summary_status"]
        require(review["source_id"] in documents and all(row[t] == review[t] for t in ("topic", "label", "phase"))
                and row["contract_version"] == "registry-summary-v2" and _count(row["minimum_cell_count"]) >= k
                and row["count_basis"] == "distinct_people_one_unambiguous_value_per_field"
                and row["policy_version"] == "registry-summary-v2" and _HEX.fullmatch(row["policy_checksum"])
                and row["mapping_status"] in {"local_reviewed_recognition","recorded_codes_meaning_unverified"}
                and (key not in fields or fields[key]["registry_mapping_status"] == row["mapping_status"])
                and ((row["kind"] == "categorical" and state != "needs_unit_evidence"
                      and row["summary_method"] == "complete_reviewed_recorded_codes")
                     or (row["kind"] == "numeric" and state != "published"
                         and row["summary_method"] == "fixed_bands_midpoint_mean_nearest_rank_intervals"))
                and row["unit_status"] == "unverified",
                "Invalid registry contract")
        _blank(row, "unit_code unit_evidence_id unit_evidence_checksum numeric_policy_id numeric_policy_checksum "
                    "band_level approximate_mean p25_band median_band p75_band iqr_lower iqr_upper modal_band "
                    "unit_binding_checksum")
        require(_json(row["numeric_groups_json"]) == [], "Unverified measurement bands")
        absent = state == "field_absent"
        require(absent == (key not in fields) == (row["collection_status"] == "field_absent")
                and absent == (review["definition_status"] == "exact_identity_unresolved"),
                "Incorrect absent-field binding")
        if not absent:
            field = fields[key]
            person_basis = ("distinct_assessed_people_valid_missing_unrecognised_conflicting" if row["denominator_n"]
                            else "person_denominator_not_released")
            distribution = ("n_valid_people_with_one_unambiguous_recognised_value" if state == "published"
                            else "distribution_not_released")
            require(row["collection_status"] == "complete" and field["registry_summary_status"] == state
                    and field["registry_denominator"] == person_basis and field["distribution_denominator"] == distribution
                    and field["release_status"] == row["publication_status"]
                    and field["reference_id"] == review["source_id"] and field["reference_locator"] == review["locator"]
                    and field["definition_status"] == review["definition_status"], "Registry and field summary disagree")

        categories = _json(row["category_counts_json"])
        status_map = {
            "published": ("usable_values", "published"),
            "withheld_privacy": ("unknown", "withheld_privacy"),
            "needs_unit_evidence": ("unknown", "needs_unit_evidence"),
            "field_absent": ("unknown", "not_applicable"),
            "all_missing": ("all_missing", "not_applicable"),
            "all_unrecognised": ("all_unrecognised", "needs_mapping"),
            "no_usable_values": ("no_usable_values", "not_applicable"),
        }
        require(isinstance(categories, list) and (state == "published") == bool(categories)
                and status_map.get(state) == (row["data_status"], row["publication_status"]), "Unreleased category")
        counts = "denominator_n n_valid n_missing n_unrecognised n_conflicting"
        if state in {"withheld_privacy", "needs_unit_evidence", "field_absent"}:
            _blank(row, counts)
            continue
        require(state in {"published", "no_usable_values", "all_missing", "all_unrecognised"}, "Unknown registry outcome")
        total, valid, missing, unrecognised, conflict = _counts(row, counts, _count(row["minimum_cell_count"]))
        require(total == valid + missing + unrecognised + conflict and total >= k
                and (state != "all_missing" or missing == total)
                and (state != "all_unrecognised" or unrecognised == total), "Registry denominator mismatch")
        # Match the producer's mutually exclusive completed states. All
        # conflicting needs a separately supported adapter, never a mixed label.
        expected = ("published" if valid else "all_missing" if missing == total
                    else "all_unrecognised" if unrecognised == total
                    else "all_conflicting" if conflict == total else "no_usable_values")
        require(expected == state, "Inconsistent registry state")
        codes = set()
        number = 0
        for item in categories:
            require(row["kind"] == "categorical" and isinstance(item, dict) and item.keys() == {"code", "n"}
                    and item["code"] not in codes and type(item["n"]) is int
                    and _count(row["minimum_cell_count"]) <= item["n"] <= _RANGE, "Unsafe registry category")
            _label(vocabulary, "category", item["code"])
            codes.add(item["code"])
            number += item["n"]
        require(number == valid, "Invalid registry distribution denominator")
        support = _registry_result(row, field, populations.get(key[0]), policy, k)
        if support.risk and flags is not None:
            flags.add("hold")
        require(key not in policy or support.status == "validated", "Invalid registry missingness policy")
    return summaries


_RESULT = {"parsed", "missing", "invalid", "decimal_comma_candidate", "qualified", "compound_candidate", "qualitative"}
_YEAR = {"missing", "unrecognised", "invalid", "sentinel", "outside_display_range", "outside_range", "sentinel_candidate"}
_LABELS = {
    "availability": _RESULT | {"availability", "recorded", "numeric"},
    "bmi": _RESULT,
    "micro_result": _RESULT,
    "future": {"invalid", "missing", "on_or_before_run", "future_candidate"},
    "specimen": {"missing", "requisition_present", "single_requisition_candidate", "repeat_requisition_candidate"},
    "pathology": {"missing", "unrecognised", "T", "M", "P", "F", "E", "S"},
    "microbiology": {"missing", "unrecognised", "npu_format", "other_coded"},
    "contacts": {"missing", "unrecognised", "numeric_code", "letter_code"},
    "repeated_form": {"missing", "unrecognised", "zero", "one", "two_to_four", "five_plus"},
}
_PATTERNS = {
    "procedure": "[A-Z]",
    "orders": "[ABCDGHJLMNPRSV][0-9]{2}",
    "administration": "[ABCDGHJLMNPRSV][0-9]{2}",
    "diagnosis": "[A-Z][0-9]{2}(?:[|][0-9]{4})?",
}
_UNRELEASED = {"decimal_shadow", "duration", "age", "age_recorded"}


def _group(module, value, vocabulary):
    if module in {"annual", "candidate_year"}:
        require(value in _YEAR or re.fullmatch("[0-9]{4}", value), "Unknown year group")
    elif module in {"encoding", "material"}:
        _label(vocabulary, "specimen" if module == "material" else "encoding", value)
    elif module in _PATTERNS:
        require(value in {"missing", "unrecognised"} or re.fullmatch(_PATTERNS[module], value), "Unexpected code class")
    else:
        require(value in _LABELS.get(module, ()), "Unexpected product label")


def _checks(data, sources, fields, operations, populations, registry):
    checks = _index(data["collection-outcomes"], "id")
    _index(checks.values(), "source field module")
    binding = {(src, col) for src, dim, col in operations if dim in {"vital", "laboratory"}}
    encoding, availability = set(), set()
    reviews = _index(data["registry-definition-review"], "table_name source_column")
    for row in checks.values():
        src, field, module = row["source"], row["field"], row["module"]
        state, screen, scope = row["state"], row["screen"], row["denominator"]
        key = src, field
        require(src in sources and (key in fields) == (state != "field_absent")
                and scope in {"whole_source", "linked_only"}
                and (src not in populations or scope == populations[src]["denominator"]),
                "Check has no valid field or scope")
        require((state == "complete" and screen in _RELEASED | {"withheld", "requires_band_review",
                                                              "withheld_sibling", "private_comparison"})
                or (state in {"field_absent", "timeout", "failed", "budget_skipped", "source_unavailable",
                              "binding_unavailable", "no_support", "combined_capacity", "category_overflow",
                              "empty_source", "construction_failed", "query_failed", "unavailable"}
                    and screen == "unavailable"),
                "Inconsistent assessment and release")
        require(row["comparison"] in {"unchanged", "changed_check_registry_outcome", "additional",
                                       "absent_or_unavailable"}, "Unrecognised comparison")
        require(screen not in _RELEASED or src in populations, "Released check requires a population")
        require(screen not in {"withheld_sibling", "partial"} or module == "availability", "Unexpected partial release")
        require(module == "decimal_shadow" or screen != "private_comparison", "Unexpected private comparison")
        require(module in _UNRELEASED or screen != "requires_band_review", "Unexpected band review")
        expected = "descriptive_shape_only"
        unit = "unverified" if module in {"bmi", "micro_result", "availability"} else "not_applicable"
        if module == "encoding":
            encoding.add(key)
            require(key in registry and row["review"] == reviews[key]["definition_status"]
                    and (row["comparison"] != "unchanged" or row["previous"] == registry[key]["summary_status"]),
                    "Registry comparison mismatch")
            expected = "finite_encoding_only"
            if registry[key]["kind"] == "numeric":
                unit = "requires_source_evidence"
        elif module == "availability":
            availability.add(key)
            expected = "syntactic_result_check"
        elif module in {"annual", "candidate_year", "future"}:
            expected = "descriptive_date_only"
            if module != "future":
                require(field == sources[src]["date_column"], "Wrong source date field")
        elif module == "decimal_shadow":
            expected = "diagnostic_no_key_change"
            require(screen in {"private_comparison", "unavailable"}, "Private comparison released")
        elif module in _UNRELEASED:
            require(screen in {"requires_band_review", "unavailable", "withheld"}, "Band policy required")
        else:
            require(module in _LABELS or module in _PATTERNS or module == "material", "Unrecognised check")
        if module != "encoding":
            review = {"availability": "units_unverified", "annual": "timing_unconfirmed"}.get(module, "diagnostic_only")
            require(row["review"] == review and row["previous"] in {"additional", "existing", "withheld"},
                    "Unexpected check review state")
        require(row["basis"] == expected and row["unit_decision"] == unit, "Unsupported basis or unit decision")
    require(encoding == registry.keys() and availability == binding, "Incomplete field assessment coverage")
    return checks


def _two_sizes(a, b, total):
    """Can nonnegative multiples of a and b add to total?"""
    common = gcd(a, b)
    if total % common:
        return False
    # The least nonnegative solution of b*y == total (mod a)
    # is enough. Larger ones can only consume more of the total.
    m = a // common
    return m == 1 or (total // common * pow(b // common, -1, m)) % m * b <= total


def _open_band_supported(people, extra, k):
    """Test support for each occupied frequency, without a maximum visit cap.

    A group of size a contributes a nonnegative multiple of a extra visits.
    Equal frequencies can merge. Work never scales with the record count.
    Return None on an unresolved large-threshold case to require review.
    """
    if people < k or extra < 0:
        return False
    whole, rest = divmod(extra, people)
    if not rest or k <= rest <= people - k:
        return True  # Uniform or two adjacent frequencies.
    if people < 2*k or extra // (whole + 1) < k:
        return False  # A nonempty above-average group cannot reach k.
    if people >= 4*k:
        # The remaining cases are within k of a positive multiple of
        # people. Three consecutive levels with at least k at each can
        # span every integer within people - 3*k of that multiple.
        return True
    if k > 32:
        return None
    # Here at most three distinct frequencies fit. Try all unordered
    # group sizes within the fixed bound. For sizes a,b,c we only need
    # the residues of the coefficient of c modulo a/gcd(a,c), because
    # a whole period adds a multiple of a.
    for a in range(k, people // 2 + 1):
        if _two_sizes(a, people - a, extra):
            return True
        for b in range(a, (people - a) // 2 + 1):
            c = people - a - b
            period = a // gcd(a, c)
            if any(_two_sizes(a, b, extra - i*c) for i in range(min(period, extra // c + 1))):
                return True
    return False


def _frequency_risk(row, k):
    """Check support feasibility using only the two published margins.

    A bounded band has three possible visit classes. For a fixed set of
    nonempty classes reserve k people in each. The remaining records must
    lie between the endpoints, with even spacing for the two outer
    classes alone. Test all seven supports in constant time and return
    only a decision. A feasible support never proves actual safety.
    """
    n, p = int(row["record_count"]), int(row["person_count"])
    band = row["group_value"]
    if band == "2_to_4":
        for visits in ((2,), (3,), (4,), (2, 3), (3, 4), (2, 4), (2, 3, 4)):
            free = p - k * len(visits)
            rest = n - k * sum(visits)
            if free >= 0 and visits[0] * free <= rest <= visits[-1] * free:
                if visits != (2, 4) or rest % 2 == 0:
                    return False
        return True
    if band == "5_plus":
        return _open_band_supported(p, n - 5*p, k) is not True
    return False


class _Assessment(NamedTuple):
    feasible: bool
    disclosure_risk: bool
    unresolved: bool


class RegistryReview(NamedTuple):
    """Private, immutable provenance. Never a source of approval or a table."""
    policy: str
    evidence: str
    archive: str
    profiles: tuple


def _registry_digest(data):
    # Releasing another product from a mutated dictionary can also clear
    # a joint hold, so the proof covers all tables and both contracts.
    names = data.keys()
    return sha256(encode({name: sha256(encode(data[name]).encode()).hexdigest()
                          for name in names}).encode()).hexdigest()


class _ValidatedTables(dict):
    # Keep proof out of table iteration and serialization. A plain dictionary
    # cannot be used to mint a new decision in place of validated evidence.
    __slots__ = ("_review",)

    @property
    def registry_review(self):
        return self._review

    def __setattr__(self, name, value):
        if name != "_review" or hasattr(self, "_review"):
            raise AttributeError("Read-only registry binding")
        super().__setattr__(name, value)


def _assessment(data, *, registry_review=None):
    """Only combine records from the same verified v1 operation and owner.

    A result channel in this producer contract assigns one descriptor per
    eligible record. The trusted caller must verify that producer identity
    before accepting v1. A distinct or multi-valued producer needs a new
    adapter. Absence of coverage never means a zero population.
    """
    k = int(data["rebuild-contract"]["threshold"])
    jobs = {row["id"]: row for row in data["collection-outcomes"]}
    populations = {row["table_name"]: row for row in data["source-populations"]}
    products = defaultdict(dict)
    for row in data["aggregate-products"]:
        products[row["id"], row["descriptor"]][row["group_value"]] = row
    channels = defaultdict(list)
    for operation in data["measurement-operations"]:
        if operation["dimension"] in {"laboratory", "vital"}:
            channels[operation["table_name"], operation["value_column"]].append(operation)
    flags = set()
    proof = data.registry_review if type(data) is _ValidatedTables else None
    require(registry_review is None or registry_review == proof, "Registry review binding mismatch")
    if proof is None:
        flags.add("uncertain")
    # Always replay contradictions, including after a caller mutates rows.
    policy = json.loads(proof.policy) if proof else None
    fields = _index(data["field-evidence"], "source_name column_name")
    registry = _registry(data, k, fields, _index(data["source-populations"], "table_name"),
                         None, policy, flags=flags)
    rules = {(r["table_name"], r["source_column"]): r for r in policy["fields"]} if policy else {}
    if proof and proof.evidence != _registry_digest(data):
        # Preserve the more specific diagnostic for a contradictory
        # operation or pair. No other change can silently clear a hold.
        sources, fields, resources = _dictionary(data, k)
        _coverage(data, k, sources, fields)
        coverage_receipts(data)
        _pairs(data, k, resources, _index(data["source-populations"], "table_name"))
        raise ValueError("Stale registry evidence")
    if "unresolved" in coverage_availability(data).values() or (
            data.get("field-evidence") and "unresolved" in recording_bounds(data).values()):
        flags.add("uncertain")
    # Both kinds of margins checked by _support count distinct people
    # and repeaters within their own released record population. Reserve
    # one row per person and a second per repeater. This does not depend
    # on field availability, a visible registry summary or a NULL policy.
    for pop in populations.values():
        repeated = int(pop["repeated"])
        if forced_small_tail(int(pop["eligible"]) - int(pop["people"]) - repeated, repeated, k):
            flags.add("hold")
    for row in data["aggregate-products"]:
        if jobs[row["id"]]["module"] != "encoding":
            repeated = int(row["repeated"])
            if forced_small_tail(int(row["record_count"]) - int(row["person_count"]) - repeated, repeated, k):
                flags.add("hold")
    breakdowns = defaultdict(list)
    for row in data["test-coverage"]:
        if row["metric"] in {"year", "scope"}:
            breakdowns[row["table_name"], row["value_column"], row["descriptor"]].append(row)
        elif row["metric"] == "frequency" and _frequency_risk(row, k):
            flags.add("hold")

    def margin(row):
        return (int(row["record_count"]), int(row["person_count"]),
                int(row["repeated"]) if "repeated" in row else None)

    def partition(parent, rows):
        if rows:
            flags.add(_joint_assessment(parent, (margin(row) for row in rows), k))

    def repeaters(parent, rows):
        if any(parent[2] - k < int(row["repeated"]) < parent[2] for row in rows):
            flags.add("hold")

    siblings = defaultdict(list)
    for (job_id, descriptor), groups in products.items():
        job = jobs[job_id]
        if job["module"] == "encoding":
            continue
        key = job["source"], job["field"]
        pop = populations[job["source"]]
        source = tuple(int(pop[x]) for x in ("eligible", "people", "repeated"))
        repeaters(source, groups.values())
        if job["module"] != "availability":
            partition(source, groups.values())
            # _registry validated these exact direct whole-source keys.
            # _products proved a complete, single-valued record partition.
            # Date parsers and descriptor subsets do not qualify.
            if (key in rules and job["module"] in _RECORD_PARTITIONS - {"annual", "candidate_year", "future"}
                    and job["screen"] == "screened" and recording_comparable(fields[key], job, pop)):
                summary = registry[key]
                crosswalk = job["module"] == "repeated_form" and "repeated_form_coding" in rules[key]
                flags.add(assess_registry_partition(
                    source, {g: margin(row) for g, row in groups.items()},
                    entirely_missing=_count(summary["n_missing"]), k=k,
                    registry_floor=_count(summary["minimum_cell_count"]),
                    categories=_json(summary["category_counts_json"]) if crosswalk else None))
            continue

        owner = margin(groups["availability"])
        # If all source repeaters already repeat in this descriptor, every
        # person absent from it contributes exactly one residual record.
        # A small positive surplus forces a small set to span both scopes.
        if owner[2] == source[2] and 0 < source[0] - owner[0] - (source[1] - owner[1]) < k:
            flags.add("hold")
        siblings[job_id, key, pop["route"], pop["denominator"], source].append(owner)
        partition(owner, breakdowns.get((*key, descriptor)))
        repeaters(owner, groups.values())
        partition(owner, [groups[g] for g in ("recorded", "missing") if g in groups])
        if "parsed" in groups:
            syntax = [row for g, row in groups.items() if g in _RESULT]
            recorded = [row for row in syntax if row["group_value"] != "missing"]
            partition(owner, syntax)
            partition(margin(groups["recorded"]), recorded)
            repeaters(margin(groups["recorded"]), recorded)

    for (job_id, key, route, denominator, source), parts in siblings.items():
        if len(parts) < 2:
            continue
        ops = channels[key]
        job = jobs[job_id]
        if (len(ops) != 1 or job["basis"] != "syntactic_result_check" or
                job["denominator"] != denominator or ops[0]["key_route"] != route or
                ops[0]["denominator"] != denominator or
                data["rebuild-contract"]["version"] != "atlas-return-v1"):
            flags.add("uncertain")
            continue
        flags.add(_joint_assessment(source, parts, k))
    return _Assessment("invalid" not in flags, "hold" in flags, "uncertain" in flags)


def disclosure_review_required(data, *, registry_review=None):
    """An impossibility blocks even review output. Uncertainty requires a hold."""
    assessment = _assessment(data, registry_review=registry_review)
    require(assessment.feasible, "Impossible joint population support")
    return assessment.disclosure_risk or assessment.unresolved


def _partition_support(owner, parts, reason):
    """Necessary bounds for disjoint record groups whose people may overlap.

    Each part gives distinct people and lower and upper bounds on repeaters
    within the part. Only repeaters can contribute extra group memberships.
    A repeater must occur within a part more than once or in multiple parts.
    Never expose any intermediate quantity as a count or denominator.
    """
    people, repeated = int(owner["person_count"]), int(owner["repeated"])
    sizes, lower, upper = zip(*parts)
    memberships = sum(sizes)
    require(max(sizes) <= people <= memberships <= people + (len(sizes) - 1) * repeated
            and max(lower) <= repeated <= sum(upper) + memberships - people, reason)


def _nested_support(owner, rows):
    parts = [(int(r["person_count"]), int(r["repeated"]), int(r["repeated"])) for r in rows]
    _partition_support(owner, parts, "Impossible nested person or repeat support")
    # A repeater present in several parts may contribute to several
    # within-part counts. Each duplication consumes another membership.
    require(sum(p - r for p, r, _ in parts) >= int(owner["person_count"]) - int(owner["repeated"]),
            "Impossible nested person or repeat support")


def _nested(rows, k):
    require("availability" in rows, "Missing descriptor owner")
    owner = rows["availability"]
    n, p = int(owner["record_count"]), int(owner["person_count"])
    for row in rows.values():
        _safe(k, n - int(row["record_count"]), p - int(row["person_count"]))
        if row["record_count"] == owner["record_count"]:
            require(all(row[key] == owner[key] for key in ("person_count", "repeated")),
                    "Identical record sets disagree on person support")
        require(owner["terminology"] == row["terminology"] and owner["local_group"] == row["local_group"],
                "Inconsistent descriptor labels")
    if len(rows) == 1:
        return
    require("recorded" in rows, "Missing recording sibling")
    recorded = rows["recorded"]
    require(int(recorded["record_count"]) + int(rows.get("missing", {}).get("record_count", 0)) == n,
            "Incomplete recording partition")
    _nested_support(owner, [rows[key] for key in ("recorded", "missing") if key in rows])
    if set(rows) <= {"availability", "recorded", "missing"}:
        return
    require("numeric" in rows and "parsed" in rows, "Incomplete syntax partition")
    require(sum(int(row["record_count"]) for key, row in rows.items() if key in _RESULT) == n,
            "Syntax partition mismatch")
    syntax = {key: row for key, row in rows.items() if key in _RESULT}
    _nested_support(owner, syntax.values())
    _nested_support(recorded, [row for key, row in syntax.items() if key != "missing"])
    for x in ("record_count", "person_count", "repeated"):
        require(rows["numeric"][x] == rows["parsed"][x], "Parsed and numeric counts disagree")
    for x in ("record_count", "person_count"):
        _safe(k, int(recorded[x]) - int(rows["numeric"][x]))


def _products(data, k, checks, populations, registry, operations, vocabulary):
    products = _index(data["aggregate-products"], "id descriptor group_value")
    require({i for i, _, _ in products} == {i for i, row in checks.items() if row["screen"] in _RELEASED},
            "Product inventory and release decisions disagree")
    reference = _index(data["npu_display_dictionary"], "code")
    _index(data["npu_dictionary_summary"], "metric")
    labs = {(src, col) for src, dim, col in operations if dim == "laboratory"}
    grouped = defaultdict(dict)
    for (i, label, value), row in products.items():
        check = checks[i]
        module, src, field = check["module"], check["source"], check["field"]
        pop = populations[src]
        require(row["scope"] == check["denominator"] and row["unit_status"] == "no_unit_inference",
                "Product scope or unit mismatch")
        _group(module, value, vocabulary)
        grouped[i, label][value] = row
        if module == "availability" and (src, field) in labs:
            require(label in reference and row["terminology"] == "matched"
                    and row["local_group"] in {"matched", "outside_local_group"}, "Missing test reference")
        else:
            require(row["terminology"] == row["local_group"] == "not_applicable", "Unexpected terminology")
            if module == "availability":
                _label(vocabulary, "descriptor", label)
            else:
                require(label == "all", "Unexpected descriptor")
        people = _count(row["person_count"])
        require(k <= people <= int(pop["people"]), "Invalid person count")
        if module == "encoding":
            require(row["basis"] == "distinct_people_encoding_only", "Invalid encoding denominator")
            _blank(row, "record_count repeated share_of_eligible")
            continue
        basis = "candidate_year_only" if module == "candidate_year" else "source_records_and_distinct_people"
        require(row["basis"] == basis, "Invalid product basis")
        n, eligible = _count(row["record_count"]), int(pop["eligible"])
        _support(n, people, _count(row["repeated"]), k)
        if module == "availability" and value == "availability":
            # _checks has bound this result channel to the exact source
            # denominator. Adding records cannot lose existing repeaters,
            # and each new person or newly repeating person costs a record.
            require(int(row["repeated"]) <= int(pop["repeated"]) and
                    n + int(pop["people"]) + int(pop["repeated"]) <=
                    eligible + people + int(row["repeated"]), "Impossible source repeat support")
        _safe(k, eligible - n, int(pop["people"]) - people)
        _ratio(row["share_of_eligible"], n, eligible, tolerance="0.0000005")

    owners, released_records = {}, Counter()
    seen = set()
    for (i, descriptor), rows in grouped.items():
        check = checks[i]
        module, src, field = check["module"], check["source"], check["field"]
        pop = populations[src]
        if module == "encoding":
            summary = registry[src, field]
            require(summary["summary_status"] == "no_usable_values"
                    and summary["denominator_n"] == pop["people"]
                    and sum(int(r["person_count"]) for r in rows.values()) == int(pop["people"])
                    and rows.get("missing", {}).get("person_count", "0") == summary["n_missing"]
                    and sum(int(r["person_count"]) for v, r in rows.items() if v != "missing") ==
                    int(summary["n_unrecognised"]), "Encoding partition mismatch")
        elif module == "availability":
            require((src, descriptor) not in seen, "Multiple representations for one descriptor")
            seen.add((src, descriptor))
            _nested(rows, k)
            owners[src, field, descriptor] = rows
            released_records[src, field] += int(rows["availability"]["record_count"])
        else:
            require(sum(int(r["record_count"]) for r in rows.values()) == int(pop["eligible"]),
                    "Incomplete record partition")
            _nested_support({"person_count": pop["people"], "repeated": pop["repeated"]}, rows.values())
            if module in {"annual", "candidate_year"}:
                require(any(re.fullmatch("[0-9]{4}", value) for value in rows), "No released year")
    for (src, _), n in released_records.items():
        _safe(k, int(populations[src]["eligible"]) - n)
    return owners


def _facets(data, k, owners, vocabulary):
    tests = _index(data["test-coverage"], "table_name value_column descriptor specimen result_type "
                   "observed_unit test_name metric group_value")
    groups = defaultdict(list)
    for key, row in tests.items():
        parent = key[:3]
        require(parent in owners, "Test breakdown without an owner")
        owner = owners[parent]["availability"]
        require(owner["scope"] == "whole_source" and row["terminology_status"] == owner["terminology"]
                and row["local_group_status"] == owner["local_group"], "Wrong test scope")
        for column in ("specimen", "result_type", "observed_unit", "test_name"):
            _label(vocabulary, column, row[column])
        expected = "unresolved" if row["observed_unit"] in _UNKNOWN else "observed_unverified"
        require(row["unit_status"] == expected, "Unsupported observed unit decision")
        metric, value = key[-2:]
        n, p = _counts(row, "record_count person_count", k)
        require(n >= p >= k and p <= int(owner["person_count"]), "Unsafe breakdown size")
        # A distinct person without this subset is identifiable as a
        # complement even when people recur in several years.
        _safe(k, n - p, int(owner["record_count"]) - n, int(owner["person_count"]) - p)
        if metric == "frequency":
            require((value == "1" and n == p) or (value == "2_to_4" and 2*p <= n <= 4*p)
                    or (value == "5_plus" and n >= 5*p), "Unexpected frequency group")
        elif metric == "year":
            _group("annual", value, vocabulary)
        else:
            require(metric == "scope" and value == "observed_category", "Unexpected breakdown metric")
        groups[parent].append((key[3:7], metric, value, n, p))
    for parent, items in groups.items():
        scopes = {s for s, *_ in items}
        metric = items[0][1]
        rows = owners[parent]
        owner = rows["availability"]
        people, repeated = int(owner["person_count"]), int(owner["repeated"])
        require(all(m == metric for _, m, _, _, _ in items)
                and sum(n for _, _, _, n, _ in items) == int(owner["record_count"]), "Test partition mismatch")
        if metric != "scope":
            require(len(scopes) == 1, "Multiple scopes in a single test partition")
        if metric == "frequency":
            # These groups partition people within one exact observed scope.
            buckets = {value: p for _, _, value, _, p in items}
            require(buckets.get("1", 0) == people - repeated
                    and buckets.get("2_to_4", 0) + buckets.get("5_plus", 0) == repeated,
                    "Frequency partition disagrees with repeat support")
        else:
            if metric == "scope":
                # Producer reconciliation, never use as a cross-scope denominator.
                require(sum(p for *_, p in items) == people, "Person partition mismatch")
            # Each within-group repeater needs at least one additional record.
            bounds = [(p, int(n > p), min(p, n - p)) for *_, n, p in items]
            _partition_support(owner, bounds, "Impossible annual person coverage" if metric == "year"
                               else "Impossible scope repeat support")
        if metric != "scope" or len(scopes) > 1:
            require(all(r["record_count"] == owner["record_count"] for r in rows.values()),
                    "Overlapping nested partitions")


PAIR_UNASSESSED = {
    "requires_bridge", "needs_review", "withheld_privacy", "not_collected", "unavailable",
    "failed", "empty_source", "source_unavailable", "binding_mismatch", "incomplete_keys",
    "query_failed", "budget_skipped", "invalid_evidence",
}
PAIR_MATCHED = {"one_to_one", "one_to_many", "many_to_one", "many_to_many", "mixed_direction"}
PAIR_USE = {
    "requires_bridge": "blocked_missing_bridge",
    # This shared v1 wording is descriptive. It cannot upgrade a route.
    "needs_review": "reviewed_aggregate_check_only",
    "reviewed_same_database": "reviewed_aggregate_check_only",
}


def _pair_permissions(original, evidence, row):
    """Bind the permission to the same registered direction and terminal result."""
    route = original["route_status"]
    require(all(evidence[x] == v for x, v in original.items())
            and evidence["person_join_authorized"] == "FALSE"
            and row["study_join_authorised"] == "FALSE"
            and (row["pair"], row["left"], row["right"]) ==
                (original["id"], original["left"], original["right"]),
            "Inconsistent relationship evidence")
    require(route in PAIR_USE and evidence["permitted_use"] == PAIR_USE[route],
            "Unsupported relationship use")
    require(route == "reviewed_same_database" or route == row["status"],
            "Unsupported relationship route")


def _pair_patterns():
    """All possible zero/positive supports, independent of any actual return."""
    patterns = defaultdict(list)
    for mask in range(256):
        # R relationship_cells order. The absent/absent cell is always empty.
        l1, lr, r1, rr, single, left, right, both = (bool(mask & (1 << i)) for i in range(8))
        if both:
            label = "many_to_many"
        elif left and right:
            label = "mixed_direction"
        elif left or right:
            label = "many_to_one" if left else "one_to_many"
        else:
            label = "one_to_one" if single else "no_matches"
        # Each axis has three states: one visit, repeated visits, absent.
        cells = ((single, right, l1), (left, both, lr), (r1, rr, False))
        # For each subset of rows, mark all reachable columns.
        a, b, c = (sum(1 << j for j, hit in enumerate(row) if hit) for row in cells)
        neighbors = (0, a, b, a | b, c, a | c, b | c, a | b | c)
        patterns[label].append((tuple(map(sum, cells)), tuple(map(sum, zip(*cells))), neighbors))
    return dict(patterns)


_PAIR_PATTERNS = _pair_patterns()


class _PairSide(NamedTuple):
    people: int
    min_repeat: int
    max_repeat: int


def _pair_cuts(side, absent, positive, k, *, minimum):
    """Residual capacities of all eight subsets on one axis, after reserving k."""
    one, repeat, missing = positive
    present = side.people - k * (one + repeat)
    absent -= k * missing
    low = max(0, side.min_repeat - k * repeat)
    high = min(present, side.max_repeat - k * repeat)
    if absent < 0 or low > high:
        return None
    # Both present groups together have a fixed total even if their split
    # is unknown. A cut containing only one uses the appropriate bound.
    bounds = (0, present - high, low, present) if minimum else (0, present - low, high, present)
    return bounds + tuple(x + absent for x in bounds)


def _pair_feasible(label, shared, left, right, k):
    """Test bounded transportation cuts only, never construct or return counts.

    After allocating a minimum of k to each positive cell, each subset of
    rows must be able to send its mandatory residual to its neighbors.
    These are the min-cut inequalities for a bipartite flow with a fixed
    present total and optional repeat bounds on either side. Integer
    capacities make them sufficient. Work is independent of population size.
    """
    if not 0 <= shared <= min(left.people, right.people):
        return False
    for rows, cols, neighbors in _PAIR_PATTERNS.get(label, ()):
        need = _pair_cuts(left, right.people - shared, rows, k, minimum=True)
        if need is None:
            continue
        room = _pair_cuts(right, left.people - shared, cols, k, minimum=False)
        if room is not None and all(n <= room[target] for n, target in zip(need, neighbors)):
            return True
    return False


def _pair_side(n, resource, populations, records):
    source = resource["sources"]
    pop = populations.get(source)
    if pop and pop["route"] == "direct" and pop["denominator"] == "whole_source":
        # Only a single comparable v1 source establishes both margins.
        require(n == _count(pop["people"]), "Wrong relationship population")
        repeated = _count(pop["repeated"])
        return _PairSide(n, repeated, repeated), True
    # A linked-only population is not the pair denominator. Where the
    # physical volume is known, each repeating key needs an extra record.
    total = records.get(source)
    if total is None:
        return _PairSide(n, 0, n), False
    require(n <= total, "Relationship exceeds stored records")
    return _PairSide(n, 0, min(n, total - n)), False


def _pairs(data, k, resources, populations):
    registered = _index(data["resource-pairs"], "id")
    evidence = _index(data["relationship-evidence"], "id")
    coverage = _index(data["relationship-coverage"], "pair")
    require(registered.keys() == evidence.keys() <= coverage.keys(), "Missing registered relationship")
    _index(coverage.values(), "left right")
    records = {r["source_name"]: _count(r["n_rows"]) for r in data["source-evidence"] if r["n_rows"]}
    comparable = {}
    for pair, row in coverage.items():
        left, right, state = row["left"], row["right"], row["status"]
        require(left in resources and right in resources and left != right
                and row["time_scope"] == "all_time_no_clinical_window" and row["study_join_authorised"] == "FALSE",
                "Unsupported study linkage")
        if pair in registered:
            _pair_permissions(registered[pair], evidence[pair], row)
        else:
            require(state == "needs_review", "Unregistered relationship result")
        if state != "published":
            require(row["cardinality"] == "unassessed" and state in PAIR_UNASSESSED, "Unexpected relationship state")
            _blank(row, "people_left people_right shared only_left only_right coverage_left coverage_right")
            continue
        shared = _count(row["shared"])
        _safe(k, shared)
        sides = []
        exact = True
        for side in ("left", "right"):
            n, only = _counts(row, f"people_{side} only_{side}", k)
            require(n == shared + only, "Relationship denominator mismatch")
            _ratio(row["coverage_" + side], shared, n)
            if shared == 0 or shared == n:
                require(Decimal(row["coverage_" + side]) == int(shared == n),
                        "Inconsistent relationship endpoint")
            bounds, bound = _pair_side(n, resources[row[side]], populations, records)
            sides.append(bounds)
            exact = exact and bound
        require(sum(x.people for x in sides) - shared <= _RANGE, "Excessive relationship volume")
        label = row["cardinality"]
        require(_pair_feasible(label, shared, sides[0], sides[1], k), "Impossible relationship support")
        if exact:
            # Matching source populations already bind the two denominators.
            # The shared count and the inverse label then determine all margins.
            inverse = {"one_to_many": "many_to_one", "many_to_one": "one_to_many"}.get(label, label)
            if (right, left) in comparable:
                require(comparable[right, left] == (shared, inverse), "Conflicting reversed relationship")
            comparable[left, right] = shared, label


def coverage_availability(data):
    """Compare v1 stored-row coverage to the exact field in the same return.

    Return only comparison states by (source, column, dimension). A label
    provides a lower bound on records, never an exact count or a person sum.
    """
    fields = _index(data.get("field-evidence", ()), "source_name column_name")
    states = {}
    quality_records = {}
    # SQL field counts can trim spaces only, while coverage can also trim
    # tabs and line breaks. Only types where non-null values cannot be blank
    # support equality without an independently attested text predicate.
    for table, binding, dimension in (("atlas_date_quality_counts", "date_column", "date_quality"),
                                       ("atlas_temporal_coverage_years", "date_column", "year"),
                                       ("atlas_spatial_region_counts", "region_column", "region")):
        groups = defaultdict(list)
        for row in data.get(table, ()):
            groups[row["table_name"], row[binding]].append(row)
        for key, rows in groups.items():
            identity = (*key, dimension)
            support = _count(rows[0]["support_k"])
            complete = rows[0]["partition_complete"] == "true"
            if complete:
                # All quality states except missing require a recorded value,
                # including sentinel, out-of-range and unrecognised values.
                bound = sum(_count(row["n_rows"]) for row in rows
                            if dimension != "date_quality" or row["quality_state"] != "missing")
                if dimension == "date_quality":
                    quality_records[key] = bound
                elif dimension == "year" and key in quality_records:
                    # The complete quality partition uses the same v1 parser.
                    _safe(support, quality_records[key] - bound)
            else:
                bound = support * len(rows)
            field = fields.get(key)
            if not field or field["availability_privacy_status"] != "screened_counts":
                states[identity] = "not_released"
                continue
            if (field.get("record_scope") not in {"", "source_rows"} or
                    field.get("measurement_basis") != "source_records" or
                    field.get("denominator") != "stored_source_rows_including_repeats"):
                states[identity] = "unresolved"
                continue
            available = _count(field["n_available"])
            require(bound <= available, "Regional coverage exceeds available records" if dimension == "region"
                    else "Date coverage exceeds available records")
            exact = field.get("column_type", "").lower() in _EXACT_RECORDING
            states[identity] = "matched" if exact else "upper_bound_only"
            if not complete:
                continue
            if exact:
                if dimension == "date_quality":
                    require(bound == available, "Inconsistent recorded date quality")
                # Every omitted recorded group of a published v1 partition
                # was screened before projection, including its complements.
                _safe(support, available - bound)
            elif 0 < available - bound < support:
                states[identity] = "unresolved"
    return states


# The field profiler and the result parsers can disagree on whitespace.
# Only nonblankable types establish an identical NULL predicate.
_TYPED_DATES = {"date", "timestamp", "timestamp with time zone", "timestamp without time zone"}
_EXACT_RECORDING = _TYPED_DATES | {"smallint", "integer", "bigint", "boolean"}
# Native numeric results cannot be blank. A missing result implies SQL NULL,
# also missing to a streaming profiler. The converse need not hold for NaN.
_MISSING_BOUND_TYPES = _EXACT_RECORDING | {"numeric", "real", "double precision"}
# Single-valued v1 partitions assigned after an explicit NULL/blank test.
# Encoding measures people. Material can yield unavailable without a value.
_RECORD_PARTITIONS = {"annual", "candidate_year", "bmi", "micro_result", "future",
                      "specimen", "pathology", "microbiology", "contacts", "repeated_form"} | _PATTERNS.keys()


def _record_scope(field, job, population):
    """Same v1 source-record universe or a verified subset of its rows."""
    route, scope = population["route"], population["denominator"]
    if not (job["contract"] == population["contract"] == "atlas-return-v1"
            and all(field[k] and field[k] == job[k] == population[k] for k in _RUN)
            and field["source_name"] == job["source"] == population["table_name"]
            and field["column_name"] == job["field"] and not field["alias_of"]
            and field["record_scope"] in {"", "source_rows"}
            and field["measurement_basis"] == "source_records"
            and field["denominator"] == "stored_source_rows_including_repeats"
            and field["n_rows"] == population["records"]
            and field["key_status"] == f"{route}_{scope}_aggregate_counts_only"
            and job["denominator"] == scope and job["state"] == "complete"
            and job["screen"] in _RELEASED):
        return False
    records, eligible, excluded = (_count(population[k]) for k in ("records", "eligible", "excluded"))
    return (0 < eligible <= records and eligible + excluded == records
            and scope == ("linked_only" if excluded else "whole_source")
            and (route == "direct" or (route == "indirect" and scope == "linked_only")))


def recording_comparable(field, job, population) -> bool:
    """Can this v1 missing partition consume the field's missing capacity?

    Requires a previously verified producer and a single authenticated return.
    A text parser can trim more whitespace than the field profiler does.
    """
    module = job["module"]
    if module == "availability":
        basis = "syntactic_result_check"
    elif module in {"annual", "candidate_year", "future"}:
        basis = "descriptive_date_only"
    elif module in _RECORD_PARTITIONS:
        basis = "descriptive_shape_only"
    else:
        return False
    return (job["basis"] == basis and field["availability_privacy_status"] == "screened_counts"
            and field["column_type"].lower() in _MISSING_BOUND_TYPES
            and _record_scope(field, job, population))


def recording_bounds(data):
    """Check disjoint recorded and missing subsets without returning residuals.

    _products proves each nested recording partition is complete. A bare
    descriptor has no recording partition. Only the recorded/missing level
    counts, never its parent, nested syntax counts or distinct people.
    """
    fields = _index(data["field-evidence"], "source_name column_name")
    jobs = _index(data["collection-outcomes"], "id")
    populations = _index(data["source-populations"], "table_name")
    k = data["rebuild-contract"]["threshold"]
    volumes = defaultdict(Counter)
    for product in data["aggregate-products"]:
        key, group = product["id"], product["group_value"]
        module = jobs[key]["module"]
        if module == "availability":
            if group not in {"recorded", "missing"}:
                continue
        elif module not in _RECORD_PARTITIONS:
            continue
        # Invalid, sentinel and out-of-range values are still recorded.
        volumes[key]["missing" if group == "missing" else "recorded"] += _count(product["record_count"])
    comparisons = {}
    for key, counts in volumes.items():
        job = jobs[key]
        field = fields[job["source"], job["field"]]
        if field["availability_privacy_status"] != "screened_counts":
            comparisons[key] = "not_released"
            continue
        population = populations[job["source"]]
        if not _record_scope(field, job, population):
            comparisons[key] = "unresolved"
            continue
        recorded = counts["recorded"]
        available = _count(field["n_available"])
        require(recorded <= available, "Released records exceed available field rows")
        small = 0 < available - recorded < k
        if not field["column_type"].strip() and (job["module"] == "annual" or
                counts["missing"] > _count(field["n_missing"])):
            # An unknown type cannot settle a calendar mismatch or a missing-value conflict.
            comparisons[key] = "unresolved"
            continue
        if recording_comparable(field, job, population):
            missing = _count(field["n_missing"])
            require(counts["missing"] <= missing, "Released missing records exceed field capacity")
            small |= 0 < missing - counts["missing"] < k
        if small:
            # Even an uncertain small text complement requires private review.
            comparisons[key] = "unresolved"
        else:
            comparisons[key] = "linked_subset" if job["denominator"] == "linked_only" else "upper_bound_only"
    return comparisons


def _annual_agreement(data, statuses, fields):
    """Match complete whole-source v1 margins, never a candidate parser.

    Both primary and annual use the same selected column and v1 year rule,
    including for text. Quality uses that rule with all years grouped into
    'valid'. The two published assessments may exist independently.
    """
    populations = _index(data["source-populations"], "table_name")
    annual = {}
    for job in data["collection-outcomes"]:
        if job["module"] != "annual" or job["screen"] != "screened" or job["denominator"] != "whole_source":
            continue
        key = job["source"], job["field"]
        field = fields[key]
        if (field["column_type"] and field["date_column"] == key[1]
                and job["basis"] == "descriptive_date_only"
                and _record_scope(field, job, populations[key[0]])):
            annual[job["id"]] = key
    if not annual:
        return

    primary, quality = defaultdict(dict), defaultdict(dict)
    minimum, people = {}, {}
    for row in data["atlas_temporal_coverage_years"]:
        key = row["table_name"], row["date_column"]
        primary[key][row["year"]] = row["n_rows"]
        minimum[key, row["year"]] = _count(row["support_k"])
    for row in data["atlas_date_quality_counts"]:
        quality[row["table_name"], row["date_column"]][row["quality_state"]] = _count(row["n_rows"])
    calendar, classes = defaultdict(dict), defaultdict(Counter)
    for row in data["aggregate-products"]:
        job, group = row["id"], row["group_value"]
        if job not in annual:
            continue
        if re.fullmatch("[0-9]{4}", group):
            calendar[job][group] = row["record_count"]
            people[job, group] = _count(row["person_count"])
            group = "valid"
        classes[job][group] += _count(row["record_count"])
    for job, key in annual.items():
        # _products enforces completeness at construction. Recheck the
        # all-class total here because authorised lookup also calls _coverage.
        require(sum(classes[job].values()) == _count(populations[key[0]]["eligible"]),
                "Incomplete annual record partition")
        status = statuses.get((*key, "year"), {}).get("release_status")
        if status == "published":
            require(calendar[job] == primary[key], "Conflicting annual calendar partitions")
        elif status == "partial_labels_counts_withheld":
            require(primary[key].keys() <= calendar[job].keys(), "Conflicting annual calendar partitions")
        # A visible primary label asserts minimum support, even without counts.
        # Only the complete, direct, same-rule annual assessment is comparable.
        # Never assign a count to a label or sum people across years.
        for year in primary[key]:
            support = minimum[key, year]
            require(year in calendar[job] and _count(calendar[job][year]) >= support
                    and people[job, year] >= support, "Insufficient released annual support")
        if statuses.get((*key, "date_quality"), {}).get("release_status") == "published":
            require(classes[job] == quality[key], "Conflicting annual quality partitions")


def _check_synopses(status_rows, sources, data):
    """Reconstruct v1 source summaries from validated rows and status.

    Sparse clients may omit a summary. No supplied label, state or count
    can contradict its own primary assessment. Quality is independent of
    calendar display, and candidate dates never fill gaps in either.
    """
    years, regions, quality = defaultdict(list), defaultdict(list), defaultdict(list)
    for row in data["atlas_temporal_coverage_years"]:
        years[row["table_name"]].append(row)
    for row in data["atlas_spatial_region_counts"]:
        if row["region_name"]:
            regions[row["table_name"]].append(row)
    for row in data["atlas_date_quality_counts"]:
        quality[row["table_name"]].append(row)
    region_checks = defaultdict(list)
    for (name, col, dimension), status in status_rows.items():
        if dimension == "region":
            region_checks[name].append(status)

    def state(checks):
        if len(checks) != 1:
            return "not_assessed"
        release = checks[0]["release_status"]
        return "check_complete_no_usable_bins" if release == "published" else release

    for name, row in sources.items():
        year = status_rows.get((name, row["date_column"], "year"))
        year_state = state([year] if year else [])
        labels = years[name]
        if labels:
            year_state = ("released_years" if labels[0]["partition_complete"] == "true"
                          else "labels_only_counts_withheld")
        expected_years = ", ".join(sorted(r["year"] for r in labels))
        # Historical inventory-only states carry no observations.
        permitted = {year_state, ""}
        if not year and not labels:
            permitted.update({"no_usable_bins", "inapplicable"})
        require(row["year_evidence"] in permitted and row["years_released"] in {"", expected_years},
                "Stale year summary")

        expected_quality = ", ".join(r["quality_state"] + " " + r["n_rows"] for r in quality[name])
        require(row["parse_result"] in {"", expected_quality}, "Stale parser summary")

        region_state = state(region_checks[name])
        labels = regions[name]
        summary = row["regions_released"]
        if labels:
            # The source-level prose cannot disambiguate several region fields.
            require(len({r["region_column"] for r in labels}) == 1, "Ambiguous region summary")
            prefix = f"{len(labels)} labels "
            if all(r["n_rows"] for r in labels):
                total = sum(_count(r["n_rows"]) for r in labels)
                region_state = "display_matches_rows" if total == _count(row["n_rows"]) else "partial_display"
                if summary:
                    match = re.fullmatch(prefix + r"covering ([0-9]+(?:[.][0-9]+)?(?:e[+]?[0-9]{1,2})?) records", summary)
                    require(match and Decimal(match[1]) == total, "Stale region count summary")
            else:
                region_state = "labels_only"
                require(summary in {"", prefix + "without complete counts"}, "Stale region label summary")
        else:
            require(not summary, "Stale region summary")
        require(row["region_evidence"] in {"", region_state}, "Stale region state summary")


def _coverage(data, k, sources, fields):
    dates = _index(data["atlas_temporal_coverage"], "table_name")
    require(sources.keys() == dates.keys(), "Incomplete date inventory")
    for source, row in dates.items():
        require(row["date_column"] == sources[source]["date_column"] and row["n_rows"] == sources[source]["n_rows"]
                and row["date_privacy_status"] == "withheld_exact_clinical_bounds", "Invalid selected date")
        if row["pct_available"]:
            require(not row["availability_privacy_status"] and row["date_column"], "Unsupported date availability")
            field = fields[source, row["date_column"]]
            _ratio(row["pct_available"], _count(field["n_available"]), _count(row["n_rows"]), scale=100)
    # This legacy status-only projection can repeat an identical source
    # after its date-specific fields are removed. It has no count grain.
    quality = {}
    for row in data["atlas_temporal_date_quality"]:
        source = row["table_name"]
        require(source in sources and quality.setdefault(source, row) == row
                and row["date_privacy_status"] == "withheld_exact_clinical_bounds",
                "Unbound or conflicting date metadata")
    status_rows = _index(data["atlas_coverage_status"], "table_name column_name dimension", blank=True)
    complete = {"published", "partial_labels_counts_withheld", "missing_person_key", "withheld_privacy"}
    unavailable = {"inapplicable", "no_approved_key", "needs_semantics", "absent", "reference_records",
                   "query_failed", "budget_skipped"}
    for (src, col, dimension), item in status_rows.items():
        require(src in sources and (not col or (src, col) in fields), "Unbound coverage status")
        collection, release = item["collection_status"], item["release_status"]
        require(dimension in {"date_quality", "date_format", "year", "region"}
                and (dimension == "region" or col == sources[src]["date_column"])
                and ((collection == "complete" and release in complete)
                     or (collection in unavailable and release == collection))
                and (release != "partial_labels_counts_withheld" or dimension in {"year", "region"})
                and (col or release not in {"published", "partial_labels_counts_withheld",
                                           "query_failed", "budget_skipped"}),
                "Invalid coverage state")
    _index(data["atlas_spatial_region_coverage"], "region_code domain")
    for row in data["atlas_spatial_region_coverage"]:
        if row["n_rows"]:
            require(row["coverage_status"] == "observed" and _count(row["n_rows"]) >= k, "Invalid regional evidence")
    years = Counter()
    year_minimum = Counter()
    valid_dates = Counter()
    quality_partitions = set()
    # _operations verifies the v1 source key status, route and denominator.
    # A linked subset cannot cap the person support of a whole-source bin.
    people = {r["table_name"]: _count(r["people"]) for r in data["source-populations"]
              if r["route"] == "direct" and r["denominator"] == "whole_source"}
    for name, binding, label in (("atlas_temporal_coverage_years", "date_column", "year"),
                                  ("atlas_date_quality_counts", "date_column", "quality_state"),
                                  ("atlas_spatial_region_counts", "region_column", "region_code")):
        rows = _index(data[name], f"table_name {binding} {label}")
        states = defaultdict(set)
        volumes = Counter()
        minimum = Counter()
        thresholds = {}
        dimension = {"year": "year", "region_code": "region", "quality_state": "date_quality"}[label]
        for (src, column, value), row in rows.items():
            support = _count(row["support_k"])
            require((src, column) in fields and support >= k and (src not in people or support <= people[src])
                    and all(row[x] == "true" for x in ("person_support_safe", "outside_person_support_safe",
                                                       "outside_record_support_safe")), "Unsupported date or region")
            if binding == "date_column":
                require(column == sources[src][binding], "Date field mismatch")
            job = status_rows.get((src, column, dimension))
            expected = "published" if row["partition_complete"] == "true" else "partial_labels_counts_withheld"
            require(job is not None and job["release_status"] == expected, "Conflicting coverage release")
            key = src, column
            require(thresholds.setdefault(key, support) == support, "Mixed disclosure thresholds in one partition")
            # A supported label guarantees at least k records. Only records
            # are disjoint here. Never sum people across years or regions.
            minimum[key] += support
            if row["n_rows"]:
                volumes[key] += _count(row["n_rows"])
                _safe(support, _count(sources[src]["n_rows"]) - _count(row["n_rows"]))
            if label == "year":
                require(re.fullmatch("[0-9]{4}", value), "Invalid year evidence")
            if label == "quality_state":
                require(value in _YEAR | {"valid"} and row["partition_complete"] == "true"
                        and _count(row["n_rows"]) >= support, "Invalid date quality")
                if value == "valid":
                    valid_dates[src, column] += _count(row["n_rows"])
                continue
            status = row["count_privacy_status"]
            states[src, column].add(status)
            require(len(states[src, column]) == 1, "Mixed partition release")
            basis = row["coverage_basis" if label == "year" else "count_basis"]
            if status == "published":
                n = _count(row["n_rows"])
                require(row["partition_complete"] == "true" and basis == "person_supported_complete_partition"
                        and n >= support, "Incomplete date or region partition")
                _ratio(row["pct_rows"], n, _count(sources[src]["n_rows"]), scale=100)
            else:
                require(status == "withheld_partition_counts" and row["partition_complete"] == "false"
                        and basis == "person_supported_label_only", "Invalid partition hold")
                _blank(row, "n_rows pct_rows")
        for key, bound in minimum.items():
            src, column = key
            total = _count(sources[src]["n_rows"])
            require(bound <= total, "Unsupported coverage labels")
            if dimension == "year":
                year_minimum[key] = bound
            if key not in volumes:
                continue
            count = volumes[key]
            require(count <= total and (dimension != "date_quality" or count == total),
                    "Invalid published coverage volume")
            # v1 screens the full partition, then displays only calendar
            # years or recognised regions. Omitted categories may be large.
            _safe(thresholds[key], total - count)
            if dimension == "year":
                years[key] = count
            elif dimension == "date_quality":
                quality_partitions.add(key)

    # Reconcile the selected v1 rule and stored-row denominator only.
    # Candidate years, status-only context and other fields cannot supply
    # a missing assessment. Quality includes non-calendar categories.
    for src, row in dates.items():
        column = row["date_column"]
        if not column:
            continue
        key = src, column
        year = status_rows.get((src, column, "year"), {}).get("release_status")
        quality_status = status_rows.get((src, column, "date_quality"), {}).get("release_status")
        if quality_status == "published":
            require(key in quality_partitions, "Missing published date quality")
            if year == "published":
                require(years[key] == valid_dates[key], "Inconsistent calendar and quality totals")
            require(year_minimum[key] <= valid_dates[key], "Unsupported calendar labels")
    coverage_availability(data)
    _annual_agreement(data, status_rows, fields)
    _check_synopses(status_rows, sources, data)


# This version's selected date coverage and its operation receipt share
# one rule per field in the same authenticated return. A historical
# region operation with no field binding cannot establish that identity.
_COVERAGE_OPERATIONS = {
    "query_failed": {"failed"},
    "budget_skipped": {"budget_skipped"},
    "published": {"published"},
    "partial_labels_counts_withheld": {"withheld_privacy"},
    "withheld_privacy": {"withheld_privacy"},
    "missing_person_key": {"incomplete_support"},
    "no_approved_key": {"inapplicable", "unavailable"},
    "needs_semantics": {"inapplicable", "unavailable"},
    "absent": {"inapplicable", "unavailable"},
    "inapplicable": {"inapplicable"},
    "reference_records": {"assessed", "unavailable"},
}


def coverage_receipts(data):
    """Validate shared v1 date outcomes. Return only exact operation keys."""
    selected = {row["source_name"]: row["date_column"] for row in data["source-evidence"]}
    years = {(row["table_name"], row["date_column"]) for row in data["atlas_temporal_coverage_years"]}
    operations = _index(data["measurement-operations"], "table_name dimension value_column", blank=True)
    links = {}
    for status in data["atlas_coverage_status"]:
        src, col, dim = (status[k] for k in ("table_name", "column_name", "dimension"))
        if dim not in ("year", "date_quality", "date_format") or not col or col != selected.get(src):
            continue
        key = (src, dim, "")
        op = operations.get(key)
        if (not op or op["date_column"] != col or op["key_route"] != "direct"
                or op["denominator"] != "whole_source"):
            continue
        release = status["release_status"]
        expected = _COVERAGE_OPERATIONS.get(release, ())
        # Publication of the full underlying partition is possible even
        # when none of its categories are displayable calendar years.
        if dim == "year" and release == "published" and (src, col) not in years:
            expected = {"no_usable_values"}
        require(op["status"] in expected, "Conflicting coverage operation")
        links[src, col, dim] = key
    return links


def validate(site: Path, *, vocabulary=None, prior_margins=None, registry_missing_policy=None) -> dict:
    """Check a directory. Only a verified archive and settings can bind a registry decision."""
    return _validate_stage(site, vocabulary=vocabulary, prior_margins=prior_margins,
                           registry_missing_policy=registry_missing_policy, _archive="", _profiles=())


def _validate_stage(site: Path, *, _archive, _profiles, vocabulary=None, prior_margins=None,
                    registry_missing_policy=None) -> dict:
    """Return original CSV strings and parsed JSON by file stem, or raise ValueError.

    Input must be an authenticated, already manifest-verified site. For a pinned
    release, provide a separately reviewed vocabulary mapping finite category
    keys to allowed labels. Never derive it automatically from a new input.

    Optional prior_margins must be independently approved and comparable.
    Supply a dict keyed by exact source with route, denominator and integer
    eligible, excluded and people totals for each current population. This
    guard cannot replace independent disclosure review across releases.

    Optional registry_missing_policy is a separately reviewed settings
    binding for primary SQL NULL-only fields. It can add a missing-record
    constraint but cannot exempt any field from ordinary support checks.
    """
    base = Path(site)
    downloads = base / "downloads"
    try:
        require(not downloads.is_symlink() and not (downloads / "measurement-bands.csv").exists(),
                "Unsupported downloads layout or band release")
        paths = {name: downloads / (name + ".csv") for name in SCHEMAS}
        paths.update({name: downloads / (name + ".json") for name in ("rebuild-contract", "evidence-contract")})
        paths["public-manifest"] = base / "public-manifest.json"
        data = _ValidatedTables()
        for name, path in paths.items():
            require(not path.is_symlink() and path.is_file() and path.stat().st_size <= 64 * 1024 * 1024,
                    "Unexpected input file for " + name)
            data[name] = _csv(path, name) if name in SCHEMAS else _json(path.read_text(encoding="utf-8-sig"))
        k = _contracts(data)
        sources, fields, resources = _dictionary(data, k)
        populations, operations = _operations(data, k, sources, fields)
        if prior_margins is not None:
            _prior_margins(populations, prior_margins, k)
        registry = _registry(data, k, fields, populations, vocabulary, registry_missing_policy)
        checks = _checks(data, sources, fields, operations, populations, registry)
        owners = _products(data, k, checks, populations, registry, operations, vocabulary)
        _facets(data, k, owners, vocabulary)
        recording_bounds(data)
        _pairs(data, k, resources, populations)
        _coverage(data, k, sources, fields)
        coverage_receipts(data)
        data._review = RegistryReview(encode(registry_missing_policy), _registry_digest(data),
                                      _archive, tuple(_profiles))
        require(_assessment(data).feasible, "Impossible joint population support")
        return data
    except (OSError, KeyError, TypeError, csv.Error, ArithmeticError, RecursionError, UnicodeError) as exc:
        raise ValueError("Malformed screened evidence") from exc
