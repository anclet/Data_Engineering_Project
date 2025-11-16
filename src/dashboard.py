import os
import pandas as pd
import psycopg2
from dotenv import load_dotenv
import plotly.express as px
import plotly.graph_objects as go
import gradio as gr

# Load DB config
load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

def get_db_connection():
    """Establishes a connection to the PostgreSQL database."""
    if not DATABASE_URL:
        raise ValueError("DATABASE_URL not found in environment variables or .env file.")
    return psycopg2.connect(DATABASE_URL)

# --- Analytics Functions (Using DWH Schema) ---

def get_monthly_encounters():
    """
    Query 1: Temporal Analysis - Encounters per month
    Uses fact_encounters and dim_time from DWH
    """
    query = """
    SELECT 
        t.year, 
        t.month, 
        t.month_name,
        COUNT(DISTINCT f.encounter_id) AS encounter_count,
        COUNT(DISTINCT f.patient_id) AS unique_patients
    FROM fact_encounters f
    JOIN dim_time t ON f.date_id = t.date_id
    WHERE f.encounter_status = 'completed'
    GROUP BY t.year, t.month, t.month_name
    ORDER BY t.year, t.month;
    """
    df = pd.read_sql_query(query, get_db_connection())
    # Create a date column for plotting
    if not df.empty:
        df['date'] = pd.to_datetime(df[['year', 'month']].assign(day=1))
    return df

def get_top_diagnoses(n=10):
    """
    Query 4: Top Diagnoses by total count with severity breakdown
    Uses fact_encounters and dim_diagnosis
    """
    query = f"""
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
    LIMIT {n};
    """
    return pd.read_sql_query(query, get_db_connection())

def get_diagnoses_by_age_group():
    """
    Query 2: Diagnosis Analysis - Most frequent diagnoses by age group
    Uses fact_encounters, dim_patient, and dim_diagnosis
    """
    query = """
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
    """
    df = pd.read_sql_query(query, get_db_connection())
    # Keep top 5 per age group for clarity
    return df.groupby('age_group').head(5)

def get_avg_studies_per_patient():
    """
    Query 3: Patient Metrics - Average studies per patient
    Uses fact_encounters
    """
    query = """
    SELECT 
        COUNT(DISTINCT encounter_id)::FLOAT / NULLIF(COUNT(DISTINCT patient_id), 0) AS avg_studies_per_patient,
        MIN(date_id) AS earliest_encounter,
        MAX(date_id) AS latest_encounter,
        COUNT(DISTINCT patient_id) AS total_patients,
        COUNT(DISTINCT encounter_id) AS total_encounters
    FROM fact_encounters
    WHERE encounter_status = 'completed';
    """
    df = pd.read_sql_query(query, get_db_connection())
    if df.empty or df.iloc[0, 0] is None:
        return {"avg": 0.0, "total_patients": 0, "total_encounters": 0}
    return {
        "avg": float(df.iloc[0, 0]),
        "total_patients": int(df.iloc[0, 3]),
        "total_encounters": int(df.iloc[0, 4]),
        "earliest": df.iloc[0, 1],
        "latest": df.iloc[0, 2]
    }

def get_modality_usage():
    """
    Query 5: Modality Usage - Distribution by imaging type
    Uses fact_encounters
    """
    query = """
    SELECT 
        f.modality,
        f.body_part,
        COUNT(*) AS procedure_count,
        COUNT(DISTINCT f.patient_id) AS unique_patients,
        COUNT(DISTINCT f.facility_id) AS facilities_using
    FROM fact_encounters f
    GROUP BY f.modality, f.body_part
    ORDER BY procedure_count DESC
    LIMIT 15;
    """
    return pd.read_sql_query(query, get_db_connection())

def get_facility_performance():
    """
    Query 6: Facility Performance - Encounters by facility
    Uses fact_encounters and dim_facility
    """
    query = """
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
    """
    return pd.read_sql_query(query, get_db_connection())

def get_severity_analysis():
    """
    Query 7: Severity Analysis - High-risk diagnoses by demographics
    Uses fact_encounters, dim_patient, and dim_diagnosis
    """
    query = """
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
    ORDER BY case_count DESC
    LIMIT 10;
    """
    return pd.read_sql_query(query, get_db_connection())

def get_diagnosis_cooccurrence():
    """
    Query 15: Diagnosis Co-occurrence - Top diagnosis pairs
    Uses encounter_diagnoses and diagnoses tables
    """
    query = """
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
    HAVING COUNT(*) >= 2
    ORDER BY co_occurrence_count DESC
    LIMIT 10;
    """
    return pd.read_sql_query(query, get_db_connection())

