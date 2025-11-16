
import os
import random
import string
import datetime
import psycopg2
from psycopg2 import sql
from faker import Faker
from dotenv import load_dotenv

# -------------------------------------------------------
load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

fake = Faker()


def random_id(prefix, length=6):
    """Generate a random ID with a given prefix."""
    return prefix + ''.join(random.choices(string.ascii_uppercase + string.digits, k=length))


def random_date(start_year=2018, end_year=2025):
    """Generate a random date between given years."""
    start_date = datetime.date(start_year, 1, 1)
    end_date = datetime.date(end_year, 12, 31)
    return fake.date_between(start_date, end_date)


def random_gender():
    return random.choice(['M', 'F', 'Other'])


def init_schema():
    """Initialize OLTP schema by executing the SQL file in the database."""
    base_dir = os.path.dirname(os.path.dirname(__file__))  # Go up one level from src/
    schema_path = os.path.join(base_dir, "sql", "01_schema_oltp.sql")

    with open(schema_path, "r", encoding="utf-8") as f:
        schema_sql = f.read()

    with psycopg2.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            # ✅ Ensure pgvector extension exists
            cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")

            # ✅ Execute the SQL schema
            cur.execute(schema_sql)
            conn.commit()

    print("✅ OLTP schema initialized in the database with pgvector support")



def seed_static_tables():
    """Seed the static reference tables like facilities and diagnoses."""
    # Updated to match schema: (name, city, country) instead of (facility_id, facility_name, district)
    facilities = [
        ('King Faisal Hospital', 'Kigali', 'Rwanda'),
        ('CHU Kigali', 'Kigali', 'Rwanda'),
        ('Ruhengeri Hospital', 'Musanze', 'Rwanda'),
        ('Butaro Hospital', 'Burera', 'Rwanda')
    ]

    # Updated to match schema: (code, description) with optional severity/location
    diagnoses = [
        ('D001', 'Malaria', 'moderate', 'systemic'),
        ('D002', 'Typhoid Fever', 'severe', 'gastrointestinal'),
        ('D003', 'Pneumonia', 'moderate', 'pulmonary'),
        ('D004', 'Tuberculosis', 'severe', 'pulmonary'),
        ('D005', 'COVID-19', 'moderate', 'respiratory')
    ]

    with psycopg2.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            # Insert facilities with correct column names
            cur.executemany(
                "INSERT INTO facilities (name, city, country) VALUES (%s, %s, %s)", 
                facilities
            )
            # Insert diagnoses with code, description, severity, location
            cur.executemany(
                "INSERT INTO diagnoses (code, description, severity, location) VALUES (%s, %s, %s, %s)", 
                diagnoses
            )
            conn.commit()

    print(" Static tables (facilities, diagnoses) seeded")


def generate_patients(n=50):
    """Generate synthetic patients matching schema: patient_external_id, age, sex, location."""
    patients = []
    for _ in range(n):
        external_id = random_id("P")
        patients.append((
            external_id,
            random.randint(1, 90),  # age
            random_gender(),  # sex (M, F, Other)
            fake.city()  # location
        ))
    return patients


def generate_encounters(patients, facilities_ids, n=10000):
    """Generate encounters for given patients with proper facility UUIDs."""
    encounters = []
    for _ in range(n):
        patient_id = random.choice(patients)[0]  # patient UUID
        facility_id = random.choice(facilities_ids)  # facility UUID
        encounter_date = random_date()
        study_uid = random_id("STUDY")
        encounters.append((patient_id, facility_id, encounter_date, study_uid))
    return encounters


def generate_procedures(encounters):
    """Generate procedures linked to encounters with image_id."""
    procedures = []
    modalities = ['X-ray', 'CT', 'MRI', 'Ultrasound']
    projections = ['PA', 'Lateral', 'AP', 'Oblique']
    body_parts = ['Chest', 'Abdomen', 'Head', 'Spine', 'Extremity']
    
    for e in encounters:
        encounter_id = e[0]  # First element is encounter UUID
        image_id = random_id("IMG", 12)
        procedures.append((
            encounter_id,
            random.choice(modalities),
            random.choice(projections),
            random.choice(body_parts),
            image_id,
            random_id("SER")  # series_id
        ))
    return procedures


def generate_reports(encounters):
    """Generate reports linked to encounters with text."""
    reports = []
    for e in encounters:
        encounter_id = e[0]  # First element is encounter UUID
        report_text = fake.paragraph(nb_sentences=5)
        # embedding stored as NULL for now (pgvector placeholder)
        reports.append((encounter_id, report_text, None))
    return reports


def link_encounter_diagnoses(encounters, diagnoses_ids):
    """Create many-to-many links between encounters and diagnoses."""
    links = []
    for e in encounters:
        encounter_id = e[0]
        # Randomly assign 1-3 diagnoses per encounter
        num_diagnoses = random.randint(1, min(3, len(diagnoses_ids)))
        selected_diagnoses = random.sample(diagnoses_ids, num_diagnoses)
        for diag_id in selected_diagnoses:
            links.append((encounter_id, diag_id))
    return links


def main(n_encounters=100):
    print("Starting synthetic data generation (Schema-Aligned)...")

    init_schema()
    seed_static_tables()

    # Generate patients
    patients_data = generate_patients(n=500)
    
    with psycopg2.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            # Insert patients and retrieve their UUIDs
            cur.executemany(
                "INSERT INTO patients (patient_external_id, age, sex, location) VALUES (%s, %s, %s, %s)",
                patients_data
            )
            conn.commit()
            
            # Get all patient UUIDs
            cur.execute("SELECT patient_id FROM patients")
            patients = cur.fetchall()
            
            # Get all facility UUIDs
            cur.execute("SELECT facility_id FROM facilities")
            facilities = cur.fetchall()
            
    print(f"✅ Inserted {len(patients)} patients")

    # Generate encounters with real UUIDs
    encounters_data = generate_encounters(patients, facilities, n_encounters)
    
    with psycopg2.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO encounters (patient_id, facility_id, encounter_date, study_uid) VALUES (%s, %s, %s, %s)",
                encounters_data
            )
            conn.commit()
            
            # Get all encounter UUIDs
            cur.execute("SELECT encounter_id FROM encounters")
            encounters = cur.fetchall()
            
            # Get all diagnosis UUIDs
            cur.execute("SELECT diagnosis_id FROM diagnoses")
            diagnoses = cur.fetchall()
            
    print(f"✅ Inserted {len(encounters)} encounters")

    # Generate procedures
    procedures_data = generate_procedures(encounters)
    
    with psycopg2.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO procedures (encounter_id, modality, projection, body_part, image_id, series_id) VALUES (%s, %s, %s, %s, %s, %s)",
                procedures_data
            )
            conn.commit()
    print(f"✅ Inserted {len(procedures_data)} procedures")

    # Generate reports
    reports_data = generate_reports(encounters)
    
    with psycopg2.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO reports (encounter_id, text, report_embedding) VALUES (%s, %s, %s)",
                reports_data
            )
            conn.commit()
    print(f"✅ Inserted {len(reports_data)} reports")

    # Link encounters to diagnoses
    links_data = link_encounter_diagnoses(encounters, diagnoses)
    
    with psycopg2.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO encounter_diagnoses (encounter_id, diagnosis_id) VALUES (%s, %s)",
                links_data
            )
            conn.commit()
    print(f"✅ Linked {len(links_data)} encounter-diagnosis relationships")


if __name__ == "__main__":
    main(n_encounters=100)