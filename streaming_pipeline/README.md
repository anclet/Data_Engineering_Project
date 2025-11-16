How to Run the Streaming Pipeline

1.Start all services: docker compose up -d --build.

2.Confirm containers are running: docker compose ps.

3.Run the Kafka producer to send events: python producer/producer.py.

4.Check Kafka topic messages:
docker compose exec kafka kafka-console-consumer.sh --bootstrap-server kafka:9092 --topic efish_topic --from-beginning.

5.View Spark streaming logs: docker compose logs -f spark-submit.

6.Access PostgreSQL: docker compose exec postgres psql -U postgres -d efishdb.

7.Verify table exists: \dt.

8.Check ingested data: SELECT * FROM streaming_fish_data LIMIT 20;.

9.Restart pipeline if needed: docker compose restart.

10.Stop everything: docker compose down -v.