------------------------------------------------------
-- DATA WAREHOUSE SCHEMA (Star Schema)
------------------------------------------------------
-- DIM: Time dimension

DROP TABLE IF EXISTS dim_time CASCADE;

CREATE TABLE dim_time (
    date_id DATE PRIMARY KEY,
    year INTEGER,
    month INTEGER,
    day INTEGER,
    quarter INTEGER,
    day_of_week INTEGER,
    day_name VARCHAR(10),
    month_name VARCHAR(10)
);

INSERT INTO dim_time (date_id, year, month, day, quarter, day_of_week, day_name, month_name)
SELECT
    d::DATE AS date_id,
    EXTRACT(YEAR FROM d) AS year,
    EXTRACT(MONTH FROM d) AS month,
    EXTRACT(DAY FROM d) AS day,
    EXTRACT(QUARTER FROM d) AS quarter,
    EXTRACT(DOW FROM d) AS day_of_week,
    TRIM(TO_CHAR(d, 'Day')) AS day_name,
    TRIM(TO_CHAR(d, 'Month')) AS month_name
FROM generate_series('2022-01-01'::DATE, '2026-12-31'::DATE, '1 day'::INTERVAL) d
ON CONFLICT (date_id) DO NOTHING;

------------------------------------------------------
-- DIM: Patient
------------------------------------------------------
DROP MATERIALIZED VIEW IF EXISTS dim_patient CASCADE;

CREATE MATERIALIZED VIEW dim_patient AS
SELECT
    patient_id,
    patient_external_id,
    age,
    sex,
    location,
    CASE
        WHEN age < 18 THEN 'Child'
        WHEN age BETWEEN 18 AND 64 THEN 'Adult'
        ELSE 'Senior'
    END AS age_group,
    created_at
FROM patients;

CREATE INDEX IF NOT EXISTS idx_dim_patient_age_group ON dim_patient(age_group);
CREATE INDEX IF NOT EXISTS idx_dim_patient_sex ON dim_patient(sex);

------------------------------------------------------
-- DIM: Facility
------------------------------------------------------
DROP MATERIALIZED VIEW IF EXISTS dim_facility CASCADE;

CREATE MATERIALIZED VIEW dim_facility AS
SELECT
    facility_id,
    name,
    city,
    country,
    created_at
FROM facilities;

CREATE INDEX IF NOT EXISTS idx_dim_facility_country ON dim_facility(country);

------------------------------------------------------
-- DIM: Procedure
------------------------------------------------------
DROP MATERIALIZED VIEW IF EXISTS dim_procedure CASCADE;

CREATE MATERIALIZED VIEW dim_procedure AS
SELECT
    procedure_id,
    modality,
    projection,
    body_part,
    image_id,
    series_id,
    created_at
FROM procedures;

CREATE INDEX IF NOT EXISTS idx_dim_procedure_modality ON dim_procedure(modality);
CREATE INDEX IF NOT EXISTS idx_dim_procedure_projection ON dim_procedure(projection);

------------------------------------------------------
-- DIM: Diagnosis
------------------------------------------------------
DROP MATERIALIZED VIEW IF EXISTS dim_diagnosis CASCADE;

CREATE MATERIALIZED VIEW dim_diagnosis AS
SELECT
    diagnosis_id,
    code,
    description,
    severity,
    location,
    source,
    created_at
FROM diagnoses;

CREATE INDEX IF NOT EXISTS idx_dim_diagnosis_description ON dim_diagnosis(description);
CREATE INDEX IF NOT EXISTS idx_dim_diagnosis_severity ON dim_diagnosis(severity);
CREATE INDEX IF NOT EXISTS idx_dim_diagnosis_location ON dim_diagnosis(location);
CREATE INDEX IF NOT EXISTS idx_dim_diagnosis_source ON dim_diagnosis(source);


------------------------------------------------------
-- FACT: Encounters (main fact table)
------------------------------------------------------
DROP MATERIALIZED VIEW IF EXISTS fact_encounters CASCADE;

CREATE MATERIALIZED VIEW fact_encounters AS
SELECT
    e.encounter_id,
    e.patient_id,
    e.facility_id,
    ed.diagnosis_id,
    p.procedure_id,
    e.encounter_date AS date_id,
    e.status AS encounter_status,
    e.encounter_type,
    p.modality,
    p.projection,
    p.body_part,
    dd.severity AS diagnosis_severity,
    dd.location AS diagnosis_location,
    dd.source AS diagnosis_source
FROM encounters e
JOIN procedures p ON e.encounter_id = p.encounter_id
JOIN encounter_diagnoses ed ON e.encounter_id = ed.encounter_id
JOIN diagnoses dd ON ed.diagnosis_id = dd.diagnosis_id;

CREATE INDEX IF NOT EXISTS idx_fact_encounters_patient_id ON fact_encounters(patient_id);
CREATE INDEX IF NOT EXISTS idx_fact_encounters_date_id ON fact_encounters(date_id);
CREATE INDEX IF NOT EXISTS idx_fact_encounters_diagnosis_id ON fact_encounters(diagnosis_id);
CREATE INDEX IF NOT EXISTS idx_fact_encounters_procedure_id ON fact_encounters(procedure_id);
CREATE INDEX IF NOT EXISTS idx_fact_encounters_facility_id ON fact_encounters(facility_id);

------------------------------------------------------
-- Performance Indexes on dim_time
------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_dim_time_year_month ON dim_time(year, month);


COMMIT;