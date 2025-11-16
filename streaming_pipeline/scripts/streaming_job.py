
import os
import re
from pyspark.sql import SparkSession
from pyspark.sql.functions import (
    from_json, col, current_timestamp, expr, split, explode, lit
)
from pyspark.sql.types import StructType, StructField, StringType

# ===============================================================
# 1️⃣ Initialize Spark Session
# ===============================================================
spark = SparkSession.builder \
    .appName("eFicheStreamingIngestion") \
    .config("spark.jars.packages", "org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.0,org.postgresql:postgresql:42.6.0") \
    .config("spark.sql.shuffle.partitions", "4") \
    .config("spark.sql.streaming.schemaInference", "false") \
    .config("spark.sql.adaptive.enabled", "true") \
    .getOrCreate()

spark.sparkContext.setLogLevel("WARN")

# ===============================================================
# 2️⃣ Configuration & Database URL Parsing (FIXED)
# ===============================================================
database_url_raw = os.getenv("DATABASE_URL")
if not database_url_raw:
    raise ValueError("❌ DATABASE_URL environment variable not found in container.")

print("🔄 Parsing database connection details...")
match = re.match(r'postgresql://([^:]+):([^@]+)@([^:]+)(?::(\d+))?/(.+)', database_url_raw)
if match:
    db_user, db_password, db_host, db_port, db_and_params = match.groups()
    
    # Use provided port or default to 5432
    db_port = db_port or "5432"
    
    # Extract database name (remove parameters if present)
    if '?' in db_and_params:
        db_name, _ = db_and_params.split('?', 1)
    else:
        db_name = db_and_params
    
    # Construct proper JDBC URL (without credentials)
    jdbc_url = f"jdbc:postgresql://{db_host}:{db_port}/{db_name}"
    print(f"✅ Parsed database: {db_host}:{db_port}/{db_name}")
    print(f"🗄️  JDBC URL: {jdbc_url}")
else:
    raise ValueError("❌ Invalid DATABASE_URL format. Expected: postgresql://user:password@host:port/database")

kafka_topic = "raw_padchest_events"
kafka_bootstrap_servers = "kafka:9092"

print(f"📡 Reading from Kafka topic: {kafka_topic}")
print(f"🔌 Kafka bootstrap servers: {kafka_bootstrap_servers}")

# ===============================================================
# 3️⃣ Define Kafka Message Schema
# ===============================================================
kafka_message_schema = StructType([
    StructField("image_id", StringType(), True),
    StructField("report_text", StringType(), True),
    StructField("labels", StringType(), True),
    StructField("severity", StringType(), True),
    StructField("location", StringType(), True),
    StructField("source_file", StringType(), True),
])

# ===============================================================
# 4️⃣ Read Stream from Kafka
# ===============================================================
df_kafka_raw = spark.readStream \
    .format("kafka") \
    .option("kafka.bootstrap.servers", kafka_bootstrap_servers) \
    .option("subscribe", kafka_topic) \
    .option("startingOffsets", "latest") \
    .option("maxOffsetsPerTrigger", "1000") \
    .option("failOnDataLoss", "false") \
    .load()

df_kafka_json = df_kafka_raw.select(
    from_json(col("value").cast("string"), kafka_message_schema).alias("data")
)

df_parsed = df_kafka_json.select("data.*")

