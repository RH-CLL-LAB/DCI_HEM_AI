"""Build local, version-bound data shards. Never join across person populations."""
from collections import defaultdict, Counter
from pathlib import Path
import re
from .package import write, require, encode

SIZE = 220000
# These compact lookup codes travel with each index, never as inferred defaults.
TEST_CLASSES = ("matched", "outside_local_group", "not_applicable")
TEST_METRICS = ("", "frequency", "scope", "year")
KEYS = {
    "source-evidence": "source_name", "field-evidence": "source_name column_name",
    "resource-guide": "id", "unassigned-sources": "source",
    "source-populations": "table_name", "measurement-operations": "table_name dimension value_column",
    "collection-outcomes": "id", "aggregate-products": "id descriptor group_value",
    "test-coverage": "table_name value_column descriptor specimen result_type observed_unit test_name metric group_value",
    "relationship-coverage": "pair", "relationship-evidence": "id", "resource-pairs": "id",
    "registry_field_summaries": "table_name source_column", "registry-definition-review": "table_name source_column",
    "registry-definition-sources": "id", "npu_display_dictionary": "code", "npu_dictionary_summary": "metric",
    "atlas_temporal_coverage_years": "table_name date_column year",
    "atlas_spatial_region_counts": "table_name region_column region_code",
    "atlas_coverage_status": "table_name column_name dimension",
    "atlas_temporal_coverage": "table_name", "atlas_date_quality_counts": "table_name date_column quality_state",
    "atlas_temporal_date_quality": "",
    "atlas_spatial_region_coverage": "domain region_code",
}
DOWNLOADS = [
    ["rebuild-contract.json", "Provenance and limits", "One approved run and build", "help"],
    ["collection-outcomes.csv", "Supplementary checks", "Assessment ID · state and release decision", "checks"],
    ["source-populations.csv", "Source populations", "Logical source · supported people and records", "sources"],
    ["aggregate-products.csv", "Released groups", "Assessment ID, descriptor and group · overlapping populations", "checks"],
    ["test-coverage.csv", "Test breakdowns", "Source, result field, descriptor, specimen, result type, unit, test name, metric and group", "tests"],
    ["relationship-coverage.csv", "Relationship coverage", "Ordered resource pair · all-time only", "links"],
]


def catalogue(t, *, workspaces=(), decision=None, expected_decision_sha256=None):
    from .contract import describe
    return describe(t, decision=decision, expected_decision_sha256=expected_decision_sha256)


def select(row, names):
    return {k: row[k] for k in names.split()}


def slim(row):
    return {k: v for k, v in row.items() if k not in ("contract", "run_id", "build_id")}


def index(rows, *keys):
    result = {}
    for row in rows:
        k = tuple(row[x] for x in keys)
        require(k not in result, "Duplicate evidence identity")
        result[k] = row
    return result


def group(rows, key):
    groups = defaultdict(list)
    for row in rows:
        groups[row[key]].append(row)
    return groups


def review_rows(t, threshold):
    jobs = {(x["source"], x["field"]):x for x in t["collection-outcomes"] if x["module"] == "encoding"}
    summary = index(t["registry_field_summaries"], "table_name", "source_column")
    definitions = index(t["registry-definition-review"], "table_name", "source_column")
    groups = group(t["aggregate-products"], "id")
    require(jobs.keys() == summary.keys() == definitions.keys(), "Registry identity mismatch")
    result = []
    for key, row in summary.items():
        definition, job = definitions[key], jobs[key]
        tokens = sorted(g["group_value"] for g in groups[job["id"]])
        priority = row["summary_status"] == "no_usable_values" and int(row["n_unrecognised"] or 0) >= threshold
        simple = tokens in (["missing", "token:Y"], ["missing", "token:N", "token:Y"])
        conflict = definition["definition_status"] == "conflicting_documentation"
        queue = "First review" if priority and simple else "Other priority" if priority else "Remaining"
        reason = definition["review_action"]
        if conflict:
            reason = "Resolve documentary conflict before mapping. " + reason
        elif row["summary_status"] == "withheld_privacy":
            reason = "Retain the privacy hold. " + reason
        elif simple:
            reason = "Check skip logic, blanks and option coding. " + reason
        result.append(dict(id=job["id"], source=key[0], field=key[1],
                           blocker=("resolve_conflict" if conflict else "retain_hold" if row["summary_status"]=="withheld_privacy"
                                    else "identity_missing" if job["state"]=="field_absent" else "verify_coding"),
                           label=definition["label"], queue=queue,
                           status=row["summary_status"], decision=definition["definition_status"],
                           tokens=tokens, kind=row["kind"], reason=reason, unrecognised=row["n_unrecognised"],
                           owner="Laboratory custodian" if row["kind"] == "numeric" else "Registry clinician",
                           disposition="Unresolved" if row["summary_status"] != "published" else "Retain original distribution"))
    return sorted(result, key=lambda x:(x["queue"], -int(x["unrecognised"] or 0), x["source"], x["field"]))