# --- Gradio Interface ---
def build_dashboard():
    """Fetches data and builds the Gradio dashboard components."""
    try:
        print("🔍 Fetching data from DWH...")
        # Fetch data using the updated functions
        df_monthly = get_monthly_encounters()
        df_top = get_top_diagnoses(10)
        df_age = get_diagnoses_by_age_group()
        metrics = get_avg_studies_per_patient()
        df_modality = get_modality_usage()
        df_facility = get_facility_performance()
        df_severity = get_severity_analysis()
        df_cooccur = get_diagnosis_cooccurrence()
        print("✅ Data fetched successfully from DWH.")

        # --- Create Visualizations ---
        print("🎨 Creating visualizations...")

        # Chart 1: Monthly Trend
        if not df_monthly.empty:
            fig1 = px.line(
                df_monthly,
                x='date',
                y='encounter_count',
                title="Monthly Clinical Encounters",
                labels={'encounter_count': 'Number of Encounters', 'date': 'Month'},
                markers=True,
                hover_data=['unique_patients', 'month_name']
            )
            fig1.update_layout(xaxis_title="Month", yaxis_title="Encounter Count")
        else:
            fig1 = go.Figure()
            fig1.add_annotation(text="No encounter data available", xref="paper", yref="paper", x=0.5, y=0.5, showarrow=False)

        # Chart 2: Top Diagnoses
        if not df_top.empty:
            fig2 = px.bar(
                df_top,
                y='diagnosis',
                x='total_occurrences',
                orientation='h',
                title="🩺 Top 10 Diagnoses",
                labels={'total_occurrences': 'Total Occurrences', 'diagnosis': 'Diagnosis'},
                color='severity',
                hover_data=['unique_patients', 'pct_of_total']
            )
            fig2.update_layout(yaxis={'categoryorder':'total ascending'}, xaxis_title="Total Occurrences", yaxis_title="Diagnosis")
        else:
            fig2 = go.Figure()
            fig2.add_annotation(text="No diagnosis data available", xref="paper", yref="paper", x=0.5, y=0.5, showarrow=False)

        # Chart 3: By Age Group
        if not df_age.empty:
            fig3 = px.bar(
                df_age,
                x='diagnosis',
                y='frequency',
                color='age_group',
                title="Top Diagnoses by Age Group",
                labels={'frequency': 'Frequency', 'diagnosis': 'Diagnosis', 'age_group': 'Age Group'},
                hover_data=['severity', 'pct_in_group']
            )
            fig3.update_xaxes(tickangle=45)
            fig3.update_layout(xaxis_title="Diagnosis", yaxis_title="Frequency")
        else:
            fig3 = go.Figure()
            fig3.add_annotation(text="No diagnosis-by-age data available", xref="paper", yref="paper", x=0.5, y=0.5, showarrow=False)

        # Chart 4: Modality Usage
        if not df_modality.empty:
            fig4 = px.bar(
                df_modality,
                x='modality',
                y='procedure_count',
                color='body_part',
                title="🔬 Imaging Modality Usage by Body Part",
                labels={'procedure_count': 'Procedure Count', 'modality': 'Modality', 'body_part': 'Body Part'},
                hover_data=['unique_patients', 'facilities_using']
            )
            fig4.update_layout(xaxis_title="Modality", yaxis_title="Procedure Count")
        else:
            fig4 = go.Figure()
            fig4.add_annotation(text="No modality data available", xref="paper", yref="paper", x=0.5, y=0.5, showarrow=False)

        # Chart 5: Facility Performance
        if not df_facility.empty:
            fig5 = px.bar(
                df_facility,
                x='facility_name',
                y='total_encounters',
                title="Facility Performance",
                labels={'total_encounters': 'Total Encounters', 'facility_name': 'Facility'},
                color='city',
                hover_data=['unique_patients', 'unique_diagnoses']
            )
            fig5.update_xaxes(tickangle=45)
            fig5.update_layout(xaxis_title="Facility", yaxis_title="Total Encounters")
        else:
            fig5 = go.Figure()
            fig5.add_annotation(text="No facility data available", xref="paper", yref="paper", x=0.5, y=0.5, showarrow=False)

        # Chart 6: Severity Analysis
        if not df_severity.empty:
            fig6 = px.sunburst(
                df_severity,
                path=['age_group', 'sex', 'severity'],
                values='case_count',
                title="⚠️ High-Risk Cases by Demographics",
                color='case_count',
                hover_data=['affected_patients']
            )
        else:
            fig6 = go.Figure()
            fig6.add_annotation(text="No severity data available", xref="paper", yref="paper", x=0.5, y=0.5, showarrow=False)

        # Chart 7: Diagnosis Co-occurrence
        if not df_cooccur.empty:
            fig7 = px.bar(
                df_cooccur,
                x='co_occurrence_count',
                y=[f"{row['diagnosis_1']} + {row['diagnosis_2']}" for _, row in df_cooccur.iterrows()],
                orientation='h',
                title="Top Diagnosis Co-occurrences",
                labels={'x': 'Co-occurrence Count', 'y': 'Diagnosis Pair'},
                hover_data=['unique_encounters']
            )
            fig7.update_layout(yaxis={'categoryorder':'total ascending'}, xaxis_title="Co-occurrence Count", yaxis_title="Diagnosis Pair")
        else:
            fig7 = go.Figure()
            fig7.add_annotation(text="No significant co-occurrences found", xref="paper", yref="paper", x=0.5, y=0.5, showarrow=False)

        # Metrics
        metric_md = f"""
        ### Key Metrics
        - **Average Studies per Patient**: {metrics['avg']:.2f}
        - **Total Patients**: {metrics['total_patients']:,}
        - **Total Encounters**: {metrics['total_encounters']:,}
        - **Date Range**: {metrics['earliest']} to {metrics['latest']}
        """

        print("✅ Dashboard components built successfully.")
        return fig1, fig2, fig3, fig4, fig5, fig6, fig7, metric_md

    except psycopg2.Error as e:
        error_msg = f"❌ Database Error: {e}"
        print(error_msg)
        empty_fig = go.Figure()
        empty_fig.add_annotation(text=error_msg, xref="paper", yref="paper", x=0.5, y=0.5, showarrow=False)
        return empty_fig, empty_fig, empty_fig, empty_fig, empty_fig, empty_fig, empty_fig, error_msg
    except Exception as e:
        error_msg = f"❌ Unexpected Error: {e}"
        print(error_msg)
        empty_fig = go.Figure()
        empty_fig.add_annotation(text=error_msg, xref="paper", yref="paper", x=0.5, y=0.5, showarrow=False)
        return empty_fig, empty_fig, empty_fig, empty_fig, empty_fig, empty_fig, empty_fig, error_msg

