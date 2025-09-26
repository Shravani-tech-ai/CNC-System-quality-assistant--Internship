import os
import json
import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from dotenv import load_dotenv
from google.generativeai import GenerativeModel, configure
from db import get_db_connection  # synchronous psycopg2 connection

load_dotenv()

# Gemini setup
configure(api_key=os.getenv("GEMINI_API_KEY"))
GEMINI_MODEL_NAME = os.getenv("GEMINI_MODEL_NAME", "models/gemini-2.0-flash")


# -------------------------------
# Helpers: Parse relative dates
# -------------------------------
def parse_relative_dates(text: str):
    today = date.today()
    start_date = end_date = None
    text = text.lower()

    if "today" in text:
        start_date = end_date = today
    elif "yesterday" in text or "previous day" in text or "last day" in text:
        start_date = end_date = today - timedelta(days=1)
    elif "last week" in text or "previous week" in text:
        last_sunday = today - timedelta(days=today.weekday() + 1)
        start_date = last_sunday - timedelta(days=6)
        end_date = last_sunday
    elif "this week" in text:
        start_date = today - timedelta(days=today.weekday())
        end_date = today
    elif "last month" in text or "previous month" in text:
        first_day_this_month = today.replace(day=1)
        last_day_last_month = first_day_this_month - timedelta(days=1)
        start_date = last_day_last_month.replace(day=1)
        end_date = last_day_last_month
    elif "this month" in text:
        start_date = today.replace(day=1)
        end_date = today
    else:
        m = re.search(r"last (\d+) days?", text)
        if m:
            n = int(m.group(1))
            start_date = today - timedelta(days=n)
            end_date = today

    # Explicit date format
    date_match = re.search(r"(\d{4}-\d{2}-\d{2}|\d{2}-\d{2}-\d{4})", text)
    if date_match:
        d = date_match.group(1)
        if "-" in d:
            parts = d.split("-")
            if len(parts[0]) == 4:
                start_date = end_date = datetime.strptime(d, "%Y-%m-%d").date()
            else:
                start_date = end_date = datetime.strptime(d, "%d-%m-%Y").date()
    return start_date, end_date


# -------------------------------
# Extract filters
# -------------------------------
def extract_filters(query: str):
    tenantid = None
    machineid = None
    tenant_match = re.search(r"tenant\s*(\d+)", query, re.IGNORECASE)
    if tenant_match:
        tenantid = int(tenant_match.group(1))
    machine_match = re.search(r"machine\s*([A-Za-z0-9]+)", query, re.IGNORECASE)
    if machine_match:
        machineid = machine_match.group(1)
    return tenantid, machineid


# -------------------------------
# Fetch filtered rows (sync psycopg2)
# -------------------------------
def fetch_filtered_rows(tenantid=None, start_date=None, end_date=None, machineid=None):
    query = "SELECT * FROM cnc.ft_cycletime_analysis WHERE TRUE"
    params = []

    if tenantid is not None:
        query += " AND tenantid = %s"
        params.append(tenantid)
    if start_date is not None:
        if end_date is not None and start_date != end_date:
            query += " AND date BETWEEN %s AND %s"
            params.extend([start_date, end_date])
        else:
            query += " AND date = %s"
            params.append(start_date)
    if machineid is not None:
        query += " AND LOWER(machineid) = LOWER(%s)"
        params.append(machineid)

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(query, tuple(params))
    columns = [desc[0] for desc in cur.description]
    rows = cur.fetchall()
    cur.close()
    conn.close()

    results = []
    for row in rows:
        row_dict = {k: None if v is None else v for k, v in zip(columns, row)}
        for k, v in row_dict.items():
            if isinstance(v, str):
                try:
                    row_dict[k] = json.loads(v)
                except:
                    pass
            elif isinstance(v, (date, datetime)):
                row_dict[k] = v.isoformat()
            elif isinstance(v, Decimal):
                row_dict[k] = float(v)
            elif v is None:
                row_dict[k] = {}
        results.append(row_dict)
    return results


# -------------------------------
# Generate answer with Gemini
# -------------------------------
def dynamic_prefilter_generate_answer(user_query: str):
    tenantid, machineid = extract_filters(user_query)
    start_date, end_date = parse_relative_dates(user_query)
    rows = fetch_filtered_rows(tenantid, start_date, end_date, machineid)

    if not rows:
        return {"answer": "No data found matching your query.", "sources": []}

    context = json.dumps(rows, indent=2)
    prompt = f"""
You are a CNC data analyst. Use only the filtered records below.
Do not fabricate any information.

Filtered CNC data:
{context}

Question: {user_query}
Answer using only the above data.
"""
    model = GenerativeModel(GEMINI_MODEL_NAME)
    gen_resp = model.generate_content(prompt)
    return {"answer": (gen_resp.text or "").strip(), "sources": []}
