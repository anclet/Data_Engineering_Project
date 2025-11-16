
SELECT 
    t.year, 
    t.month, 
    COUNT(DISTINCT f.encounter_id) AS encounter_count,
    COUNT(DISTINCT f.patient_id) AS unique_patients
FROM fact_encounters f
JOIN dim_time t ON f.date_id = t.date_id
WHERE f.encounter_status = 'completed'
GROUP BY t.year, t.month
ORDER BY t.year, t.month;


SELECT 
    dp.age_group, 
    dd.description AS diagnosis, 
    dd.severity,
    COUNT(*) AS frequency,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY dp.age_group), 2) AS pct_in_group
FROM fact_encounters f
JOIN dim_patient dp ON f.patient_id = dp.patient_id
JOIN dim_diagnosis dd ON f.diagnosis_id = dd.diagnosis_id
WHERE dd.description IS NOT NULL
GROUP BY dp.age_group, dd.description, dd.severity
ORDER BY dp.age_group, frequency DESC;

------------------------------------------------------
-- 3. PATIENT METRICS: Average studies per patient
------------------------------------------------------
SELECT 
    COUNT(DISTINCT encounter_id)::FLOAT / NULLIF(COUNT(DISTINCT patient_id), 0) AS avg_studies_per_patient,
    MIN(date_id) AS earliest_encounter,
    MAX(date_id) AS latest_encounter,
    COUNT(DISTINCT patient_id) AS total_patients,
    COUNT(DISTINCT encounter_id) AS total_encounters
FROM fact_encounters
WHERE encounter_status = 'completed';

------------------------------------------------------
-- 4. TOP DIAGNOSES: By total count with severity breakdown
------------------------------------------------------
SELECT 
    dd.description AS diagnosis,
    dd.severity,
    dd.source AS diagnosis_source,
    COUNT(*) AS total_occurrences,
    COUNT(DISTINCT f.patient_id) AS unique_patients,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_of_total
FROM fact_encounters f
JOIN dim_diagnosis dd ON f.diagnosis_id = dd.diagnosis_id
WHERE dd.description IS NOT NULL
GROUP BY dd.description, dd.severity, dd.source
ORDER BY total_occurrences DESC
LIMIT 20;

------------------------------------------------------
-- 5. MODALITY USAGE: Distribution by imaging type
------------------------------------------------------
SELECT 
    f.modality,
    f.body_part,
    COUNT(*) AS procedure_count,
    COUNT(DISTINCT f.patient_id) AS unique_patients,
    COUNT(DISTINCT f.facility_id) AS facilities_using
FROM fact_encounters f
GROUP BY f.modality, f.body_part
ORDER BY procedure_count DESC;

------------------------------------------------------
-- 6. FACILITY PERFORMANCE: Encounters by facility and country
------------------------------------------------------
SELECT 
    df.name AS facility_name,
    df.city,
    df.country,
    COUNT(DISTINCT f.encounter_id) AS total_encounters,
    COUNT(DISTINCT f.patient_id) AS unique_patients,
    COUNT(DISTINCT f.diagnosis_id) AS unique_diagnoses
FROM fact_encounters f
JOIN dim_facility df ON f.facility_id = df.facility_id
GROUP BY df.name, df.city, df.country
ORDER BY total_encounters DESC;

------------------------------------------------------
-- 7. SEVERITY ANALYSIS: High-risk diagnoses by demographics
------------------------------------------------------
SELECT 
    dp.age_group,
    dp.sex,
    dd.severity,
    COUNT(*) AS case_count,
    COUNT(DISTINCT f.patient_id) AS affected_patients
FROM fact_encounters f
JOIN dim_patient dp ON f.patient_id = dp.patient_id
JOIN dim_diagnosis dd ON f.diagnosis_id = dd.diagnosis_id
WHERE dd.severity IN ('severe', 'critical', 'high')
GROUP BY dp.age_group, dp.sex, dd.severity
ORDER BY case_count DESC;

------------------------------------------------------
-- 8. MODALITY AND BODY PART ANALYSIS: Imaging distribution
------------------------------------------------------
SELECT 
    f.modality,
    f.body_part,
    COUNT(*) AS procedure_count,
    COUNT(DISTINCT f.patient_id) AS unique_patients,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_of_total
FROM fact_encounters f
WHERE f.body_part IS NOT NULL
GROUP BY f.modality, f.body_part
ORDER BY procedure_count DESC
LIMIT 25;

