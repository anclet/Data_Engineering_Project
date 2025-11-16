import os
import psycopg2
import pandas as pd  # Import pandas for easier data manipulation/display
from dotenv import load_dotenv  # Import to load DATABASE_URL from .env if not set in environment
import logging  # Import logging for better output control


script_dir = os.path.dirname(os.path.abspath(__file__)) # Gets the directory of the current script (src/)
project_root = os.path.dirname(script_dir)             # Gets the parent directory (EFISH_ASS/)

load_dotenv(dotenv_path=os.path.join(project_root, ".env"))

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise ValueError("DATABASE_URL environment variable not found in environment or .env file.")

# Define paths to SQL files relative to the project root
DWH_SCHEMA_PATH = os.path.join(project_root, "sql", "02_schema_dwh.sql")
ANALYTICS_QUERIES_PATH = os.path.join(project_root, "sql", "03_analytics_queries.sql")

# Set up basic logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def refresh_dwh():
    """
    Executes the DWH schema script (02_schema_dwh.sql) to create/update
    materialized views and star schema tables.
    """
    logger.info(f"🔄 Refreshing DWH schema from: {DWH_SCHEMA_PATH}...")
    try:
        with psycopg2.connect(DATABASE_URL) as conn:
            with conn.cursor() as cur:
                logger.debug("Reading DWH schema script...")
                with open(DWH_SCHEMA_PATH, "r", encoding="utf-8") as f: # Use the corrected path
                    dwh_schema_sql = f.read()

                logger.debug("Executing DWH schema script...")
                cur.execute(dwh_schema_sql)

                # If the script contains COMMIT statements, they might be necessary.
                # Otherwise, the outer 'with' block will handle the transaction.
                # If the script creates/updates materialized views, a refresh might be needed,
                # but the script itself should handle that.
        logger.info("✅ DWH schema refreshed successfully.")
    except psycopg2.Error as e:
        logger.error(f"❌ Error refreshing DWH schema: {e}")
        raise # Re-raise to stop execution if DWH setup fails
    except FileNotFoundError:
        logger.error(f"❌ DWH schema file not found at: {DWH_SCHEMA_PATH}")
        raise
    except Exception as e:
        logger.error(f"❌ Unexpected error during DWH refresh: {e}")
        raise


def run_analytics():
    """
    Executes the analytics queries (03_analytics_queries.sql) and displays results.
    """
    logger.info(f"🔍 Running analytics queries from: {ANALYTICS_QUERIES_PATH}...")
    try:
        with psycopg2.connect(DATABASE_URL) as conn:
            with conn.cursor() as cur:
                logger.debug("Reading analytics queries script...")
                with open(ANALYTICS_QUERIES_PATH, "r", encoding="utf-8") as f: # Use the corrected path
                    analytics_queries_sql = f.read()

                # Split queries by semicolon. Be careful with queries that might contain semicolons within strings.
                # For standard analytical queries, this split usually works fine.
                # psycopg2's execute does not handle multiple statements separated by ; in one call reliably.
                # We split them manually.
                query_strings = [q.strip() for q in analytics_queries_sql.split(';') if q.strip()]

                for i, query_string in enumerate(query_strings):
                    print(f"\n--- 📊 Analytics Query {i+1} ---")
                    print(f"Query Text:\n{query_string}\n") # Print the query being executed

                    try:
                        logger.debug(f"Executing query {i+1}...")
                        cur.execute(query_string)

                        # Check if the query returns results (e.g., SELECT)
                        if cur.description: # If description exists, it's a SELECT-like query
                            rows = cur.fetchall()
                            colnames = [desc[0] for desc in cur.description] # Get column names

                            if rows:
                                # Use pandas DataFrame for pretty printing
                                df_result = pd.DataFrame(rows, columns=colnames)
                                print("Result:")
                                print(df_result.to_string(index=False)) # Print without pandas index
                            else:
                                print("Result: No rows returned.")
                        else:
                            # For non-SELECT queries (INSERT, UPDATE, etc.), fetch no results
                            print("Result: Query executed successfully (no rows returned).")

                    except psycopg2.Error as e:
                        logger.error(f"❌ Error executing query {i+1}: {e}")
                        print(f"❌ Error executing query {i+1}: {e}")
                        # Decide whether to continue with other queries or stop.
                        # For an assessment, stopping on error might be clearer.
                        # raise # Uncomment to stop on first error
                        continue # Or continue to the next query
                    except Exception as e:
                        logger.error(f"❌ Unexpected error executing query {i+1}: {e}")
                        print(f"❌ Unexpected error executing query {i+1}: {e}")
                        # raise # Uncomment to stop on first error
                        continue # Or continue to the next query

    except FileNotFoundError:
        logger.error(f"❌ Analytics queries file not found at: {ANALYTICS_QUERIES_PATH}")
        raise
    except Exception as e:
        logger.error(f"❌ Unexpected error during analytics run: {e}")
        raise

    logger.info("🎉 Analytics queries completed.")


def main():
    """
    Main execution function.
    """
    logger.info("🚀 Starting eFiche Analytics Pipeline...")
    refresh_dwh() # Ensure DWH views are up-to-date
    run_analytics() # Execute the sample queries
    logger.info("✅ eFiche Analytics Pipeline Finished.")


if __name__ == "__main__":
    main()
