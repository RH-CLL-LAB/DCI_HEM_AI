-- Local PGlite session. All test inputs are created in PostgreSQL.
-- No runner rows or file tables are imported.
SET TIME ZONE 'UTC';

CREATE TEMP TABLE codes AS
WITH fixture AS (
  SELECT scenario, i,
    CASE WHEN i<=600 THEN 1+(i-1)%100
         WHEN i<=850 THEN i-550 ELSE i-800 END
      + CASE WHEN scenario='second' THEN 300 ELSE 0 END AS who,
    CASE WHEN scenario='residual' AND i<=6 THEN
           (ARRAY[NULL,' ','F02000|F03000','not-code','F99999',' F02000 '])[i]
         WHEN i<=600 THEN 'F02000' ELSE 'F03000' END AS raw
  FROM generate_series(1,1000) AS s(i)
  CROSS JOIN (VALUES ('base'),('second'),('residual')) AS cases(scenario)
), cleaned AS (SELECT scenario, i, who, nullif(btrim(raw),'') AS code FROM fixture)
SELECT *,
  CASE WHEN code IS NULL THEN 'missing'
       WHEN code ~ '[,;|]' THEN 'multiple'
       WHEN code !~ '^F[0-9]{4,5}$' THEN 'malformed'
       WHEN code='F02000' THEN 'locally_grouped'
       WHEN code='F03000' THEN 'reference_only'
       ELSE 'unrecognised' END AS category,
  coalesce(code ~ '^F[0-9]{4,5}$',false) AS well_formed
FROM cleaned;

CREATE TEMP VIEW code_counts AS
SELECT scenario, item, count(*) FILTER (WHERE member) AS records,
       count(DISTINCT who) FILTER (WHERE member) AS people,
       count(*) AS record_denominator, count(DISTINCT who) AS person_denominator
FROM codes
CROSS JOIN LATERAL (VALUES
 ('F02000',code='F02000'), ('F03000',code='F03000'), ('pair',code IN ('F02000','F03000'))
) AS members(item,member)
GROUP BY scenario,item;

CREATE TEMP VIEW coverage AS
SELECT scenario, groups.label AS category,
       count(*) FILTER (WHERE category=label) AS records,
       count(DISTINCT who) FILTER (WHERE category=label) AS people,
       count(*) AS record_denominator, count(DISTINCT who) AS person_denominator,
       count(DISTINCT code) FILTER (WHERE well_formed AND category=label) AS distinct_codes,
       count(DISTINCT code) FILTER (WHERE well_formed) AS distinct_denominator,
       count(*) FILTER (WHERE well_formed) AS well_formed_records
FROM codes
CROSS JOIN (VALUES ('missing'),('multiple'),('malformed'),('unrecognised'),
                  ('reference_only'),('locally_grouped')) AS groups(label)
GROUP BY scenario, groups.label;

