-- Exact local reference lookup, limited to the validated I25 project release.
-- validate-reference.mjs pins and loads the temporary inputs in one session.
-- This statement accepts public vocabulary probes only. Never pass observations.
-- Invalid system, edition and empty code are represented by invalid_request.
-- DK-PATO includes both date endpoints. IFCC-NPU is an undated snapshot.
WITH accepted AS (
  SELECT 1 AS ok FROM pg_temp.i25_reference_receipt
  HAVING count(*)=1 AND bool_and((
    manifest_sha='55909c97c233fffcce4965a30c2256dc6aa511bb92887aedffee059f5fcd1dae'
    AND definitions_sha='069f80721588a79ccf25e32f2207527de85687f39fd30be4fd273aa8345d4703'
    AND decision_sha='929c54222800d996856135c87360a6b5a68c8d7781b570c37c312591063b7d1e'
  ) IS TRUE)
),
requests AS (
  SELECT q.*,
    ((q.system,q.edition) IN (('IFCC-NPU','ifcc-retrieved-2027-01-02'),
                            ('DK-PATO','patoSnoMed-2027-01')) AND q.code<>'') IS TRUE AS allowed
  FROM pg_temp.i25_reference_probes q CROSS JOIN accepted
),
matched AS (
  SELECT q.probe, count(d.source_row) AS known,
         count(d.source_row) FILTER (WHERE
           (q.system='IFCC-NPU' AND q.day IS NULL) OR
           (q.system='DK-PATO' AND q.day BETWEEN d.valid_from AND d.valid_to)) AS candidates,
         min(d.source_row) FILTER (WHERE
           (q.system='IFCC-NPU' AND q.day IS NULL) OR
           (q.system='DK-PATO' AND q.day BETWEEN d.valid_from AND d.valid_to)) AS selected
  FROM requests q LEFT JOIN pg_temp.i25_reference_rows d
    ON q.allowed AND d.system=q.system AND d.edition=q.edition AND d.code=q.code
  GROUP BY q.probe
),
decisions AS (
  SELECT q.*,m.selected,
    CASE WHEN NOT q.allowed THEN 'invalid_request'
         WHEN q.system='IFCC-NPU' AND q.code='NPU63013' THEN 'retired_in_labterm'
         WHEN m.known=0 THEN 'unresolved'
         WHEN q.system='IFCC-NPU' AND q.day IS NOT NULL THEN 'snapshot_only'
         WHEN q.system='DK-PATO' AND q.day IS NULL THEN 'date_required'
         WHEN m.candidates=0 THEN 'outside_interval'
         WHEN m.candidates<>1 THEN 'ambiguous'
         ELSE 'defined' END AS state
  FROM requests q JOIN matched m USING (probe)
)
SELECT q.probe,q.system,q.edition,q.code,q.state,'' AS reason,
       coalesce(r.source_row::text,'') AS source_row,
       coalesce(to_char(r.valid_from,'YYYY-MM-DD'),'') AS "start",
       coalesce(to_char(r.valid_to,'YYYY-MM-DD'),'') AS "end",
       coalesce(r.label,'') AS label,coalesce(r.full_label,'') AS "full",
       coalesce(r.axis,'') AS axis,coalesce(r.unit,'') AS unit,coalesce(r.context,'') AS context,
       CASE WHEN r.system='DK-PATO' AND r.code='FE14K0' AND r.source_row=797 THEN 'project_confirmed_short_text'
            WHEN r.system='IFCC-NPU' AND length(r.code)=7 THEN 'literal_short_identifier'
            WHEN r.context='yes' THEN 'context_required'
            ELSE '' END AS warning,
       'not_collected' AS observation, 'unapproved' AS local_mapping,coalesce(r.notice,'') AS notice
FROM decisions q LEFT JOIN pg_temp.i25_reference_rows r
  ON q.state='defined' AND q.system=r.system AND q.edition=r.edition
     AND q.code=r.code AND q.selected=r.source_row
ORDER BY q.probe;
