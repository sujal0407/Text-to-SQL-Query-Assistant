"""
llm_utils.py
------------
Handles:
    1. Database schema introspection (so the LLM knows what tables/columns exist)
    2. Prompt construction for natural-language -> SQL translation
    3. Calling an LLM (via OpenRouter, OpenAI-compatible) to generate SQL
    4. Safety validation so only read-only (SELECT) queries are ever executed
    5. A lightweight offline "demo mode" fallback for when no API key is set,
       so the app is fully explorable without any API cost.
"""

import os
import re
import sqlite3
import requests
from dotenv import load_dotenv

# Load the .env file
load_dotenv()

# ----------------------------------------------------------------------
# Config
# ----------------------------------------------------------------------
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini")
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

print("API KEY =", OPENROUTER_API_KEY)

# Only these statement types are ever allowed to execute against the DB.
BLOCKED_KEYWORDS = [
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE",
    "TRUNCATE", "REPLACE", "ATTACH", "DETACH", "PRAGMA", "VACUUM",
]


# ----------------------------------------------------------------------
# 1. Schema introspection
# ----------------------------------------------------------------------
def get_schema_string(db_path: str) -> str:
    """Return a compact text description of every table and its columns,
    formatted the way an LLM can use it as grounding context."""
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [row[0] for row in cur.fetchall()]

    lines = []
    for table in tables:
        cur.execute(f"PRAGMA table_info({table})")
        cols = cur.fetchall()  # (cid, name, type, notnull, dflt, pk)
        col_desc = ", ".join(f"{c[1]} {c[2]}" for c in cols)
        lines.append(f"{table}({col_desc})")

    conn.close()
    return "\n".join(lines)


# ----------------------------------------------------------------------
# 2. Prompt construction
# ----------------------------------------------------------------------
SYSTEM_PROMPT = """You are an expert SQLite analyst. Convert the user's natural
language question into a single, valid, read-only SQLite SELECT query.

Rules:
- Only output the SQL query. No explanations, no markdown fences, no comments.
- Only use SELECT statements. Never modify data.
- Only reference tables/columns that exist in the schema provided.
- Use JOINs where needed instead of subqueries when it improves clarity.
- If the question cannot be answered with the given schema, output exactly:
  SELECT 'UNSUPPORTED_QUESTION' AS error;
"""


def build_prompt(question: str, schema: str) -> list:
    user_content = f"Database schema:\n{schema}\n\nQuestion: {question}\n\nSQL query:"
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


# ----------------------------------------------------------------------
# 3. LLM call
# ----------------------------------------------------------------------
def generate_sql(question: str, schema: str) -> str:
    """Calls the LLM to translate a question into SQL. Falls back to a small
    offline pattern-matcher (demo mode) if no API key is configured."""
    if not OPENROUTER_API_KEY:
        return _demo_mode_sql(question)

    messages = build_prompt(question, schema)
    try:
        response = requests.post(
            OPENROUTER_URL,
            headers={
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": OPENROUTER_MODEL,
                "messages": messages,
                "temperature": 0,
                "max_tokens": 400,
            },
            timeout=30,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        return clean_sql(content)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"LLM request failed: {exc}") from exc


def clean_sql(raw: str) -> str:
    """Strip markdown fences / stray text so we're left with just the SQL."""
    sql = raw.strip()
    sql = re.sub(r"^```(sql)?", "", sql, flags=re.IGNORECASE).strip()
    sql = re.sub(r"```$", "", sql).strip()
    return sql


# ----------------------------------------------------------------------
# 4. Safety validation
# ----------------------------------------------------------------------
def is_safe_select(sql: str) -> bool:
    """Only allow single, read-only SELECT statements."""
    stripped = sql.strip().rstrip(";").strip()
    if not stripped:
        return False
    if ";" in stripped:  # disallow stacked statements
        return False
    upper = stripped.upper()
    if not upper.startswith("SELECT"):
        return False
    if any(re.search(rf"\b{kw}\b", upper) for kw in BLOCKED_KEYWORDS):
        return False
    return True


# ----------------------------------------------------------------------
# 5. Offline demo mode (no API key required)
# ----------------------------------------------------------------------
_DEMO_PATTERNS = [
    (r"top (\d+)?.*(product|item).*(revenue|sales)",
     lambda m: f"""SELECT p.name, p.category, SUM(oi.quantity * oi.unit_price) AS revenue
FROM order_items oi
JOIN products p ON p.product_id = oi.product_id
GROUP BY p.product_id
ORDER BY revenue DESC
LIMIT {m.group(1) or 5};"""),

    (r"(total|overall) revenue",
     lambda m: """SELECT ROUND(SUM(oi.quantity * oi.unit_price), 2) AS total_revenue
FROM order_items oi
JOIN orders o ON o.order_id = oi.order_id
WHERE o.status = 'Completed';"""),

    (r"revenue by category",
     lambda m: """SELECT p.category, ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue
FROM order_items oi
JOIN products p ON p.product_id = oi.product_id
GROUP BY p.category
ORDER BY revenue DESC;"""),

    (r"city.*revenue|revenue.*city",
     lambda m: """SELECT c.city, ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue
FROM order_items oi
JOIN orders o ON o.order_id = oi.order_id
JOIN customers c ON c.customer_id = o.customer_id
WHERE o.status = 'Completed'
GROUP BY c.city
ORDER BY revenue DESC;"""),

    (r"(number of|count).*(customer|customers)",
     lambda m: "SELECT COUNT(*) AS total_customers FROM customers;"),

    (r"(number of|count).*(order|orders)",
     lambda m: "SELECT COUNT(*) AS total_orders FROM orders;"),

    (r"cancel(led|lation)",
     lambda m: """SELECT COUNT(*) AS cancelled_orders
FROM orders
WHERE status = 'Cancelled';"""),

    (r"monthly.*(revenue|sales)|(revenue|sales).*by month",
     lambda m: """SELECT strftime('%Y-%m', o.order_date) AS month,
       ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue
FROM order_items oi
JOIN orders o ON o.order_id = oi.order_id
WHERE o.status = 'Completed'
GROUP BY month
ORDER BY month;"""),

    (r"top (\d+)?.*(customer)",
     lambda m: f"""SELECT c.name, ROUND(SUM(oi.quantity * oi.unit_price), 2) AS total_spent
FROM order_items oi
JOIN orders o ON o.order_id = oi.order_id
JOIN customers c ON c.customer_id = o.customer_id
WHERE o.status = 'Completed'
GROUP BY c.customer_id
ORDER BY total_spent DESC
LIMIT {m.group(1) or 5};"""),
]


def _demo_mode_sql(question: str) -> str:
    """Very small rule-based fallback so the app works without an API key.
    Matches common analytical question phrasings via regex."""
    q = question.lower()
    for pattern, builder in _DEMO_PATTERNS:
        match = re.search(pattern, q)
        if match:
            return builder(match).strip()

    return "SELECT 'UNSUPPORTED_QUESTION' AS error;"