------------------------------------------------------
-- 9. COHORT ANALYSIS: Patients with multiple encounters
------------------------------------------------------
SELECT 
    dp.age_group,
    dp.sex,
    COUNT(DISTINCT subq.patient_id) AS patient_count,
    AVG(subq.encounter_count) AS avg_encounters_per_patient,
    MAX(subq.encounter_count) AS max_encounters
FROM (
    SELECT 
        patient_id,
        COUNT(*) AS encounter_count
    FROM fact_encounters
    GROUP BY patient_id
    HAVING COUNT(*) > 1
) subq
JOIN dim_patient dp ON subq.patient_id = dp.patient_id
GROUP BY dp.age_group, dp.sex
ORDER BY avg_encounters_per_patient DESC;

------------------------------------------------------
-- 10. DIAGNOSIS SOURCE COMPARISON: PadChest vs MIMIC
------------------------------------------------------
SELECT 
    dd.source AS diagnosis_source,
    COUNT(DISTINCT f.encounter_id) AS encounters,
    COUNT(DISTINCT f.patient_id) AS patients,
    COUNT(DISTINCT dd.diagnosis_id) AS unique_diagnoses
FROM fact_encounters f
JOIN dim_diagnosis dd ON f.diagnosis_id = dd.diagnosis_id
WHERE dd.source IS NOT NULL
GROUP BY dd.source
ORDER BY encounters DESC;

------------------------------------------------------
-- 11. QUARTERLY TRENDS: Encounters and diagnoses over time
------------------------------------------------------
SELECT 
    t.year,
    t.quarter,
    COUNT(DISTINCT f.encounter_id) AS encounters,
    COUNT(DISTINCT f.patient_id) AS unique_patients,
    COUNT(DISTINCT f.diagnosis_id) AS unique_diagnoses
FROM fact_encounters f
JOIN dim_time t ON f.date_id = t.date_id
GROUP BY t.year, t.quarter
ORDER BY t.year, t.quarter;

------------------------------------------------------
-- 12. DAY OF WEEK ANALYSIS: Encounter patterns
------------------------------------------------------
SELECT 
    t.day_name,
    t.day_of_week,
    COUNT(DISTINCT f.encounter_id) AS encounters,
    COUNT(DISTINCT f.patient_id) AS unique_patients
FROM fact_encounters f
JOIN dim_time t ON f.date_id = t.date_id
GROUP BY t.day_name, t.day_of_week
ORDER BY t.day_of_week;

------------------------------------------------------
-- 13. BODY PART IMAGING: Most frequently imaged anatomical regions
------------------------------------------------------
SELECT 
    f.body_part,
    f.modality,
    COUNT(*) AS imaging_count,
    COUNT(DISTINCT f.patient_id) AS unique_patients,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_of_total
FROM fact_encounters f
WHERE f.body_part IS NOT NULL
GROUP BY f.body_part, f.modality
ORDER BY imaging_count DESC
LIMIT 25;

------------------------------------------------------
-- 14. SEVERITY DISTRIBUTION: Across all encounters
------------------------------------------------------
SELECT 
    dd.severity,
    COUNT(*) AS case_count,
    COUNT(DISTINCT f.patient_id) AS unique_patients,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_of_total
FROM fact_encounters f
JOIN dim_diagnosis dd ON f.diagnosis_id = dd.diagnosis_id
WHERE dd.severity IS NOT NULL
GROUP BY dd.severity
ORDER BY case_count DESC;

------------------------------------------------------
-- 15. DIAGNOSIS CO-OCCURRENCE: Top diagnosis pairs
------------------------------------------------------
WITH diagnosis_pairs AS (
    SELECT 
        ed1.encounter_id,
        ed1.diagnosis_id AS diagnosis_1,
        ed2.diagnosis_id AS diagnosis_2
    FROM encounter_diagnoses ed1
    JOIN encounter_diagnoses ed2 
        ON ed1.encounter_id = ed2.encounter_id 
        AND ed1.diagnosis_id < ed2.diagnosis_id
)
SELECT 
    d1.description AS diagnosis_1,
    d2.description AS diagnosis_2,
    COUNT(*) AS co_occurrence_count,
    COUNT(DISTINCT dp.encounter_id) AS unique_encounters
FROM diagnosis_pairs dp
JOIN diagnoses d1 ON dp.diagnosis_1 = d1.diagnosis_id
JOIN diagnoses d2 ON dp.diagnosis_2 = d2.diagnosis_id
GROUP BY d1.description, d2.description
HAVING COUNT(*) >= 3
ORDER BY co_occurrence_count DESC
LIMIT 30;