# Gradio UI
with gr.Blocks(title="eFiche Clinical Analytics Dashboard", theme=gr.themes.Soft()) as demo:
    gr.Markdown("# eFiche Clinical Analytics Dashboard")
    gr.Markdown("**Live insights from the Data Warehouse** - Powered by PostgreSQL DWH Star Schema")

    with gr.Row():
        metric_output = gr.Markdown()

    gr.Markdown("---")
    gr.Markdown("## Temporal & Volume Analysis")
    
    with gr.Row():
        with gr.Column(scale=1):
            plot1 = gr.Plot(label="Monthly Encounters")
        with gr.Column(scale=1):
            plot2 = gr.Plot(label="Top Diagnoses")

    gr.Markdown("---")
    gr.Markdown("## Patient Demographics & Clinical Patterns")
    
    with gr.Row():
        with gr.Column(scale=1):
            plot3 = gr.Plot(label="Diagnoses by Age Group")
        with gr.Column(scale=1):
            plot4 = gr.Plot(label="Modality Usage")

    gr.Markdown("---")
    gr.Markdown("## Facility Performance & Risk Analysis")
    
    with gr.Row():
        with gr.Column(scale=1):
            plot5 = gr.Plot(label="Facility Performance")
        with gr.Column(scale=1):
            plot6 = gr.Plot(label="High-Risk Cases")

    gr.Markdown("---")
    gr.Markdown("## Advanced Analytics")
    
    with gr.Row():
        plot7 = gr.Plot(label="Diagnosis Co-occurrences")

    gr.Markdown("---")
    
    with gr.Row():
        refresh_btn = gr.Button("🔄 Refresh Data", variant="primary", size="lg")

    # Attach the function to the button click and initial load
    refresh_event = refresh_btn.click(
        fn=build_dashboard,
        inputs=[],
        outputs=[plot1, plot2, plot3, plot4, plot5, plot6, plot7, metric_output]
    )
    # Load data on dashboard start
    demo.load(
        fn=build_dashboard,
        inputs=[],
        outputs=[plot1, plot2, plot3, plot4, plot5, plot6, plot7, metric_output]
    )

# Launch the dashboard
if __name__ == "__main__":
    print("Launching eFiche Analytics Dashboard...")
    demo.launch(
        server_name="127.0.0.1",
        server_port=7860,
        show_error=True,
        inbrowser=True,
        quiet=False
    )