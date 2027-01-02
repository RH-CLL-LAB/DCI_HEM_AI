-- I25 synthetic F-LAB contract only. One read-only statement for the complete
-- selected set. validate-codes.mjs defines four typed pg_temp relations.
-- No raw event, identifier, unknown token or unscreened measure is projected.
-- An absent release yields no rows. Disabled measures remain NULL.
WITH
policy_input AS (
  SELECT p.*, count(*) OVER () AS grants,
         CASE WHEN length(environment_minimum)<=128 AND
                   environment_minimum ~ '^[0-9]+([.][0-9]+)?$'
              THEN environment_minimum::numeric END AS required_minimum
  FROM pg_temp.i25_code_policy p
),
-- Inventory size, coverage, category membership and grouped record counts
-- can be derived from one another. Only this complete linked set is supported.
policy AS (
  SELECT records_ok, people_ok, greatest(min_cell,ceil(required_minimum)) AS k
  FROM policy_input
  WHERE grants=1 AND policy_name='fictional-counts-v2' AND presence_ok AND joint_ok
    AND period_ok AND inventory_ok AND coverage_ok AND groups_ok
    AND vocabulary_ok AND vocabulary_denominator_ok
    AND records_ok IS NOT NULL AND people_ok IS NOT NULL
    AND record_denominator_ok IS NOT NULL AND person_denominator_ok IS NOT NULL
    AND (NOT records_ok OR record_denominator_ok)
    AND (NOT people_ok OR person_denominator_ok)
    AND (records_ok OR people_ok) AND min_cell>=5 AND required_minimum>=1
),
selected AS (
  SELECT binding FROM pg_temp.i25_code_selection GROUP BY binding HAVING count(*)=1
),
contract(binding, source_name, field_name) AS (VALUES
  (1,'FICT-COUNTS','analysiscode'),(2,'FICT-SECOND','analysis_code')
),
rule_input AS (
  SELECT r.*, count(*) OVER (PARTITION BY binding) AS copies
  FROM pg_temp.i25_code_rules r
),
bound AS (
  SELECT c.*, r.inventory_limit, p.*
  FROM contract c JOIN rule_input r USING (binding,source_name,field_name)
  JOIN selected USING (binding) CROSS JOIN policy p
  WHERE r.copies=1 AND r.authorized AND r.complete AND r.person_reviewed
    AND r.expected_rows=1000 AND r.inventory_limit BETWEEN 1 AND 100
    AND r.field_role='laboratory' AND r.system_name='F-LAB' AND r.edition='E1'
    AND r.key_name='record_id' AND r.person_key='person_id'
    AND r.valid_from=DATE '2024-01-01' AND r.valid_to=DATE '2024-12-31'
    AND r.reference_revision='04854fd5c41923d2d6686d0d5fc250f227b127e7b0f77be5613c2eb3f9358728'
),
-- All six exact identifiers from the pinned fictional reference. The pair
-- definition and local grouping are fixed by the same reviewed fixture.
dictionary(identifier) AS (VALUES
  ('F1234'),('F01234'),('F02000'),('F03000'),('F04000'),('F05000')
),
-- Independent, immutable roster for each manufactured snapshot. Matching
-- cardinalities alone cannot detect substitutions of a record, person or day.
roster AS (
  SELECT c.binding,'R-'||lpad(i::text,4,'0') AS record_id,
         'P-'||lpad((CASE WHEN i<=600 THEN 1+(i-1)%100
                          WHEN i<=850 THEN i-550 ELSE i-800 END
                          +300*(c.binding-1))::text,3,'0') AS person_id
  FROM contract c CROSS JOIN generate_series(1,1000) g(i)
),
parsed AS (
  SELECT e.binding,e.record_id,e.person_id,
         nullif(btrim(e.raw_token,E' \t\r\n'),'') AS token,
         (e.source_name=b.source_name AND e.field_name=b.field_name
          AND e.event_day=DATE '2024-06-01'
          AND e.person_id=r.person_id) IS TRUE AS valid_row
  FROM pg_temp.i25_code_events e JOIN bound b USING (binding)
  LEFT JOIN roster r USING (binding,record_id)
),
classified AS MATERIALIZED (
  SELECT p.*,d.identifier,
         CASE WHEN token IS NULL THEN 'missing'
              WHEN token ~ '[,;|]' THEN 'multiple'
              WHEN token !~ '^F[0-9]{4,5}$' THEN 'malformed'
              WHEN identifier IS NULL THEN 'unrecognised'
              WHEN identifier='F02000' THEN 'locally_grouped'
              ELSE 'reference_only' END AS category
  FROM parsed p LEFT JOIN dictionary d ON d.identifier=p.token
),
totals AS (
  SELECT binding,count(*) AS nr,count(DISTINCT person_id) AS np,
         count(DISTINCT identifier) AS nd,count(identifier) AS nw
  FROM classified
  GROUP BY binding
  HAVING bool_and(valid_row) AND count(*)=1000 AND count(DISTINCT record_id)=1000
     AND NOT bool_or(category='unrecognised')
),
-- Keep multiplicity in the complete membership vector for each person.
profiles AS (
  SELECT binding,person_id,
         array_agg(coalesce(identifier,category) ORDER BY coalesce(identifier,category)) AS signature
  FROM classified JOIN totals USING (binding)
  GROUP BY binding,person_id
),
rare AS (
  SELECT binding FROM profiles JOIN bound USING (binding)
  GROUP BY binding,signature,k HAVING count(*)<k
),
categories(category) AS (VALUES
  ('missing'),('multiple'),('malformed'),('unrecognised'),('reference_only'),('locally_grouped')
),
metrics AS MATERIALIZED (
  SELECT binding,'inventory' AS section,identifier AS item,
         count(*) AS nr_item,count(DISTINCT person_id) AS np_item,NULL::bigint AS nd_item
  FROM classified WHERE identifier IS NOT NULL GROUP BY binding,identifier
  UNION ALL
  SELECT binding,'coverage',c.category,
         count(*) FILTER (WHERE f.category=c.category),
         count(DISTINCT person_id) FILTER (WHERE f.category=c.category),
         count(DISTINCT identifier) FILTER (WHERE f.category=c.category)
  FROM classified f CROSS JOIN categories c GROUP BY binding,c.category
  UNION ALL
  SELECT binding,'combined','FICT-PAIR',
         count(*) FILTER (WHERE identifier IN ('F02000','F03000')),
         count(DISTINCT person_id) FILTER (WHERE identifier IN ('F02000','F03000')),
         NULL::bigint
  FROM classified GROUP BY binding
),
eligible AS MATERIALIZED (
  SELECT b.*,t.nr,t.np,t.nd,t.nw
  FROM bound b JOIN totals t USING (binding)
  WHERE t.np>=b.k AND t.nd<=b.inventory_limit
    AND NOT EXISTS (SELECT FROM rare r WHERE r.binding=b.binding)
    AND NOT EXISTS (
      SELECT FROM metrics m WHERE m.binding=b.binding AND
        ((m.nr_item>0 AND m.nr_item<b.k) OR (m.np_item>0 AND m.np_item<b.k)
         OR (m.nr_item<t.nr AND t.nr-m.nr_item<b.k)
         OR (m.np_item<t.np AND t.np-m.np_item<b.k))
    )
),
members AS (
  SELECT p.binding,p.person_id FROM profiles p JOIN eligible e USING (binding)
),
overlapping AS (
  SELECT DISTINCT a.binding FROM members a JOIN members b USING (person_id)
  WHERE a.binding<>b.binding
)
SELECT e.source_name AS source,e.field_name AS field,'F-LAB' AS system,'E1' AS edition,
       '2024' AS period,m.section,m.item,
       CASE WHEN e.records_ok THEN m.nr_item END AS records,
       CASE WHEN e.people_ok THEN m.np_item END AS people,
       CASE WHEN e.records_ok THEN e.nr END AS record_denominator,
       CASE WHEN e.people_ok THEN e.np END AS person_denominator,
       m.nd_item AS distinct_codes,
       CASE WHEN m.section='coverage' THEN e.nd END AS distinct_denominator,
       CASE WHEN m.section='coverage' AND e.records_ok THEN e.nw END AS well_formed_records
FROM metrics m JOIN eligible e USING (binding)
-- Every selected and supplied source must be verified. An omitted or failed
-- source cannot prove disjointness with any other source in this request.
WHERE (SELECT count(*) FROM eligible)=(SELECT count(*) FROM pg_temp.i25_code_selection)
  AND (SELECT count(*) FROM eligible)=(SELECT count(*) FROM rule_input)
  AND NOT EXISTS (SELECT FROM pg_temp.i25_code_events x
                  WHERE NOT EXISTS (SELECT FROM eligible y WHERE y.binding=x.binding))
  AND NOT EXISTS (SELECT FROM overlapping)
ORDER BY source,field,section,item;
