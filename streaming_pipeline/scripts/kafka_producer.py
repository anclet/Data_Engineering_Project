
import time
import json
from kafka import KafkaProducer, errors
import requests
import logging

# Set up basic logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuration
kafka_bootstrap_servers = ['kafka:9092']
topic_name = 'raw_padchest_events'
api_url = 'http://api-simulator:5000/api/new-records'

def create_producer(max_retries=15, retry_delay=10):
    """Attempts to create a KafkaProducer with retries."""
    for attempt in range(max_retries):
        try:
            logger.info(f"Attempt {attempt + 1}/{max_retries} to connect to Kafka at {kafka_bootstrap_servers}")
            producer = KafkaProducer(
                bootstrap_servers=kafka_bootstrap_servers,
                value_serializer=lambda v: json.dumps(v).encode('utf-8'),
                acks='all',  # Wait for all replicas to acknowledge
                retries=3,   # Retry on failure
                max_in_flight_requests_per_connection=1  # Ensure ordering
            )
            logger.info("Successfully connected to Kafka!")
            return producer
        except errors.NoBrokersAvailable as e:
            logger.warning(f"Failed to connect to Kafka (Attempt {attempt + 1}): {e}")
            if attempt < max_retries - 1:
                logger.info(f"Retrying in {retry_delay} seconds...")
                time.sleep(retry_delay)
            else:
                logger.error("Max retries reached. Could not connect to Kafka.")
                raise e
        except Exception as e:
            logger.error(f"Unexpected error while connecting to Kafka: {e}")
            raise e

logger.info(f"Starting producer, fetching from {api_url}, sending to {topic_name}")

# Initialize producer with retry logic
producer = create_producer(max_retries=15, retry_delay=10)

# Main producer loop
batch_count = 0
while True:
    try:
        logger.info("Producer: Fetching new records from API...")
        response = requests.get(api_url, timeout=30)
        response.raise_for_status()

        data = response.json()
        records = data.get('records', [])

        if not records:
            logger.info("Producer: No new records received from API. Waiting 30 seconds...")
            time.sleep(30)
            continue

        successful_sends = 0
        failed_sends = 0

        for record in records:
            try:
                # Validate that record has the expected structure
                if not isinstance(record, dict):
                    logger.error(f"Producer: Invalid record format (not a dict): {record}")
                    failed_sends += 1
                    continue

                # Ensure all required fields exist
                required_fields = ['image_id', 'labels']
                if not all(field in record for field in required_fields):
                    logger.error(f"Producer: Missing required fields in record: {record}")
                    failed_sends += 1
                    continue

                # Send the complete JSON object as a single message
                future = producer.send(topic_name, value=record)
                
                # Wait for confirmation (optional but recommended for debugging)
                record_metadata = future.get(timeout=10)
                
                successful_sends += 1
                logger.info(f"Producer: ✓ Sent record [image_id: {record.get('image_id', 'unknown')}] "
                           f"to partition {record_metadata.partition} at offset {record_metadata.offset}")

            except Exception as e:
                failed_sends += 1
                logger.error(f"Producer: ✗ Failed to send record [{record.get('image_id', 'unknown')}]: {e}")

        # Flush to ensure all messages are sent
        producer.flush()

        batch_count += 1
        logger.info(f"Producer: Batch {batch_count} complete - "
                   f"✓ {successful_sends} successful, ✗ {failed_sends} failed. "
                   f"Waiting 1 minutes...")
        
        time.sleep(60) 

    except requests.exceptions.RequestException as e:
        logger.error(f"Producer: Error fetching from API: {e}")
        time.sleep(30)
    except Exception as e:
        logger.error(f"Producer: Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        time.sleep(30)