-- The first 80 people contribute one reading, another 20 contribute ten each.
-- Non-pilot inputs use literal arrays and deterministic fictional dates.
CREATE TEMP TABLE events AS
WITH fixture AS (
  SELECT scenario,i, CASE WHEN i<=80 THEN i ELSE 81+(i-81)/10 END AS who,
    CASE WHEN i=1 AND scenario='boundary' THEN timestamptz '2023-12-31T23:00:00Z'
         ELSE make_timestamptz(
          CASE WHEN i<=40 OR (i>80 AND (i-81)%10<5) THEN 2023 ELSE 2024 END,
          2,CASE WHEN i<=80 THEN 1 ELSE 1+(i-81)%10 END,12,0,0,'UTC') END AS instant,
    CASE WHEN i<=80 THEN 'FICT-U' ELSE 'FICT-V' END AS unit,
    CASE WHEN i<=80 THEN '10' ELSE '390' END AS raw
  FROM generate_series(1,280) AS s(i)
  CROSS JOIN (VALUES ('pilot'),('boundary')) AS p(scenario)
), inputs(scenario, tokens) AS (VALUES
  ('signed',ARRAY['-10','-4']),
  ('affine',ARRAY['-110','-999.00','-9.99E2']),
  ('mixed',ARRAY['30','90','390']),
  ('pooled',ARRAY['10','90','390']),
  ('fractional',ARRAY['1','3','7','9']),
  ('exclusions',ARRAY[NULL,' ','<2','>=0.1','-999.00','-9.99E2','token','50','0e1','-10','<typo','20']),
  ('unsigned',ARRAY['-10','0','25']),
  ('empty_valid',ARRAY[NULL,NULL,NULL,NULL]::text[]),
  ('uneven',ARRAY['-8','90','0','40','9','16','190','10','590'])
), other AS (
  SELECT scenario,i,
    CASE WHEN scenario IN ('affine','mixed','pooled') THEN 1
         WHEN scenario='uneven' THEN (ARRAY[1,1,1,2,2,3,4,4,4])[i]
         ELSE i END AS who,
    make_timestamptz(CASE WHEN scenario='pooled' AND i=3 THEN 2024 ELSE 2023 END,
      CASE WHEN scenario IN ('mixed','pooled') THEN 4 WHEN scenario='uneven' THEN 3 ELSE 2 END,
      CASE WHEN scenario IN ('mixed','pooled','uneven','affine') THEN i ELSE 1 END,
      CASE WHEN scenario IN ('mixed','pooled') THEN 10 ELSE 12 END,0,0,'UTC') AS instant,
    CASE WHEN scenario='affine' OR (scenario IN ('mixed','pooled') AND i>1)
          OR (scenario='uneven' AND i IN (2,4,7,9)) THEN 'FICT-V' ELSE 'FICT-U' END AS unit,
    tokens[i] AS raw
  FROM inputs CROSS JOIN LATERAL generate_subscripts(tokens,1) s(i)
), bad AS (
  SELECT scenario, CASE WHEN scenario='duplicate_event' THEN 1 ELSE i END AS i,
         CASE WHEN scenario='duplicate_visit' THEN 1 ELSE i END AS who,
         CASE WHEN scenario='outside' AND i=2 THEN timestamptz '2024-12-31T23:00:00Z'
              ELSE timestamptz '2023-02-01T12:00:00Z' END AS instant,
         CASE WHEN i=2 AND scenario='unknown_unit' THEN 'FICT-UNVERIFIED'
              WHEN i=2 AND scenario='unreviewed' THEN 'FICT-V' ELSE 'FICT-U' END AS unit,
         CASE WHEN i=2 AND scenario='unreviewed' THEN '390' ELSE '10' END AS raw
  FROM (VALUES ('unknown_unit'),('wrong_version'),('outside'),('duplicate_event'),
               ('duplicate_visit'),('unreviewed')) p(scenario) CROSS JOIN generate_series(1,2) s(i)
), everything AS (
  SELECT * FROM fixture UNION ALL SELECT * FROM other UNION ALL SELECT * FROM bad
)
SELECT *, CASE WHEN scenario='wrong_version' AND i=2 THEN 'v2' ELSE 'v1' END AS version,
          (instant AT TIME ZONE 'Europe/Copenhagen')::date AS local_day
FROM everything;

-- A missing reviewed unit/date/version binding invalidates the entire stream.
CREATE TEMP TABLE bound AS
WITH rules(unit,version,scale,shift) AS (
  VALUES ('FICT-U','v1',1.0::float8,0.0::float8), ('FICT-V','v1',0.1::float8,1.0::float8)
)
SELECT e.*,r.scale,r.shift
FROM events e LEFT JOIN rules r ON e.unit=r.unit AND e.version=r.version
 AND e.local_day BETWEEN date '2023-01-01' AND date '2024-12-31'
 AND NOT (e.scenario='unreviewed' AND r.unit='FICT-V');

CREATE TEMP TABLE checks AS
SELECT scenario, CASE WHEN count(*)=count(scale)
        AND count(*)=count(DISTINCT i)
        AND count(*)=count(DISTINCT (who,instant))
     THEN 'complete' ELSE 'ineligible' END AS status
