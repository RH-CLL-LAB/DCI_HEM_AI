"""Closed guide measurements for validated returns. No author-written value templates."""
from decimal import Decimal
import re

from .package import require
from .project import KEYS
from .validate import _json


_SUMMARY = {"n_valid": "a recognised value", "n_missing": "a missing value",
            "n_unrecognised": "an unrecognised value", "n_conflicting": "conflicting values"}
_GROUP = {"availability": "Descriptor present", "recorded": "Result recorded",
          "numeric": "Result classified as numeric", "parsed": "Result parsed"}
_SCOPE = {"whole_source": "whole source", "linked_only": "linked subset only"}


def _label(value):
    require(isinstance(value, str) and value.strip() and len(value) <= 1000 and
            not re.search(r"[\x00-\x1f<>\u2028\u2029]", value), "Invalid study identity")
    return value


def _count(value, threshold):
    value = str(value)
    require(re.fullmatch(r"[0-9]+", value) and (int(value) == 0 or int(value) >= threshold),
            "No released count for study fact")
    return value


def _row(tables, product, key):
    require(isinstance(key, dict) and key.keys() == set(KEYS[product].split()), "Incomplete study key")
    for value in key.values():
        _label(value)
    hits = [r for r in tables[product] if all(r.get(k) == v for k, v in key.items())]
    require(len(hits) == 1, "Missing or ambiguous study citation")
    return hits[0]


def resolve_fact(tables, links, selector) -> dict:
    """Resolve one cell after validation and bind its complete measurement context."""
    require(isinstance(selector, dict) and {"product", "key", "column"} <= selector.keys() <=
            {"product", "key", "column", "category"}, "Unsupported study selector")
    product, key, column = _label(selector["product"]), selector["key"], _label(selector["column"])
    require(product in ("field-evidence", "registry_field_summaries", "source-populations",
                        "aggregate-products", "relationship-coverage"), "Unsupported study product")
    row = _row(tables, product, key)
    category = column == "category_counts_json"
    require(category == ("category" in selector), "Invalid study category selector")
    threshold = int(tables.get("rebuild-contract", {}).get("threshold", 1))
    direction, time_scope, grain = "none", "no_clinical_window", "records"
    value = row.get(column)
    if product == "field-evidence":
        owner = dict(source=key["source_name"], field=key["column_name"])
        denominator, release = row.get("denominator"), row.get("availability_privacy_status")
        require(column == "n_available" and denominator == "stored_source_rows_including_repeats" and
                row.get("measurement_basis") == "source_records" and release == "screened_counts",
                "Unavailable study field")
        population, eligible = "stored_source_rows", row.get("n_rows")
        time_scope = _label(row.get("time_scope") or time_scope)
    elif product == "registry_field_summaries":
        owner = dict(source=key["table_name"], field=key["source_column"])
        release = row.get("publication_status")
        require(row.get("collection_status") == "complete" and
                row.get("count_basis") == "distinct_people_one_unambiguous_value_per_field" and
                ((release == row.get("summary_status") == "published" and
                  (column in _SUMMARY or column == "denominator_n" or category)) or
                 (release == "needs_mapping" and row.get("summary_status") == "all_unrecognised" and
                  column == "n_unrecognised")), "Unavailable study summary")
        threshold = max(threshold, int(row["minimum_cell_count"]))
        grain = "distinct_people"
        denominator = "n_valid" if category else "denominator_n"
        eligible = row.get(denominator)
        population = "recognised_people" if category else "assessed_people"
        if category:
            code = _label(selector["category"])
            require(row.get("kind") == "categorical" and value, "Unreleased category")
            counts = [item["n"] for item in _json(value) if item["code"] == code]
            require(len(counts) == 1, "Missing or ambiguous category claim")
            value = counts[0]
    elif product == "source-populations":
        owner = dict(source=key["table_name"])
        require(column == "records", "Unsupported population claim")
        # records is the stored total, even when only a linked subset was eligible.
        population, denominator, release = "stored_source_rows", "records", "population_record"
        eligible = value
    elif product == "aggregate-products":
        job = _row(tables, "collection-outcomes", dict(id=key["id"]))
        owner = dict(source=_label(job.get("source")), field=_label(job.get("field")))
        pop = _row(tables, "source-populations", dict(table_name=owner["source"]))
        release, population = job.get("screen"), row.get("scope")
        require(job.get("module") == "availability" and job.get("state") == "complete" and
                release in ("screened", "partial") and population in _SCOPE and
                population == job.get("denominator") == pop.get("denominator") and
                row.get("basis") == "source_records_and_distinct_people" and
                key["group_value"] in _GROUP and column in ("record_count", "person_count") and
                any(link.get("descriptor") == key["descriptor"] for link in links), "Unbound result claim")
        grain, denominator = ("records", "eligible") if column == "record_count" else ("distinct_people", "people")
        eligible = pop.get(denominator)
    else:
        owner = dict(pair=key["pair"])
        release, time_scope = row.get("status"), row.get("time_scope")
        require(release == "published" and time_scope == "all_time_no_clinical_window" and
                row.get("study_join_authorised") == "FALSE" and
                column in ("shared", "people_left", "people_right", "coverage_left", "coverage_right"),
                "Unreleased relationship claim")
        grain = "distinct_people"
        population = {side: _label(row.get(side)) for side in ("left", "right")}
        direction = "both" if column == "shared" else column.split("_")[1]
        if direction == "both":
            denominator = "people_left and people_right separately"
            eligible = {side: _count(row.get("people_" + side), threshold) for side in population}
        else:
            denominator = "people_" + direction
            eligible = row.get(denominator)
    require(any({k: v for k, v in link.items() if k != "label"} == owner for link in links),
            "Claim and linked owner disagree")
    if direction != "both":
        eligible = _count(eligible, threshold)
    if column.startswith("coverage_"):
        require(value is not None and value != "" and int(eligible) > 0, "Missing directional coverage")
        value = str(value)
        rounded = f"{Decimal(value):.2%}"
        require(not (rounded == "0.00%" and int(row["shared"])) and
                not (rounded == "100.00%" and int(row["only_" + direction])), "Misleading study rounding")
    else:
        value = _count(value, threshold)
        limits = eligible.values() if direction == "both" else (eligible,)
        require(all(int(value) <= int(n) for n in limits), "Invalid study denominator")
    return dict(selector, key=dict(key), owner=owner, grain=grain, population=population, denominator=denominator,
                eligible=eligible, direction=direction, time_scope=time_scope, release=release, value=value)


