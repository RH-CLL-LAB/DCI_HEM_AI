-- S01
SELECT COUNT(*), COUNT(DISTINCT member)
FROM attendance WHERE trim(member) <> '';
-- S02
WITH counts AS (
  SELECT member, COUNT(*) AS n FROM attendance
  WHERE trim(member) <> '' GROUP BY member
)
SELECT COUNT(*), SUM(n) FROM counts WHERE n >= 2;
-- S03
WITH accepted AS (
  SELECT code, MIN(member) AS chosen FROM contact
  GROUP BY code HAVING COUNT(DISTINCT member)=1
  AND COUNT(*)=COUNT(NULLIF(trim(member),''))
)
SELECT COUNT(*), COUNT(DISTINCT chosen)
FROM visit JOIN accepted USING(code);
-- S04
WITH accepted AS (
  SELECT code, MIN(member) AS chosen FROM contact
  GROUP BY code HAVING COUNT(DISTINCT member)=1
  AND COUNT(*)=COUNT(NULLIF(trim(member),''))
)
SELECT event FROM visit v LEFT JOIN accepted USING(code)
WHERE (chosen IS NOT NULL AND (NULLIF(trim(alternate),'') IS NULL OR alternate = chosen))
   OR (NULLIF(trim(v.code),'') IS NULL AND NULLIF(trim(alternate),'') IS NOT NULL)
ORDER BY event;
-- S05
WITH eligible AS (
  SELECT member, event,
         ROW_NUMBER() OVER (PARTITION BY member ORDER BY day DESC, event) AS pos
  FROM practice WHERE day BETWEEN -14 AND -1
)
SELECT member, event FROM eligible WHERE pos=1 ORDER BY member;
-- S06
SELECT member, MIN(day) FROM game
WHERE day > 0 AND day <= 90 AND day <= end_day
GROUP BY member ORDER BY member;
-- S07
SELECT team FROM by_team
WHERE (present=0 OR present>=5)
  AND (total=present OR total-present>=5)
ORDER BY team;
-- S08
SELECT route FROM permission
WHERE measured=1 AND authorised=1 AND same_store=1 AND window_reviewed=1
ORDER BY route;
