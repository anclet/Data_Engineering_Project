Repository Structure

efiche-data-engineering/
├── README.md
├── requirements.txt
├── .env.example
├── config/
│   └── config.py
├── sql/
│   ├── 01_schema_oltp.sql     # OLTP Schema
│   ├── 02_schema_dwh.sql       # DWH Schema
│   └── 03_analytics_queries.sql # Sample Analytics Queries
├── src/
│   ├── data_generator.py      # Script to generate synthetic patient data
│   └── dashboard.py           # Gradio dashboard for analytics
├── notebooks/
│   └── data_exploration.ipynb # Jupyter notebook for initial data inspection
└── streaming_pipeline/
    ├── docker-compose.yml    # Orchestrates Kafka, Spark, API Simulator, Producer
    ├── scripts/
    │   ├── api_simulator.py  # Simulates external API using downloaded TSVs
    │   ├── kafka_producer.py # Fetches from API and sends to Kafka
    │   └── streaming_job.py   # Spark Streaming job to transform and load data
    ├── Dockerfile.api         # Dockerfile for API service
    ├── Dockerfile.producer    # Dockerfile for Kafka producer service
    └── Dockerfile.spark       # Dockerfile for Spark submit service

graph LR
    A[TSV Files] --> B(API Simulator)
    
    B --> C(Kafka Producer)
    
    C --> D[(Kafka Topic)]
    
    D --> E(Spark Streaming Job)
    
    E --> F[(PostgreSQL DB)]


The pipeline works as follows:

API Simulator: Serves batches of data from the downloaded TSV files via an HTTP endpoint.
Kafka Producer: Periodically calls the API and publishes data to the raw_padchest_events Kafka topic.
Spark Streaming Job: Consumes the Kafka stream, transforms the data (parses labels, adds synthetic metadata), and writes to PostgreSQL.
PostgreSQL: Stores the final ingested data.
ETL/ELT Scripts
streaming_pipeline/scripts/api_simulator.py: Reads TSV files and serves data.
streaming_pipeline/scripts/kafka_producer.py: Sends data to Kafka.
streaming_pipeline/scripts/streaming_job.py: Transforms and loads data into the database.
Incremental Load Mechanism
API Simulator: Uses stateful logic to serve new rows from the TSV files on each request.
Kafka Producer: Runs in a loop, fetching new data every 5 minutes.
Spark Streaming: Processes data in micro-batches with startingOffsets="latest", ensuring only new messages since its last batch are processed.

Star Schema Design
A DWH layer was built using materialized views on top of the OLTP tables to optimize analytical queries.

Fact Table: fact_encounters (linking encounter_id, patient_id, diagnosis_id, procedure_id, date_id)
Dimensions: dim_time, dim_patient, dim_procedure, dim_diagnosis
SQL Scripts
sql/02_schema_dwh.sql and : Creates the star schema.
post_schema.sql : Creates the star schema.
sql/03_analytics_queries.sql: Contains sample analytical queries.
Example Analytic Queries
Number of encounters per month.
Most frequent diagnoses per age group.
Average studies per patient.
Top diagnosis clusters (via co-occurrence analysis).
Visualization
A Gradio dashboard (src/dashboard.py) connects to the database and displays charts based on the analytics queries.

Limitations
Dataset Inconsistency: The Hugging Face MedHK23/IMT-CXR dataset has inconsistent schemas across files, causing the DatasetGenerationCastError. This necessitated a custom API simulator instead of direct use of load_dataset.
Missing Source Fields: The source TSV files lack critical fields (age, sex, modality, projection). These were synthesized during the Spark transformation phase.
Embedding-Based Clustering: The "top diagnosis clusters" metric is approximated by finding co-occurring diagnoses in the same encounter, as true embedding-based clustering requires additional infrastructure not implemented here.
Data Volume: The downloaded subset is small (9 rows per file). The pipeline simulates larger volumes through repeated random sampling.