def render_fact(fact) -> tuple[str, str]:
    """Generate the whole sentence and its visible citation from a resolved fact."""
    product, key, column = fact["product"], fact["key"], fact["column"]
    owner, population, direction = fact["owner"], fact["population"], fact["direction"]
    label = column
    value = f"{Decimal(fact['value']):.2%}" if column.startswith("coverage_") else f"{int(fact['value']):,}"
    if direction != "both":
        base = f"{int(fact['eligible']):,}"
    if "field" in owner:
        field = owner["source"] + "." + owner["field"]
    if product == "field-evidence":
        sentence = f"{field} is available in {value} of {base} stored records, including repeats."
    elif product == "registry_field_summaries":
        if column == "category_counts_json":
            label += " / " + fact["category"]
            sentence = (f"{field} · category {fact['category']}. "
                        f"{value} of {base} distinct people with a recognised value.")
        elif column == "denominator_n":
            sentence = f"{field} was assessed for {value} distinct people."
        else:
            sentence = f"{field} · {value} of {base} distinct assessed people had {_SUMMARY[column]}."
    elif product == "source-populations":
        sentence = f"{owner['source']} has {value} stored records, including repeats."
    elif product == "aggregate-products":
        group = _GROUP[key["group_value"]]
        unit = "eligible records" if fact["grain"] == "records" else "distinct people"
        sentence = f"{field} · {key['descriptor']} · {_SCOPE[population]}. {group} for {value} of {base} {unit}."
        label += " / " + field
    else:
        require(product == "relationship-coverage", "Unsupported study product")
        if direction == "both":
            sentence = f"Across all time, {population['left']} and {population['right']} share {value} distinct people."
        elif column.startswith("coverage_"):
            other = population["right" if direction == "left" else "left"]
            sentence = f"Across all time, {value} of {base} distinct people in {population[direction]} also appear in {other}."
        else:
            sentence = f"Across all time, {population[direction]} includes {value} distinct people in this comparison."
    identity = " / ".join(key[k] for k in KEYS[product].split())
    return sentence, " · ".join((product + ".csv", identity, label, fact["denominator"], fact["time_scope"], fact["release"]))
