CREATE TEMP TABLE normalized AS
SELECT *, try_cast(filed AS DATE) AS filed_date, try_cast(issued AS DATE) AS issued_date,
       lower(trim(status)) AS status_key
FROM observations;

CREATE TEMP TABLE applications AS
WITH verdicts AS (
    SELECT
        permit_key,
        min(filed_date) AS filed_date,
        min(permit_type) AS permit_type,
        min(issued_date) AS issued_date,
        count(DISTINCT filed_date) AS date_variants,
        count(DISTINCT permit_type) AS type_variants,
        count(DISTINCT issued_date) AS issue_variants,
        count(*) AS source_rows,
        count(DISTINCT source) AS sources,
        count(*) FILTER (WHERE filed_date IS NULL OR permit_type IS NULL OR permit_type = '') AS bad_identity,
        count(*) FILTER (WHERE issued IS NOT NULL AND issued <> '' AND issued_date IS NULL) AS malformed_issue,
        count(*) FILTER (WHERE status_key IN ('cancelled','canceled','refused','abandoned')) AS terminal,
        count(*) FILTER (WHERE source = 'active' AND status_key IN (
            'under review','application on hold','application received','application acceptable',
            'response received','deficiency notice issued','ready for issuance',
            'issuance pending','examiner''s notice sent','forwarded for issuance'
        )) AS still_open
    FROM normalized
    WHERE permit_key IS NOT NULL AND permit_key <> ''
    GROUP BY permit_key
)
SELECT *,
    CASE
        WHEN bad_identity > 0 OR date_variants <> 1 OR type_variants <> 1 THEN 'identity_conflict'
        WHEN filed_date + INTERVAL 90 DAY > study_as_of THEN 'immature'
        WHEN malformed_issue > 0 OR issue_variants > 1 OR issued_date < filed_date OR issued_date > study_as_of THEN 'unknown'
        WHEN issued_date <= filed_date + INTERVAL 90 DAY THEN 'within_90'
        WHEN issued_date IS NOT NULL THEN 'after_90'
        WHEN terminal > 0 AND still_open = 0 THEN 'closed_without_issue'
        WHEN still_open > 0 AND terminal = 0 THEN 'open_without_issue'
        ELSE 'unknown'
    END AS outcome
FROM verdicts CROSS JOIN study;
