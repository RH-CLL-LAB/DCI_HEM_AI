-- Build fixed temporary mock relations from the independent baseline inputs.
-- All extra cases use the same event contract. Only the harness performs writes.
CREATE TEMP TABLE i25_events AS
WITH additional(id,tokens) AS (VALUES
 ('numeric_limits', ARRAY[' 1e-2 ',E'\t-999.00\r','<1e999','1e-999','1e309','1e-309','0e+99','-0.8','1e-4',
                 '> 10','-1.','NaN','0x12',repeat('1',129),NULL]),
 ('overflow_width', ARRAY['-1e308','-1e308','1e308','1e308']),
 ('median_edge', ARRAY['19.999999999999996','20']),
 ('sentinel_width', ARRAY[' -'||repeat('0',124)||'999 ','-'||repeat('0',125)||'999','-'||repeat('0',130)||'999']),
 ('signed_delta',ARRAY['-110','-10','190','490']),
 ('unsigned_delta',ARRAY['-110','-10','190','490']),
 ('two_years',ARRAY['10','20','30','50']),
 ('valid_dates',ARRAY['10','20'])
), rejects AS (
 SELECT id,ARRAY['10','20'] AS tokens
 FROM unnest(ARRAY['wrong_source','wrong_code','wrong_descriptor','wrong_specimen','wrong_method',
   'wrong_context','context_version','missing_context','bad_person','bad_id','missing_id','invalid_time',
   'local_text','hour_24','before_window','bad_scale','bad_offset','bad_policy','unreviewed_key',
   'missing_policy','duplicate_policy','incomplete','truncated','extra_events','duplicate_unit',
   'missing_unit','unknown_zone','unsigned_policy','wrong_contract','no_authority','wrong_window']) r(id)
), cases AS (
 SELECT * FROM additional UNION ALL SELECT * FROM rejects
), combined AS (
 SELECT scenario AS id,i,who,to_char(instant AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"') AS stamp,
        unit,version,raw FROM pg_temp.events
 UNION ALL
 SELECT id,i,CASE WHEN id IN ('two_years','median_edge') THEN 1 ELSE i END,
   CASE WHEN id='median_edge' THEN (ARRAY['2023-02-01T12:00:00Z','2023-02-02T12:00:00Z'])[i]
        WHEN id='valid_dates' THEN (ARRAY['2022-12-31T23:00:00Z','2024-12-31T22:59:59Z'])[i]
        WHEN id='two_years' THEN (ARRAY['2023-01-01T10:00:00Z','2023-06-30T10:00:00Z',
          '2023-12-31T23:00:00Z','2024-01-01T10:00:00Z'])[i]
        ELSE '2023-03-01T12:00:00Z' END,
   CASE WHEN id IN ('signed_delta','unsigned_delta') THEN 'FICT-V' ELSE 'FICT-U' END,
   'v1',tokens[i]
 FROM cases CROSS JOIN LATERAL generate_subscripts(tokens,1) ord(i)
)
SELECT id,'FICT-SOURCE'::text AS source,
       CASE WHEN id IN ('unsigned','unsigned_delta') THEN 'FICT-U' ELSE 'FICT-S' END AS code,
       CASE WHEN id IN ('unsigned','unsigned_delta') THEN 'Fictional quantity' ELSE 'Fictional difference' END AS descriptor,
       'FICT-SAMPLE'::text AS specimen,'FICT-METHOD'::text AS method,'FICT-BASE'::text AS context,
       'v1'::text AS context_version,'FICT-P'||lpad(who::text,3,'0') AS person_id,
       'FICT-E'||lpad(i::text,4,'0') AS event_id,stamp AS event_utc,unit,version AS unit_version,raw AS result
FROM combined;

-- The baseline roster is generated independently of the mutable event table.
-- No observation values enter the control roster. Only snapshot cases have
-- a population claim. Literal mathematical probes exercise the arithmetic.
CREATE TEMP TABLE i25_roster AS
SELECT 'FICT-E'||lpad(i::text,4,'0') AS event_id, 'FICT-P'||lpad(who::text,3,'0') AS person_id,
       to_char(instant AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"') AS event_utc
FROM pg_temp.events WHERE scenario='pilot';
-- Freeze a separate manifest for the tiny arithmetic unit tests BEFORE
-- adding any snapshot cases. Never confer a snapshot claim on these probes.
CREATE TEMP TABLE i25_math_probes AS
SELECT id,event_id,person_id,event_utc FROM pg_temp.i25_events WHERE id<>'pilot';
INSERT INTO pg_temp.i25_events
SELECT t.id,e.source,e.code,e.descriptor,e.specimen,e.method,e.context,e.context_version,
       e.person_id,e.event_id,e.event_utc,e.unit,e.unit_version,e.result
FROM pg_temp.i25_events e CROSS JOIN
 (VALUES ('missing_year'),('changed_id'),('shifted_period'),('changed_owner')) t(id)
WHERE e.id='pilot';
DELETE FROM pg_temp.i25_events WHERE id='missing_year' AND left(event_utc,4)='2024';
UPDATE pg_temp.i25_events SET event_id='FICT-E9001' WHERE id='changed_id' AND event_id='FICT-E0001';
UPDATE pg_temp.i25_events SET person_id=CASE event_id WHEN 'FICT-E0001' THEN 'FICT-P002' ELSE 'FICT-P001' END
 WHERE id='changed_owner' AND event_id IN ('FICT-E0001','FICT-E0002');
UPDATE pg_temp.i25_events SET event_utc=CASE event_id WHEN 'FICT-E0001' THEN '2024-02-01T12:00:00Z' ELSE '2023-02-01T12:00:00Z' END
 WHERE id='shifted_period' AND event_id IN ('FICT-E0001','FICT-E0041');
CREATE TEMP TABLE i25_policy AS
SELECT id, CASE WHEN id IN (SELECT id FROM pg_temp.i25_math_probes) THEN 'arithmetic-only-v1'
           ELSE 'fictional-measurement-v2' END AS contract, id NOT IN ('unsigned','unsigned_delta') AS signed,
       'Europe/Copenhagen'::text AS zone, TRUE AS authorized, TRUE AS complete, TRUE AS person_reviewed,
       count(*) AS expected_rows FROM pg_temp.i25_events GROUP BY id;
CREATE TEMP TABLE i25_units AS
SELECT id,unit,'v1'::text AS version,scale,shift,TRUE AS reviewed,
       date '2023-01-01' AS since,date '2024-12-31' AS through_day
FROM pg_temp.i25_policy CROSS JOIN
 (VALUES ('FICT-U',1::float8,0::float8),('FICT-V',0.1::float8,1::float8)) u(unit,scale,shift);

UPDATE pg_temp.i25_events SET
 source=CASE WHEN id='wrong_source' THEN 'other' ELSE source END,
 code=CASE WHEN id='wrong_code' THEN 'FICT-U' ELSE code END,
 descriptor=CASE WHEN id='wrong_descriptor' THEN 'Fictional quantity' ELSE descriptor END,
 specimen=CASE WHEN id='wrong_specimen' THEN 'other' ELSE specimen END,
 method=CASE WHEN id='wrong_method' THEN 'other' ELSE method END,
 context=CASE WHEN id='wrong_context' THEN 'other' WHEN id='missing_context' THEN NULL ELSE context END,
 context_version=CASE WHEN id='context_version' THEN 'v2' ELSE context_version END,
 person_id=CASE WHEN id='bad_person' THEN 'FICT-P1' ELSE person_id END,
 event_utc=CASE id WHEN 'invalid_time' THEN '2023-02-29T00:00:00Z'
                   WHEN 'local_text' THEN '2023-04-04T10:00:00+02'
                   WHEN 'hour_24' THEN '2023-02-28T24:00:00Z'
                   WHEN 'before_window' THEN '2022-12-31T22:59:59Z' ELSE event_utc END,
 event_id=CASE WHEN id='bad_id' THEN 'E-2' WHEN id='missing_id' THEN NULL ELSE event_id END
WHERE event_id='FICT-E0002';

UPDATE pg_temp.i25_units SET
 reviewed=id<>'unreviewed',
 scale=CASE WHEN id='bad_scale' THEN 0.01 ELSE scale END,
 shift=CASE WHEN id='bad_offset' THEN 0 ELSE shift END,
 since=CASE WHEN id='wrong_window' THEN date '2022-01-01' ELSE since END
WHERE unit='FICT-V';
INSERT INTO pg_temp.i25_units SELECT * FROM pg_temp.i25_units WHERE id='duplicate_unit' AND unit='FICT-U';
DELETE FROM pg_temp.i25_units WHERE id='missing_unit' AND unit='FICT-V';
UPDATE pg_temp.i25_policy SET
 authorized=CASE id WHEN 'bad_policy' THEN NULL WHEN 'no_authority' THEN FALSE ELSE TRUE END,
 person_reviewed=id<>'unreviewed_key',
 complete=id<>'incomplete',
 signed=CASE id WHEN 'unsigned_policy' THEN FALSE ELSE signed END,
 contract=CASE id WHEN 'wrong_contract' THEN 'other' ELSE contract END,
 zone=CASE id WHEN 'unknown_zone' THEN 'UTC' ELSE zone END,
 expected_rows=CASE id WHEN 'truncated' THEN 3 WHEN 'extra_events' THEN 1 ELSE expected_rows END;
INSERT INTO pg_temp.i25_policy SELECT * FROM pg_temp.i25_policy WHERE id='duplicate_policy';
DELETE FROM pg_temp.i25_policy WHERE id='missing_policy';
