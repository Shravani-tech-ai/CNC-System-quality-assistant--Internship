# agents/oee_agent.py
import os
import re
import json
import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime, date
from decimal import Decimal
from dotenv import load_dotenv
import google.generativeai as genai
from google.genai import Client

load_dotenv()

# ------------------------------
# DB config
# ------------------------------
DB_HOST = os.getenv("CSV_DB_HOST") or os.getenv("DB_HOST")
DB_NAME = os.getenv("CSV_DB_NAME") or os.getenv("DB_NAME")
DB_USER = os.getenv("CSV_DB_USER") or os.getenv("DB_USER")
DB_PASSWORD = os.getenv("CSV_DB_PASSWORD") or os.getenv("DB_PASSWORD")
DB_PORT = int(os.getenv("CSV_DB_PORT", 5432))

# ------------------------------
# Gemini config
# ------------------------------
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)
    gemini_client = Client(api_key=GEMINI_API_KEY)
else:
    gemini_client = None


# ------------------------------
# DB connection
# ------------------------------
def get_db_connection():
    return psycopg2.connect(
        host=DB_HOST,
        database=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        port=DB_PORT
    )


# ------------------------------
# Helpers
# ------------------------------
def json_serializer(obj):
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return float(obj)
    return str(obj)


def get_table_columns(table_name="cnc.ft_oee_analysis"):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(f"""
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_name = '{table_name.split('.')[-1]}'
    """)
    cols = {row[0]: row[1] for row in cursor.fetchall()}
    cursor.close()
    conn.close()
    return cols


def get_sample_row(table_name="cnc.ft_oee_analysis"):
    conn = get_db_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    cursor.execute(f"SELECT * FROM {table_name} LIMIT 1")
    row = cursor.fetchone()
    cursor.close()
    conn.close()
    return row if row else {}


def extract_json_paths(data, prefix=""):
    paths = {}
    if isinstance(data, dict):
        for k, v in data.items():
            full_key = f"{prefix}->{k}" if prefix else k
            if isinstance(v, dict):
                paths.update(extract_json_paths(v, full_key))
            elif isinstance(v, list) and v:
                if isinstance(v[0], dict):
                    paths.update(extract_json_paths(v[0], f"{full_key}[0]"))
                else:
                    paths[full_key] = f"array[{type(v[0]).__name__}]"
            else:
                paths[full_key] = type(v).__name__
    return paths


def normalize_date(date_str: str) -> str:
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(date_str, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return date_str


# ------------------------------
# SQL + Gemini agent
# ------------------------------
def oee_generate_answer(user_prompt, table_name="cnc.ft_oee_analysis", v2tenant=None):
    if not gemini_client:
        return {"error": "Gemini not available"}

    columns = get_table_columns(table_name)
    sample_row = get_sample_row(table_name)
    json_paths = {
        col: extract_json_paths(sample_row[col])
        for col, dtype in columns.items()
        if dtype in ("json", "jsonb") and sample_row.get(col)
    }

    system_prompt = f"""
You are a PostgreSQL expert. Generate SQL for table '{table_name}'.
Columns: {', '.join(columns.keys())}
Detected JSON structure: {json.dumps(json_paths, indent=2)}
User request: {user_prompt}
V2tenant: {v2tenant}
Rules:
1. Use -> for JSON objects, ->> for scalar values.
2. Cast numbers where aggregation is applied.
3. If the request mentions a JSON key, return full JSON object.
4. Always alias extracted JSON fields with valid names (use col_ prefix if numeric).
5. Convert dates into 'YYYY-MM-DD' automatically.
6. Output ONLY the SQL query.
"""
    response = gemini_client.models.generate_content(
        model="gemini-2.5-flash",
        contents=system_prompt
    )

    sql_text = re.sub(r"```(?:sql)?", "", response.text.strip()).strip()
    sql_text = re.sub(r"AS\s+\"?(\d+)\"?", lambda m: f"AS col_{m.group(1)}", sql_text)
    sql_text = re.sub(r"'(\d{1,2}[-/]\d{1,2}[-/]\d{4})'",
                      lambda m: f"'{normalize_date(m.group(1))}'",
                      sql_text)
    sql_text = re.sub(r"jsonb_array_elements\(([^)]+)\)", r"jsonb_array_elements((\1)::jsonb)", sql_text)

    # Execute SQL
    conn = get_db_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    cursor.execute(sql_text)
    rows = cursor.fetchall()
    cursor.close()
    conn.close()

    if not rows:
        return {"message": "⚠️ No results found."}

    return json.loads(json.dumps(rows, default=json_serializer, indent=2))
