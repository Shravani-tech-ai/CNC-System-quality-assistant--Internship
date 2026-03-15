import os
import re
import json
from datetime import datetime, date
from decimal import Decimal
from dotenv import load_dotenv
from psycopg2.extras import RealDictCursor

from db import get_db_connection
from prompts.oee_prompts import build_oee_prompt
from gemini_client import generate_text

load_dotenv()


def json_serializer(obj):
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return float(obj)
    return str(obj)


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


def get_table_columns(table_name="cnc.ft_oee_analysis"):
    schema_name, tbl_name = table_name.split(".")
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_schema = %s AND table_name = %s
    """, (schema_name, tbl_name))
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


def is_safe_select_query(sql_text: str) -> bool:
    cleaned = sql_text.strip().lower()

    if not cleaned.startswith("select"):
        return False

    forbidden = ["insert ", "update ", "delete ", "drop ", "alter ", "truncate ", "create ", "grant ", "revoke "]
    if any(word in cleaned for word in forbidden):
        return False

    if ";" in cleaned[:-1]:
        return False

    return True


def oee_generate_answer(user_prompt, table_name="cnc.ft_oee_analysis", v2tenant=None):
    columns = get_table_columns(table_name)
    sample_row = get_sample_row(table_name)

    json_paths = {
        col: extract_json_paths(sample_row[col])
        for col, dtype in columns.items()
        if dtype in ("json", "jsonb") and sample_row.get(col)
    }

    system_prompt = build_oee_prompt(user_prompt, table_name, columns, json_paths, v2tenant)
    sql_text = generate_text(system_prompt)

    if not sql_text or "i cannot determine the answer" in sql_text.lower():
        return {"message": "I cannot determine the answer from the available data."}

    sql_text = re.sub(r"```(?:sql)?", "", sql_text).strip()
    sql_text = re.sub(r"AS\s+\"?(\d+)\"?", lambda m: f"AS col_{m.group(1)}", sql_text)
    sql_text = re.sub(
        r"'(\d{1,2}[-/]\d{1,2}[-/]\d{4})'",
        lambda m: f"'{normalize_date(m.group(1))}'",
        sql_text
    )
    sql_text = re.sub(r"jsonb_array_elements\(([^)]+)\)", r"jsonb_array_elements((\1)::jsonb)", sql_text)

    if not is_safe_select_query(sql_text):
        return {"error": "Generated SQL failed safety validation."}

    conn = get_db_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute(sql_text)
        rows = cursor.fetchall()
    except Exception as e:
        cursor.close()
        conn.close()
        return {"error": f"SQL execution failed: {e}"}

    cursor.close()
    conn.close()

    if not rows:
        return {"message": "No results found."}

    return json.loads(json.dumps(rows, default=json_serializer))