# ===============================================================
# 5️⃣ Function: Process Each Microbatch
# ===============================================================
def process_batch(batch_df, epoch_id):
    """
    Process each streaming microbatch:
    1. Enrich data with synthetic fields
    2. Explode labels into diagnoses
    3. Build schema-aligned tables
    4. Write to PostgreSQL in dependency-safe order
    """
  
    print(f"🌀 Batch {epoch_id} Start")
 
    
    try:
        batch_count = batch_df.count()
        if batch_count == 0:
            print("⚠️  Empty batch, skipping")
            return

        print(f"📦 Processing {batch_count} raw records")
        
        # ===== DEBUG: Print sample of raw data =====
        print(f"\n📊 Sample of raw Kafka data:")
        batch_df.show(truncate=False)
        print(f"Schema: {batch_df.schema}")
        # ==========================================

        # Cache the batch
        batch_df.cache()
        
        # Generate timestamp once
        current_ts = current_timestamp()
        
        # =======================================================
        # STEP 1: Enrich Data with Synthetic Fields
        # =======================================================
        df_enriched = batch_df \
            .withColumn("encounter_id", expr("uuid()")) \
            .withColumn("patient_id", expr("uuid()")) \
            .withColumn("facility_id", expr("uuid()")) \
            .withColumn("procedure_id", expr("uuid()")) \
            .withColumn("report_id", expr("uuid()")) \
            .withColumn("created_at", current_ts) \
            .withColumn("age", (expr("rand()") * 70 + 15).cast("int")) \
            .withColumn("sex", expr("case when rand() > 0.5 then 'M' else 'F' end")) \
            .withColumn("patient_location", expr("case when rand() > 0.5 then 'New York' else 'London' end")) \
            .withColumn("encounter_date", expr("cast(current_timestamp() as date)")) \
            .withColumn("modality", expr("case when rand() > 0.5 then 'X-ray' else 'CT' end")) \
            .withColumn("projection", expr("case when rand() > 0.5 then 'PA' else 'AP' end")) \
            .withColumn("body_part", expr("case when rand() > 0.5 then 'Chest' else 'Lung' end")) \
            .withColumn("patient_external_id", expr("uuid()")) \
            .withColumn("study_uid", expr("uuid()")) \
            .withColumn("report_language", expr("case when rand() > 0.5 then 'en' else 'es' end")) \
            .withColumn("facility_name", expr("case when rand() > 0.5 then 'General Hospital' else 'Medical Center' end")) \
            .withColumn("facility_city", expr("case when rand() > 0.5 then 'New York' else 'London' end")) \
            .withColumn("facility_country", expr("case when rand() > 0.5 then 'USA' else 'UK' end")) \
            .withColumn("encounter_type", expr("case when rand() > 0.5 then 'radiology' else 'other' end")) \
            .withColumn("status", expr("case when rand() > 0.5 then 'completed' else 'pending' end")) \
            .withColumn("series_id", expr("uuid()"))
        
        df_enriched.cache()
        
        # =======================================================
        # STEP 2: Explode Labels into Diagnoses
        # =======================================================
        df_exploded = df_enriched \
            .withColumn("label", explode(split(col("labels"), "&&"))) \
            .withColumn("diagnosis_id", expr("uuid()")) \
            .withColumn("diagnosis_code", col("label")) \
            .withColumn("diagnosis_description", col("label"))
        
        df_exploded.cache()
        
        # =======================================================
        # STEP 3: Build Schema-Aligned Tables
        # =======================================================
        
        # Facilities table
        facilities = df_enriched.select(
            col("facility_id").alias("facility_id"),
            col("facility_name").alias("name"), 
            col("facility_city").alias("city"), 
            col("facility_country").alias("country"), 
            "created_at"
        ).distinct()
        
        # Patients table
        patients = df_enriched.select(
            col("patient_id").alias("patient_id"),
            col("patient_external_id").alias("patient_external_id"),
            "age", 
            "sex", 
            col("patient_location").alias("location"), 
            "created_at"
        ).distinct()
        
        # Diagnoses table
        diagnoses = df_exploded.select(
            col("diagnosis_id").alias("diagnosis_id"),
            col("diagnosis_code").alias("code"),
            col("diagnosis_description").alias("description"),
            col("severity"),
            col("location"),
            col("source_file").alias("source"),
            "created_at"
        ).distinct()
        
        # Encounters table
        encounters = df_enriched.select(
            col("encounter_id").alias("encounter_id"),
            col("patient_id").alias("patient_id"),
            col("facility_id").alias("facility_id"),
            "encounter_date",
            col("study_uid").alias("study_uid"),
            "encounter_type",
            "status",
            "created_at"
        ).distinct()
        
        # Procedures table
        procedures = df_enriched.select(
            col("procedure_id").alias("procedure_id"),
            col("encounter_id").alias("encounter_id"),
            "modality",
            "projection",
            "body_part",
            "image_id",
            col("series_id").alias("series_id"),
            "created_at"
        ).distinct()
        
        # Reports table
        reports = df_enriched \
            .filter(col("report_text").isNotNull() & (col("report_text") != "")) \
            .select(
                col("report_id").alias("report_id"),
                col("encounter_id").alias("encounter_id"),
                col("report_text").alias("text"),
                col("report_language").alias("language"),
                lit(None).cast("binary").alias("report_embedding"),
                "created_at"
            ).distinct()
        
        # Encounter-Diagnosis junction table
        encounter_diagnoses = df_exploded.select(
            col("encounter_id").alias("encounter_id"),
            col("diagnosis_id").alias("diagnosis_id")
        ).distinct()
        
        # =======================================================
        # STEP 4: Write to PostgreSQL
        # =======================================================
        
        # JDBC properties with credentials
        jdbc_properties = {
            "user": db_user,
            "password": db_password,
            "driver": "org.postgresql.Driver",
            "batchsize": "1000",
            "rewriteBatchedStatements": "true",
            "connectTimeout": "60",
            "socketTimeout": "60",
            "loginTimeout": "60"
        }
        
        # Write order respects foreign key dependencies
        write_order = [
            ("facilities", facilities),
            ("patients", patients),
            ("diagnoses", diagnoses),
            ("encounters", encounters),
            ("procedures", procedures),
            ("reports", reports),
            ("encounter_diagnoses", encounter_diagnoses)
        ]
        
        print(f"\n{'─'*60}")
        for table_name, df_table in write_order:
            count = df_table.count()
            if count > 0:
                print(f"📝 Writing to {table_name:20} {count:>5} rows", end=" ... ")
                try:
                    df_table.write \
                        .format("jdbc") \
                        .option("url", jdbc_url) \
                        .option("dbtable", table_name) \
                        .options(**jdbc_properties) \
                        .mode("append") \
                        .save()
                    print("✓")
                except Exception as e:
                    print(f"\n❌ Error writing to {table_name}: {e}")
                    import traceback
                    traceback.print_exc()
                    raise
            else:
                print(f"⊘  Skipping {table_name:20} {count:>5} rows")
        print(f"{'─'*60}")
        
        # =======================================================
        # STEP 5: Cleanup Cached Data
        # =======================================================
        df_enriched.unpersist()
        df_exploded.unpersist()
        batch_df.unpersist()
        
        print(f"✅ Batch {epoch_id} successfully processed!")
        print(f"{'='*60}\n")
        
    except Exception as e:
        print(f"\n❌ Error in batch {epoch_id}: {e}")
        import traceback
        traceback.print_exc()
        raise

# ===============================================================
# 6️⃣ Start Streaming Query
# ===============================================================
print(" Starting Spark Streaming Pipeline")

query = df_parsed.writeStream \
    .outputMode("append") \
    .foreachBatch(process_batch) \
    .trigger(processingTime='15 seconds') \
    .option("checkpointLocation", "/tmp/checkpoint") \
    .start()

print("✅ Streaming query active. Listening for Kafka messages...")


query.awaitTermination()
spark.stop()


