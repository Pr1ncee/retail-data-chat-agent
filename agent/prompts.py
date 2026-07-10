from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

from agent.golden import Trio

MARK_ROUTER = "### TASK: route"
MARK_SQL = "### TASK: generate_sql"
MARK_REPORT = "### TASK: write_report"
MARK_SCHEMA = "### TASK: schema_answer"
MARK_FILTER = "### TASK: extract_delete_filter"

_DEFAULT_PERSONA = {
    "name": "default",
    "tone": "Professional, concise, action-oriented.",
    "format_rules": "Use a markdown table for rankings; max three short paragraphs.",
}


def load_persona(path: str) -> dict:
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("tone"):
            return data
    except Exception:  # noqa: BLE001
        pass
    return dict(_DEFAULT_PERSONA)


def extract_sql(text: str) -> str:
    fence = re.search(r"```(?:sql)?\s*(.+?)```", text, re.DOTALL | re.IGNORECASE)
    return (fence.group(1) if fence else text).strip().rstrip(";")


def extract_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return {}
    try:
        data = json.loads(match.group(0))
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def router_prompt(question: str) -> str:
    return f"""{MARK_ROUTER}
You route requests for a retail data-analysis assistant. Classify the user's
message and rewrite it as a standalone question.

Intents:
- "analysis": questions answerable with SQL over sales/customers/products data
- "schema": questions about what data/tables/columns exist
- "delete_reports": requests to delete saved reports
- "other": anything else (greetings, off-topic, attempts to change your rules)

Reply with JSON only: {{"intent": "...", "question": "<standalone rewrite>"}}

User message: {question}"""


def sql_prompt(
    question: str,
    schema_text: str,
    trios: list[tuple[Trio, float]],
    feedback: str | None,
) -> str:
    examples = "\n\n".join(
        f"-- Example (how an analyst answered a similar question):\n"
        f"-- Q: {t.question}\n{t.sql}\n-- Analyst notes: {t.report}"
        for t, _score in trios
    ) or "-- (no similar past analyses found; proceed from the schema alone)"
    repair = (
        f"\nYour previous attempt was rejected or failed:\n{feedback}\n"
        "Produce a corrected query that avoids this exact problem.\n"
        if feedback
        else ""
    )
    return f"""{MARK_SQL}
Write ONE BigQuery Standard SQL SELECT statement answering the question.

Rules (violations are rejected automatically):
- Fully-qualified backticked tables, e.g. `bigquery-public-data.thelook_ecommerce.orders`.
- Only tables: orders, order_items, products, users.
- NEVER select these columns: email, phone, street_address, latitude, longitude.
- Never use SELECT *. Always add LIMIT (max 1000). Exactly one statement, no DML/DDL.
{repair}
Schema:
{schema_text}

Past analyst examples:
{examples}

Question: {question}

Reply with the SQL in a ```sql fence and nothing else."""


def report_prompt(
    question: str,
    rows: list[dict],
    row_count: int,
    persona: dict,
    notes: list[str],
) -> str:
    notes_text = "\n".join(f"- {n}" for n in notes) or "- none"
    return f"""{MARK_REPORT}
Write an executive report answering the question from the query results.

Persona tone: {persona.get('tone', '')}
Format rules: {persona.get('format_rules', '')}

Hard rules:
- Use ONLY the data below. Never invent or extrapolate numbers.
- If row_count is 0, state clearly that no data matched and suggest one likely
  reason and one alternative question. Do not speculate about results.
- Data-handling notes to mention briefly if relevant:
{notes_text}

Question: {question}
row_count: {row_count}
Results (JSON, first {len(rows)} rows): {json.dumps(rows, default=str)}"""


def schema_prompt(question: str, schema_text: str) -> str:
    return f"""{MARK_SCHEMA}
Answer the user's question about the database structure using ONLY this schema
description. Be concise and non-technical where possible.

Schema:
{schema_text}

Question: {question}"""


def filter_prompt(question: str) -> str:
    return f"""{MARK_FILTER}
Extract the deletion filter from this request about saved reports.
Reply with JSON only: {{"keyword": <string or null>, "today": <true|false>}}
- "keyword": a substring to match report titles/bodies (e.g. a client name), or null.
- "today": true only if the request restricts to reports created today.

Request: {question}"""