FROM bound GROUP BY scenario;

-- This numeric grammar is tested only on the bounded fixture strings below.
-- Classify the raw sentinel before the scale and offset are applied.
CREATE TEMP TABLE expanded AS
WITH cleaned AS (
 SELECT b.*, nullif(btrim(raw),'') AS token
 FROM bound b JOIN checks c USING (scenario) WHERE c.status='complete'
), parsed AS (
 SELECT *,token ~ '^[<>]' AS censored,
   CASE WHEN token ~ '^([<>]=? *)?[+-]?([0-9]+([.][0-9]*)?|[.][0-9]+)([Ee][+-]?[0-9]{1,3})?$'
     THEN regexp_replace(token,'^[<>]=? *','')::float8 END AS value
 FROM cleaned
), scored AS (
 SELECT *,value*scale+shift AS normalized,
  CASE WHEN token IS NULL THEN 'missing'
       WHEN value IS NULL THEN 'invalid'
       WHEN value=-999 AND NOT censored THEN 'sentinel'
       WHEN scenario='unsigned' AND (value<0 OR value*scale+shift<0) THEN 'invalid'
       WHEN censored THEN 'censored' ELSE 'valid' END AS state
 FROM parsed
)
SELECT scenario,period,who,state,normalized AS x,(scale<>1 OR shift<>0) AS converted
FROM scored CROSS JOIN LATERAL (VALUES ('overall'),(to_char(local_day,'YYYY'))) periods(period);

CREATE TEMP TABLE observations AS
SELECT scenario,period,'reading'::text AS basis,who,x FROM expanded WHERE state='valid'
UNION ALL
SELECT scenario,period,'person_median',who,percentile_cont(0.5) WITHIN GROUP (ORDER BY x)
FROM expanded WHERE state='valid' GROUP BY scenario,period,who;

CREATE TEMP TABLE totals AS
SELECT scenario,period,basis,
 count(*) AS n_total, count(*) FILTER (WHERE state='valid') AS n_readings,
 count(DISTINCT who) FILTER (WHERE state='valid') AS n_people,
 count(*) FILTER (WHERE state='missing') AS n_missing,
 count(*) FILTER (WHERE state='censored') AS n_censored,
 count(*) FILTER (WHERE state='sentinel') AS n_sentinel,
 count(*) FILTER (WHERE state='invalid') AS n_invalid,
 count(*) FILTER (WHERE state='valid' AND converted) AS n_converted
FROM expanded CROSS JOIN (VALUES ('reading'),('person_median')) v(basis)
GROUP BY scenario,period,basis;

CREATE TEMP VIEW scores AS
WITH quantiles AS (
 SELECT scenario,period,basis,count(*) AS n,
        percentile_cont(0.25) WITHIN GROUP (ORDER BY x) AS q1,
        percentile_cont(0.50) WITHIN GROUP (ORDER BY x) AS median,
        percentile_cont(0.75) WITHIN GROUP (ORDER BY x) AS q3
 FROM observations GROUP BY scenario,period,basis
)
SELECT scenario,period,basis,coalesce(n,0) AS n,n_total,n_readings,n_people,
       n_missing,n_censored,n_sentinel,n_invalid,n_converted,q1,median,q3,q3-q1 AS iqr
FROM totals LEFT JOIN quantiles USING (scenario,period,basis);

CREATE TEMP VIEW bands AS
WITH banded AS (
  SELECT *, CASE WHEN x<0 THEN 'B1' WHEN x<20 THEN 'B2'
                 WHEN x<50 THEN 'B3' ELSE 'B4' END AS band
  FROM observations
)
SELECT scenario,period,basis,band,count(x) AS n,count(DISTINCT who) AS n_people
FROM totals CROSS JOIN (VALUES ('B1'),('B2'),('B3'),('B4')) groups(band)
LEFT JOIN banded USING (scenario,period,basis,band)
GROUP BY scenario,period,basis,band;
