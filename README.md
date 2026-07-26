# Text-to-SQL Query Assistant

Ask business questions in plain English — *"What were the top 5 products by
revenue last year?"* — and get back a generated SQL query, the query
results, and an auto-generated chart. No SQL knowledge required on the
user's end.

Built to explore where **Generative AI meets traditional data analytics**:
instead of a chatbot that talks *about* your data, this ships an assistant
that safely *queries* it.

## Demo

```
Q: What is the total revenue?
→ SELECT ROUND(SUM(oi.quantity * oi.unit_price), 2) AS total_revenue
  FROM order_items oi JOIN orders o ON o.order_id = oi.order_id
  WHERE o.status = 'Completed';
→ ₹4,650,386.62
```

```
Q: Show me the top 5 products by revenue
→ SELECT p.name, p.category, SUM(oi.quantity * oi.unit_price) AS revenue
  FROM order_items oi JOIN products p ON p.product_id = oi.product_id
  GROUP BY p.product_id ORDER BY revenue DESC LIMIT 5;
→ [table + bar chart of top 5 products]
```

## Features

- **Natural language → SQL** via an LLM (OpenRouter, OpenAI-compatible), grounded with the live database schema so it only references real tables/columns.
- **Safety layer** — every generated query is validated before execution: single statements only, `SELECT`-only, and a blocklist of destructive keywords (`DROP`, `DELETE`, `UPDATE`, `ALTER`, etc.). Anything else is rejected, never run.
- **Auto-visualization** — single-metric-by-category results are automatically charted.
- **Query history** — every question, its generated SQL, and results stay visible in the session for easy comparison.
- **Offline demo mode** — works out of the box with zero API key via a small pattern-matched fallback, so anyone can clone and try it immediately.

## Architecture

```
User question (Streamlit UI)
        │
        ▼
Schema introspection (SQLite PRAGMA) ──► grounds the LLM in real table/column names
        │
        ▼
LLM prompt (system rules + schema + question)
        │
        ▼
Generated SQL
        │
        ▼
Safety validator ──► reject if not a single, read-only SELECT
        │
        ▼
Execute against SQLite ──► pandas DataFrame
        │
        ▼
Render: table + auto chart (Plotly)
```

## Tech Stack

Python · Streamlit · SQLite · Pandas · Plotly · OpenRouter (LLM API) · Prompt Engineering

## Setup

```bash
git clone <this-repo>
cd text-to-sql-assistant
pip install -r requirements.txt

# Build the sample database (e-commerce data: customers, products, orders)
python db_setup.py

# (Optional) enable full LLM mode — otherwise runs in offline demo mode
cp .env.example .env
# edit .env and add your OPENROUTER_API_KEY

streamlit run app.py
```

## Sample Database

A synthetic e-commerce dataset (120 customers, 25 products across 5
categories, 500 orders, ~1,280 order line items) is generated locally by
`db_setup.py` — no external data download required, and safe to demo
publicly since it contains no real customer data.

## Why this project

Most "Data Analyst" portfolios stop at SQL + dashboards. This project was
built to demonstrate the layer most teams are actively trying to figure out
right now: letting non-technical stakeholders query structured data in plain
English, safely, without a human analyst in the loop for every question —
while keeping a human-readable SQL query visible for verification and trust.

## Possible Extensions

- Swap SQLite for Postgres/BigQuery/Snowflake via a configurable connection string
- Add conversation memory for multi-turn follow-up questions ("now break that down by month")
- Add a feedback loop where corrected SQL is logged for future fine-tuning
- Support write-back to a vector store for RAG over query history + business glossary
