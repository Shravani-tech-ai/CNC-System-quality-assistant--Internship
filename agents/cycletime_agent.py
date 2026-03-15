import os
import json
import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from dotenv import load_dotenv
from db import get_db_connection
from prompts.cycletime_prompts import build_prompt
from gemini_client import generate_text

load_dotenv()


def parse_relative_dates(text: str):
    text = text.lower()
    today = date.today()
    start_date = end_date = None

    m_week = re.search(r"(first|second|third|fourth|last)\s+week\s+of\s+(\w+)", text)
    if m_week:
        week_map = {"first": 0, "second": 1, "third": 2, "fourth": 3, "last": -1}
        week_number = week_map[m_week.group(1)]
        month_name = m_week.group(2)

        try:
            month_number = datetime.strptime(month_name, "%B").month
        except ValueError:
            try:
                month_number = datetime.strptime(month_name, "%b").month
            except ValueError:
                return None, None

        first_day_month = date(today.year, month_number, 1)

        if week_number >= 0:
            start_date = first_day_month + timedelta(days=week_number * 7)
            end_date = start_date + timedelta(days=6)
        else:
            if month_number == 12:
                first_day_next_month = date(today.year + 1, 1, 1)
            else:
                first_day_next_month = date(today.year, month_number + 1, 1)
            last_day_month = first_day_next_month - timedelta(days=1)
            start_date = last_day_month - timedelta(days=6)
            end_date = last_day_month

        return start_date, end_date

    m_range = re.search(r"(\d{1,2})-(\d{1,2})\s+of\s+(\w+)", text)
    if m_range:
        day_start, day_end, month_name = int(m_range.group(1)), int(m_range.group(2)), m_range.group(3)
        try:
            month_number = datetime.strptime(month_name, "%B").month
        except ValueError:
            try:
                month_number = datetime.strptime(month_name, "%b").month
            except ValueError:
                return None, None

        return date(today.year, month_number, day_start), date(today.year, month_number, day_end)

    if "today" in text:
        return today, today
    elif "yesterday" in text:
        d = today - timedelta(days=1)
        return d, d
    elif "last week" in text:
        last_sunday = today - timedelta(days=today.weekday() + 1)
        start_date = last_sunday - timedelta(days=6)
        return start_date, last_sunday
    elif "this week" in text:
        start_date = today - timedelta(days=today.weekday())
        return start_date, today
    elif "last month" in text:
        first_day_this_month = today.replace(day=1)
        last_day_last_month = first_day_this_month - timedelta(days=1)
        start_date = last_day_last_month.replace(day=1)
        return start_date, last_day_last_month
    elif "this month" in text:
        return today.replace(day=1), today

    date_match = re.search(r"(\d{4}-\d{2}-\d{2}|\d{2}-\d{2}-\d{4})", text)
    if date_match:
        d = date_match.group(1)
        if len(d.split("-")[0]) == 4:
            parsed = datetime.strptime(d, "%Y-%m-%d").date()
        else:
            parsed = datetime.strptime(d, "%d-%m-%Y").date()
        return parsed, parsed

    return None, None


def extract_filters(query: str):
    tenantid = None
    machineid = None

    tenant_match = re.search(r"tenant\s*(\d+)", query, re.IGNORECASE)
    if tenant_match:
        tenantid = int(tenant_match.group(1))

    machine_match = re.search(r"machine\s*([A-Za-z0-9_\-]+)", query, re.IGNORECASE)
    if machine_match:
        machineid = machine_match.group(1)

    return tenantid, machineid


def fetch_filtered_rows(tenantid=None, start_date=None, end_date=None, machineid=None, limit: int = 100):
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

    query += " ORDER BY date DESC LIMIT %s"
    params.append(limit)

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(query, tuple(params))
    columns = [desc[0] for desc in cur.description]
    rows = cur.fetchall()
    cur.close()
    conn.close()

    results = []
    for row in rows:
        row_dict = {k: v for k, v in zip(columns, row)}

        for k, v in row_dict.items():
            if isinstance(v, str):
                try:
                    row_dict[k] = json.loads(v)
                except Exception:
                    pass
            elif isinstance(v, (date, datetime)):
                row_dict[k] = v.isoformat()
            elif isinstance(v, Decimal):
                row_dict[k] = float(v)
            elif v is None:
                row_dict[k] = None

        results.append(row_dict)

    return results


def cycletime_generate_answer(user_query: str):
    tenantid, machineid = extract_filters(user_query)
    start_date, end_date = parse_relative_dates(user_query)
    rows = fetch_filtered_rows(tenantid, start_date, end_date, machineid)

    if not rows:
        return {"answer": "No data found matching your query.", "sources": []}

    prompt = build_prompt(user_query, rows)
    answer = generate_text(prompt)

    if not answer or "i cannot determine" in answer.lower():
        return {"answer": "I cannot determine the answer from the available data.", "sources": []}

    return {"answer": answer, "sources": []}