def project(t, site, profile, guides, help_text, synonyms, *, workspaces=(), decision=None, expected_decision_sha256=None):
    """Inputs must have passed the archive, identity and disclosure checks."""
    m = t["public-manifest"]
    catalog = catalogue(t, decision=decision, expected_decision_sha256=expected_decision_sha256)
    require(decision is None or catalog["decision"] == decision, "Stale or unconfirmed decision")
    require(decision is None or decision.get("revision") == profile["revision"], "Wrong release revision")
    build = [m["run_id"], m["build_id"], profile["revision"]]
    sizes = {}

    def send(key, value):
        require(re.fullmatch("[a-z0-9-]+",key) and key not in sizes, "Bad shard identity")
        data = ("window.evidencePart(" + encode([build + [decision["decision_sha256"]] if decision is not None else build, key, value]) + ");\n").encode("utf-8")
        require(len(data) <= SIZE, "Oversize part " + key + " " + str(len(data)))
        write(site/"parts"/(key + ".js"), data)
        sizes[key] = len(data)

    def slices(name, rows, step):
        keys = []
        for i in range(0,len(rows),step):
            k = name + "-" + str(i//step)
            send(k,rows[i:i+step])
            keys.append(k)
        return keys

    resources = t["resource-guide"]
    sources = t["source-evidence"]
    names = [s["source_name"] for s in sources]
    fields = t["field-evidence"]
    checks = [slim(j) for j in t["collection-outcomes"]]
    jobs = {j["id"]:j for j in checks}
    products = group(t["aggregate-products"], "id")
    population = {r["table_name"]:slim(r) for r in t["source-populations"]}
    summary = index(t["registry_field_summaries"], "table_name","source_column")
    refs = index(t["registry-definition-review"], "table_name","source_column")
    states = review_rows(t, profile["threshold"])
    state = {(x["source"],x["field"]):x for x in states}
    field_index, data = [], []
    field_states = sorted({(row["registry_summary_status"],row["availability_privacy_status"]) for row in fields})
    for i, f in enumerate(fields):
        key = f["source_name"], f["column_name"]
        terms = " ".join(filter(None,[f["topic"], f["phase"], *synonyms.get(key, [])]))
        field_index.append([names.index(key[0]), key[1], f["display_name"], terms, field_states.index((f["registry_summary_status"],f["availability_privacy_status"]))])
        data.append([slim(f), summary.get(key), refs.get(key), state.get(key)])
    field_step = 30
    slices("field",data,field_step)
    field_parts = slices("terms",field_index,1100)
    # Exact lookup needs only the two identity columns, not the search vocabulary.
    send("fieldmap", [row[:2] for row in field_index])
    send("review",states)
    send("definitions",t["registry-definition-sources"])
    send("sources",dict(rows=[slim(s) for s in sources], populations=population,
                        resources=resources, unassigned=t["unassigned-sources"]))
    send("jobs", checks)
    send("job-list", [select(j, "source field id state") if j["state"]=="field_absent"
                      else select(j, "source field") if j["module"] == "availability"
                      else {"source":j["source"]} for j in checks])
    send("source-list",[select(s,"source_name resource_label domain role source_status alias_of row_grain") for s in sources])
    send("population",population)
    send("original",t["measurement-operations"])
    send("links",dict(rows=[slim(r) for r in t["relationship-coverage"]],
                      evidence=[slim(r) for r in t["relationship-evidence"]]))
    send("guides",guides)
    for w in workspaces:
        send("workspace-"+w["key"], w)
    if workspaces:
        # Only the reviewed labels and aliases are needed to navigate and search.
        # Full question text and clinical context stay on their respective pages.
        labels = {g["key"]: g["disease"] for g in guides if g.get("schema")==2}
        send("topic-index", [[w["key"], w["revision"],
              [[t["id"], t["label"], t["state"], *[t.get("clinical",{}).get(k,[]) for k in ("en","da")]]
               for t in w["topics"]], labels[w["key"]]] for w in workspaces])
    send("help",help_text)
    by_source = {f:group(t[f],"table_name") for f in (
        "atlas_temporal_coverage_years","atlas_spatial_region_counts","atlas_temporal_coverage",
        "atlas_temporal_date_quality","atlas_date_quality_counts","atlas_coverage_status")}
    for i, s in enumerate(names):
        send("time-"+str(i),{k:v[s] for k,v in by_source.items()})
    send("regions",t["atlas_spatial_region_coverage"])
    # These are labels from separate, validated partitions. A calendar gap
    # never acquires an observation or a number from the neighbouring years.
    calendar = []
    for name in names:
        for status in by_source["atlas_coverage_status"][name]:
            if status["dimension"] != "year":
                continue
            field = status["column_name"]
            labels = [[row["year"], "observed" if row["n_rows"] else "label"]
                      for row in by_source["atlas_temporal_coverage_years"][name]
                      if row["date_column"] == field and re.fullmatch("[0-9]{4}", row["year"])]
            calendar.append([name, field, "primary", status["release_status"], labels])
        for job in checks:
            if job["source"] != name or job["module"] not in ("annual", "candidate_year"):
                continue
            kind = "candidate" if job["module"] == "candidate_year" else "annual"
            labels = [[row["group_value"], kind] for row in products[job["id"]]
                      if re.fullmatch("[0-9]{4}", row["group_value"])]
            calendar.append([name, job["field"], kind,
                             job["screen"] if job["state"] == "complete" else job["state"], labels])
        if not any(row[0] == name for row in calendar):
            calendar.append([name, "", "primary", "unassessed", []])
    send("calendar", calendar)
    send("topics", [[g["key"], g.get("disease", g["title"]), g["question"],
                     [[s.get("id", str(i+1)), s.get("tab", s["heading"])]
                      for i,s in enumerate(g["steps"])]] for g in guides])
    send("channels", [[j["source"], j["field"],
                       next((s["row_grain"] for s in sources if s["source_name"] == j["source"]), ""),
                       next((f["stored_unit_status"] for f in fields
                             if (f["source_name"],f["column_name"]) == (j["source"],j["field"])), "")]
                      for j in checks if j["module"] == "availability"])
    references = {r["code"]:r for r in t["npu_display_dictionary"]}
    breakdown = defaultdict(list)
    for r in t["test-coverage"]:
        breakdown[r["table_name"], r["value_column"], r["descriptor"]].append(slim(r))
    tests = defaultdict(list)
    n_products = n_facets = 0
    for i, job in enumerate(checks):
        items = products[job["id"]]
        n_products += len(items)
        if job["module"] != "availability":
            send("group-"+str(i),[slim(x) for x in items])
            continue
        for code, values in group(items,"descriptor").items():
            owner = job["source"], job["field"], code
            facets = breakdown.pop(owner, [])
            n_facets += len(facets)
            tests[code].append([i,[slim(x) for x in values],facets])
    require(not breakdown and n_facets == len(t["test-coverage"]) and
            n_products == len(t["aggregate-products"]), "Lost product or test row")
    test_index, bucket, page, weight = [], [], 0, 0
    owner_sets = {}
    for code in sorted(tests):
        ref = references.get(code)
        owners = tests[code]
        label = profile.get("labels",{}).get(code, ref["label"] if ref else code)
        record = [code,ref,owners]
        charge = len(encode(record).encode("utf-8")) + 1
        if bucket and weight + charge > 165000:
            send("test-"+str(page),bucket)
            bucket, page, weight = [], page+1, 0
        weight += charge
        bucket.append(record)
        # All three arrays share owner order. Each job identifies exactly one
        # source and result field. A missing breakdown belongs to that owner.
        classes, metrics = [], []
        for _, products_for_owner, facets in owners:
            classes.append(TEST_CLASSES.index(products_for_owner[0]["local_group"]))
            kinds = {r["metric"] for r in facets}
            require(len(kinds) <= 1, "Multiple breakdown metrics per owner")
            metrics.append(TEST_METRICS.index(next(iter(kinds), "")))
        key = (tuple(x[0] for x in owners),tuple(classes),tuple(metrics))
        test_index.append([code,label,page,owner_sets.setdefault(key,len(owner_sets)),
                           ref["system"] if ref else "", ref["label_da"] if ref else ""])
    if bucket:
        send("test-"+str(page),bucket)
    dictionary = list(owner_sets)
    send("owner-sets",dictionary)
    test_parts = slices("tests",test_index,900)
    send("locator",[[r[0],r[2]] for r in test_index])
    # A separate reference-only index never implies observed use.
    reference_parts = slices("reference", [[code, r["label"], r["system"],r["unit"], r["label_da"]]
                                         for code,r in sorted(references.items())], 1100)
    totals = dict(sources=len(names), resources=len(resources), fields=len(fields),
                  jobs=len(checks), historical=len(t["measurement-operations"]),
                  released=sum(bool(products[j["id"]]) for j in checks),
                  populations=len(population), groups=n_products, metrics=n_facets,
                  references=len(references), tests=len(tests), registered=len(states),
                  decisions=Counter(j["screen"] for j in checks), states=Counter(j["state"] for j in checks))
    labs = [r for r in test_index if any(TEST_CLASSES[v] != "not_applicable" for v in dictionary[r[3]][1])]
    channels=[]
    for j in checks:
        if j["module"] != "availability":
            continue
        rows=products[j["id"]]
        facets=[x for x in t["test-coverage"] if x["table_name"]==j["source"] and x["value_column"]==j["field"]]
        channels.append(dict(source=j["source"], field=j["field"], id=j["id"], screen=j["screen"],
            counts={key:sum(x["group_value"]==key for x in rows) for key in ("availability","recorded","numeric")},
            annual=len({x["descriptor"] for x in facets if x["metric"]=="year"}),
            units=len({x["descriptor"] for x in facets if x["unit_status"]=="observed_unverified"})))
    totals["channels"]=channels
    totals["sourceStates"]=Counter(x["source_status"] for x in sources)
    totals["annualStates"]=Counter(x["screen"] for x in checks if x["module"]=="annual")
    totals["linked"]=sum(r["denominator"]=="linked_only" for r in population.values())
    lab_sources = set(profile["laboratories"])
    by_code = [{checks[i]["source"] for i in dictionary[x[3]][0]} & lab_sources for x in labs]
    totals.update(labCodes=len(labs), labPairs=sum(len(s) for s in by_code),
                  overlap=sum(s == lab_sources for s in by_code),
                  localCodes=sum(TEST_CLASSES.index("matched") in dictionary[x[3]][1] for x in labs),
                  dictionarySize=next(x["value"] for x in t["npu_dictionary_summary"] if x["metric"]=="dictionary_codes"))
    meta = dict(decision=catalog["decision"], identity=build, totals=totals, sources=names, downloads=DOWNLOADS,
                testClasses=TEST_CLASSES, testMetrics=TEST_METRICS,
                fieldStep=field_step, fieldStates=field_states, fields=field_parts, tests=test_parts, references=reference_parts,
                contract=t["rebuild-contract"], profile=profile, outcomes=m["outcomes"])
    # The source view, time directory and feasibility notes must not
    # substitute an older summary for an explicit unmeasured assessment.
    failures = [[row["table_name"], row["column_name"], row["release_status"]]
                for row in t["atlas_coverage_status"] if row["dimension"] == "year"
                and row["release_status"] in {"query_failed", "budget_skipped"}]
    if failures:
        meta["yearFailures"] = failures
    if workspaces:
        meta["workspaces"] = [w["key"] for w in workspaces]
    write(site/"reader-index.js","window.evidenceIndex="+encode(meta)+";\n")
    write(site/"catalogue.json",encode(catalog)+"\n")
    return sizes, states, totals
