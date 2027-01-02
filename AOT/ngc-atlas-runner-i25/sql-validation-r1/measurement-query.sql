-- Internal aggregate rehearsal only. Bind $1 as a text[] of selected fixture
-- IDs. The input and control relations exist only in this temporary schema.
-- No result of this statement authorizes a researcher-facing release.
WITH requested AS (
  SELECT id, count(*) = 1 AS once FROM unnest($1::text[]) r(id) GROUP BY id
), policy AS MATERIALIZED (
  SELECT p.*
  FROM pg_temp.i25_policy p JOIN requested r USING (id)
  WHERE r.once AND r.id ~ '^[a-z][a-z0-9_]{0,47}$'
    AND (SELECT count(*) FROM pg_temp.i25_policy a WHERE a.id=p.id)=1
    AND p.authorized IS TRUE AND p.person_reviewed IS TRUE AND p.complete IS TRUE
    AND p.expected_rows > 0
    AND ((p.contract='fictional-measurement-v2' AND p.expected_rows=280 AND
          p.id IN ('pilot','missing_year','changed_id','shifted_period','changed_owner'))
      OR (p.contract='arithmetic-only-v1' AND p.expected_rows=(
           SELECT count(*) FROM pg_temp.i25_math_probes t WHERE t.id=p.id)))
    AND p.signed IS NOT NULL AND p.zone='Europe/Copenhagen'
    AND current_setting('extra_float_digits')::int >= 1
), expected(unit, scale, shift) AS (
  VALUES ('FICT-U',1::float8,0::float8), ('FICT-V',0.1::float8,1::float8)
), approved AS (
  SELECT u.id
  FROM pg_temp.i25_units u JOIN policy p USING (id) LEFT JOIN expected k USING (unit)
  GROUP BY u.id
  HAVING count(*)=2 AND count(DISTINCT u.unit)=2
    AND bool_and((u.reviewed AND k.unit IS NOT NULL AND u.version='v1'
        AND u.scale=k.scale AND u.shift=k.shift AND u.since=date '2023-01-01'
        AND u.through_day=date '2024-12-31') IS TRUE)
), stamped AS MATERIALIZED (
  SELECT e.*, p.signed,p.expected_rows,p.contract,
    CASE WHEN e.event_utc ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$'
           AND pg_input_is_valid(e.event_utc,'timestamp with time zone')
         THEN e.event_utc::timestamptz END AS instant
  FROM pg_temp.i25_events e JOIN policy p USING (id) JOIN approved USING (id)
), bound AS MATERIALIZED (
  SELECT e.*, (instant AT TIME ZONE 'Europe/Copenhagen')::date AS local_day, u.scale,u.shift
  FROM stamped e LEFT JOIN pg_temp.i25_units u
    ON e.id=u.id AND e.unit=u.unit AND e.unit_version=u.version
    AND (instant AT TIME ZONE 'Europe/Copenhagen')::date BETWEEN u.since AND u.through_day
), eligible AS (
  -- A bad event invalidates the stream. Never drop it to manufacture a valid subset.
  SELECT id FROM bound LEFT JOIN pg_temp.i25_roster roster USING(event_id,person_id,event_utc)
  LEFT JOIN pg_temp.i25_math_probes probe USING(id,event_id,person_id,event_utc)
  GROUP BY id,contract
  HAVING count(*)=max(expected_rows) AND count(*)=count(DISTINCT event_id)
    AND ((contract='arithmetic-only-v1' AND count(probe.event_id)=count(*))
         OR (contract='fictional-measurement-v2' AND count(*)=280 AND count(roster.event_id)=280 AND count(DISTINCT person_id)=100
           AND count(*) FILTER(WHERE extract(year FROM local_day)=2023)=140
           AND count(*) FILTER(WHERE extract(year FROM local_day)=2024)=140))
    AND count(*)=count(DISTINCT (person_id,instant))
    AND bool_and((source='FICT-SOURCE' AND specimen='FICT-SAMPLE' AND method='FICT-METHOD'
        AND context='FICT-BASE' AND context_version='v1'
        AND code=CASE WHEN signed THEN 'FICT-S' ELSE 'FICT-U' END
        AND descriptor=CASE WHEN signed THEN 'Fictional difference' ELSE 'Fictional quantity' END
        AND event_id ~ '^FICT-E[0-9]{4}$' AND person_id ~ '^FICT-P[0-9]{3}$'
        AND event_utc=to_char(instant AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"')
        AND scale IS NOT NULL) IS TRUE)
), tokens AS (
  SELECT id, person_id, local_day, scale, shift, signed,
    nullif(btrim(result,E' \t\n\r'),'') AS token
  FROM bound JOIN eligible USING(id)
), parsed AS (
  SELECT *, token ~ '^[<>]' AS censored,
    CASE WHEN octet_length(token)<=128
       THEN regexp_replace(token,'^[<>]=? *','') END AS number_text
  FROM tokens
), typed AS MATERIALIZED (
  SELECT *, CASE WHEN number_text ~ '^[+-]?([0-9]+([.][0-9]*)?|[.][0-9]+)([Ee][+-]?[0-9]{1,3})?$'
       AND pg_input_is_valid(number_text,'double precision')
    THEN number_text::float8 END AS raw
  FROM parsed
), normalized AS (
  SELECT *, CASE WHEN raw=0 OR abs(raw) >= 2.2250738585072014e-308::float8/scale
                 THEN raw*scale+shift END AS x
  FROM typed
), expanded AS MATERIALIZED (
  SELECT id, period, person_id, x, scale<>1 OR shift<>0 AS converted,
    CASE WHEN token IS NULL THEN 'missing'
         WHEN raw=-999 AND NOT censored THEN 'sentinel'
         WHEN x IS NULL OR (NOT signed AND (raw<0 OR x<0)) THEN 'invalid'
         WHEN censored THEN 'censored' ELSE 'valid' END AS state
  FROM normalized CROSS JOIN LATERAL
    (VALUES ('overall'),(to_char(local_day,'YYYY'))) periods(period)
), totals AS (
  SELECT id,period, count(*) AS n_total, count(*) FILTER(WHERE state='valid') AS n_readings,
    count(DISTINCT person_id) FILTER(WHERE state='valid') AS n_people,
    count(*) FILTER(WHERE state='missing') AS n_missing,
    count(*) FILTER(WHERE state='censored') AS n_censored,
    count(*) FILTER(WHERE state='sentinel') AS n_sentinel,
    count(*) FILTER(WHERE state='invalid') AS n_invalid,
    count(*) FILTER(WHERE state='valid' AND converted) AS n_converted
  FROM expanded GROUP BY id,period
), visits AS MATERIALIZED (
  SELECT id,period,person_id,x,
    row_number() OVER (PARTITION BY id,period,person_id ORDER BY x) AS pos,
    count(*) OVER (PARTITION BY id,period,person_id) AS n
  FROM expanded WHERE state='valid'
), observations AS MATERIALIZED (
  SELECT id,period,person_id,'reading'::text AS basis,x FROM visits
  UNION ALL
  -- Keep binary64 through the middle-rank calculation and the band test.
  -- Averaging shortest decimal strings can cross a band boundary. Halving
  -- each endpoint first also avoids overflowing a sum of two large readings.
  SELECT id,period,person_id,'person_median',
    CASE WHEN min(x)=max(x) THEN min(x) ELSE min(x)*0.5::float8+max(x)*0.5::float8 END
  FROM visits WHERE pos IN ((n+1)/2,(n+2)/2)
  GROUP BY id,period,person_id
), ranked AS (
  SELECT id,period,basis,x,
    row_number() OVER (PARTITION BY id,period,basis ORDER BY x)-1 AS pos,
    count(*) OVER (PARTITION BY id,period,basis) AS n
  FROM observations
), quantiles AS (
  -- R type 7. Quarter ranks have integer weights in fourths.
  SELECT id,period,basis,q,sum(x*((4-abs(4*pos-(n-1)*q))*0.25::float8)) AS value
  FROM ranked CROSS JOIN (VALUES (1),(2),(3)) probs(q)
  WHERE abs(4*pos-(n-1)*q)<4
  GROUP BY id,period,basis,q
), scores AS MATERIALIZED (
  SELECT id,period,basis,max(value) FILTER (WHERE q=1) AS q1,
    max(value) FILTER (WHERE q=2) AS median,max(value) FILTER (WHERE q=3) AS q3
  FROM quantiles GROUP BY id,period,basis
), accepted AS (
  SELECT id FROM eligible EXCEPT
  -- Use decimal range checking solely to guard against subtraction overflow.
  SELECT id FROM scores WHERE q3::text::numeric-q1::text::numeric>1.7976931348623157e308::numeric
), band_counts AS (
  SELECT id,period,basis,
    CASE WHEN x<0 THEN 'B1' WHEN x<20 THEN 'B2' WHEN x<50 THEN 'B3' ELSE 'B4' END AS band,
    count(*) AS band_n,count(DISTINCT person_id) AS band_people
  FROM observations GROUP BY id,period,basis,band
), aggregates AS (
  SELECT id,period,basis,band,CASE WHEN basis='reading' THEN n_readings ELSE n_people END AS n,
    n_total,n_readings,n_people,n_missing,n_censored,n_sentinel,n_invalid,n_converted,
    q1,median,q3,q3-q1 AS iqr,
    coalesce(band_n,0) AS band_n,coalesce(band_people,0) AS band_people
  FROM totals JOIN accepted USING(id)
  CROSS JOIN (VALUES ('reading'),('person_median')) bases(basis)
  CROSS JOIN (VALUES ('B1'),('B2'),('B3'),('B4')) groups(band)
  LEFT JOIN scores USING(id,period,basis) LEFT JOIN band_counts USING(id,period,basis,band)
)
SELECT r.id, CASE WHEN a.id IS NULL THEN 'ineligible' ELSE 'complete' END AS status,
       period,basis,band,n,n_total,n_readings,n_people,n_missing,n_censored,n_sentinel,n_invalid,n_converted,
       q1,median,q3,iqr,band_n,band_people
FROM requested r LEFT JOIN aggregates a USING(id)
ORDER BY id,period,basis,band;
