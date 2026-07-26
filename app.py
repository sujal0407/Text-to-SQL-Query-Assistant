"""
app.py
------
Text-to-SQL Query Assistant

A Streamlit app that lets a user ask business questions in plain English
("What were the top 5 products by revenue last year?") and get back:
    1. The SQL query an LLM generated for it
    2. The query results, run safely against a SQLite database
    3. An auto-generated chart when the result is chartable

Run with:
    streamlit run app.py
"""

import sqlite3
import time

import pandas as pd
import plotly.express as px
import streamlit as st

from llm_utils import (
    OPENROUTER_API_KEY,
    generate_sql,
    get_schema_string,
    is_safe_select,
)

DB_PATH = "sample.db"

st.set_page_config(page_title="Text-to-SQL Query Assistant", page_icon="🗃️", layout="wide")

# ------------------------------------------------------------------
# Session state
# ------------------------------------------------------------------
if "history" not in st.session_state:
    st.session_state.history = []  # list of dicts: question, sql, rows, elapsed

# ------------------------------------------------------------------
# Sidebar
# ------------------------------------------------------------------
with st.sidebar:
    st.title("🗃️ Text-to-SQL Assistant")
    st.caption("Ask business questions in plain English. The assistant writes "
               "and runs the SQL for you.")

    if OPENROUTER_API_KEY:
        st.success("LLM mode: connected via OpenRouter")
    else:
        st.warning(
            "No OPENROUTER_API_KEY set — running in **offline demo mode** "
            "with a small set of pattern-matched example questions. "
            "Set the env var to enable full free-form LLM queries."
        )

    st.divider()
    st.subheader("📋 Schema")
    st.code(get_schema_string(DB_PATH), language="text")

    st.divider()
    st.subheader("💡 Try asking")
    example_questions = [
        "What is the total revenue?",
        "Show me the top 5 products by revenue",
        "What is the revenue by category?",
        "Which city generates the most revenue?",
        "How many orders were cancelled?",
        "Show monthly revenue trend",
        "Who are the top 5 customers by spend?",
    ]
    for eq in example_questions:
        if st.button(eq, use_container_width=True, key=f"ex_{eq}"):
            st.session_state.pending_question = eq

    st.divider()
    if st.button("🗑️ Clear history", use_container_width=True):
        st.session_state.history = []
        st.rerun()

# ------------------------------------------------------------------
# Main panel
# ------------------------------------------------------------------
st.title("Ask your data a question")

default_q = st.session_state.pop("pending_question", "")
question = st.text_input(
    "Question",
    value=default_q,
    placeholder="e.g. What were the top 5 products by revenue this year?",
    label_visibility="collapsed",
)
ask_col, _ = st.columns([1, 5])
ask_clicked = ask_col.button("Ask", type="primary")

if ask_clicked and question.strip():
    schema = get_schema_string(DB_PATH)

    with st.spinner("Generating SQL..."):
        start = time.time()
        try:
            sql = generate_sql(question, schema)
        except Exception as exc:  # noqa: BLE001
            st.error(f"Could not generate SQL: {exc}")
            sql = None
        elapsed = time.time() - start

    if sql:
        record = {"question": question, "sql": sql, "elapsed": elapsed}

        if "UNSUPPORTED_QUESTION" in sql:
            st.warning(
                "The assistant couldn't map this question to the available "
                "schema. Try rephrasing, or check the example questions in "
                "the sidebar."
            )
            record["rows"] = None
        elif not is_safe_select(sql):
            st.error(
                "⚠️ Generated query failed the safety check (only single "
                "read-only SELECT statements are allowed) and was blocked "
                "from executing."
            )
            record["rows"] = None
        else:
            try:
                conn = sqlite3.connect(DB_PATH)
                df = pd.read_sql_query(sql, conn)
                conn.close()
                record["rows"] = df
            except Exception as exc:  # noqa: BLE001
                st.error(f"SQL execution failed: {exc}")
                record["rows"] = None

        st.session_state.history.insert(0, record)

# ------------------------------------------------------------------
# Results / history
# ------------------------------------------------------------------
for i, record in enumerate(st.session_state.history):
    with st.container(border=True):
        st.markdown(f"**Q: {record['question']}**")
        st.code(record["sql"], language="sql")

        df = record.get("rows")
        if df is not None and not df.empty:
            st.caption(f"{len(df)} row(s) · generated in {record['elapsed']:.2f}s")
            st.dataframe(df, use_container_width=True)

            # Auto-chart: if there's exactly one numeric column and one
            # categorical/text column, plot a bar chart.
            numeric_cols = df.select_dtypes(include="number").columns.tolist()
            other_cols = [c for c in df.columns if c not in numeric_cols]
            if len(numeric_cols) == 1 and len(other_cols) == 1 and len(df) <= 30:
                fig = px.bar(
                    df.sort_values(numeric_cols[0], ascending=False),
                    x=other_cols[0],
                    y=numeric_cols[0],
                    title=None,
                )
                st.plotly_chart(fig, use_container_width=True)
        elif df is not None and df.empty:
            st.info("Query ran successfully but returned no rows.")

    if i == 0:
        st.divider()
