
\c efiche_db

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 1. PATIENTS: Core demographic info 
CREATE TABLE IF NOT EXISTS patients (
    patient_id VARCHAR(36) PRIMARY KEY,
    patient_external_id VARCHAR(50) UNIQUE,         
    age INTEGER CHECK (age BETWEEN 0 AND 120),      
    sex VARCHAR(10) CHECK (sex IN ('M', 'F', 'Other')), 
    location VARCHAR(100),                          
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 2. FACILITIES: Where encounters happen 
CREATE TABLE IF NOT EXISTS facilities (
    facility_id VARCHAR(36) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,                     
    city VARCHAR(50),                               
    country VARCHAR(50),                            
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 3. ENCOUNTERS: Patient visit / imaging study 
CREATE TABLE IF NOT EXISTS encounters (
    encounter_id VARCHAR(36) PRIMARY KEY,
    patient_id VARCHAR(36) NOT NULL REFERENCES patients(patient_id) ON DELETE CASCADE, 
    facility_id VARCHAR(36) NOT NULL REFERENCES facilities(facility_id), 
    encounter_date DATE NOT NULL,                   
    encounter_type VARCHAR(50) DEFAULT 'radiology', 
    study_uid VARCHAR(100) UNIQUE,                  
    status VARCHAR(30) DEFAULT 'completed',         
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 4. PROCEDURES: Imaging details 
--    Stores ONLY image ID, not the image file itself.
CREATE TABLE IF NOT EXISTS procedures (
    procedure_id VARCHAR(36) PRIMARY KEY,
    encounter_id VARCHAR(36) NOT NULL REFERENCES encounters(encounter_id) ON DELETE CASCADE, 
    modality VARCHAR(30) NOT NULL,                 
    projection VARCHAR(30),                         
    body_part VARCHAR(50),                          
    image_id VARCHAR(200) NOT NULL,                 
    series_id VARCHAR(100),                         
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 5. DIAGNOSES: Diagnostic labels/findings 
CREATE TABLE IF NOT EXISTS diagnoses (
    diagnosis_id VARCHAR(36) PRIMARY KEY,
    code VARCHAR(20),                               
    description TEXT NOT NULL,                      
    severity VARCHAR(50),                           
    location VARCHAR(100),                          
    source VARCHAR(50) DEFAULT 'PadChest',          
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 6. REPORTS: Radiology text 
CREATE TABLE IF NOT EXISTS reports (
    report_id VARCHAR(36) PRIMARY KEY,
    encounter_id VARCHAR(36) NOT NULL REFERENCES encounters(encounter_id) ON DELETE CASCADE, 
    text TEXT NOT NULL,                             
    language VARCHAR(10) DEFAULT 'en',              
    report_embedding BYTEA,                         
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 7. ENCOUNTER_DIAGNOSES: Many-to-Many link
CREATE TABLE IF NOT EXISTS encounter_diagnoses (
    encounter_id VARCHAR(36) NOT NULL REFERENCES encounters(encounter_id) ON DELETE CASCADE,
    diagnosis_id VARCHAR(36) NOT NULL REFERENCES diagnoses(diagnosis_id) ON DELETE CASCADE,
    PRIMARY KEY (encounter_id, diagnosis_id)
);

-- 8. PERFORMANCE INDEXES (Scalability requirement)
CREATE INDEX IF NOT EXISTS idx_encounters_patient ON encounters(patient_id);
CREATE INDEX IF NOT EXISTS idx_encounters_date ON encounters(encounter_date);
CREATE INDEX IF NOT EXISTS idx_procedures_encounter ON procedures(encounter_id);
CREATE INDEX IF NOT EXISTS idx_reports_encounter ON reports(encounter_id);
CREATE INDEX IF NOT EXISTS idx_diagnosis_code ON diagnoses(code);

