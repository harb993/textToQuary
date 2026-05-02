"""
LangChain SQL Agent with streaming pipeline events.
Each stage of the text-to-SQL process is emitted as an event
so the frontend can visualize the entire pipeline in real-time.
"""
import time
import json
import re
from typing import AsyncGenerator

from langchain_community.utilities import SQLDatabase
from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage, SystemMessage
from sqlalchemy import text

from database import get_engine, get_db_schema, DB_URL


def _build_schema_text(engine) -> str:
    """Build a compact schema description for the LLM prompt."""
    schema = get_db_schema(engine)
    lines = []
    for table, info in schema.items():
        cols = ", ".join(
            f"{c['name']} ({c['type']}{'  PK' if c['pk'] else ''})"
            for c in info["columns"]
        )
        lines.append(f"  {table}: {cols}  [{info['row_count']} rows]")
    return "\n".join(lines)


async def run_query_pipeline(natural_query: str) -> AsyncGenerator[dict, None]:
    """
    Run the full text-to-SQL pipeline and yield events for each stage.
    Each event is a dict: {"stage": str, "data": any, "status": str}
    """
    engine = get_engine()

    # ── Stage 1: Schema Discovery ───────────────────────────────────
    yield {"stage": "schema_discovery", "status": "running", "data": None}
    schema = get_db_schema(engine)
    schema_text = _build_schema_text(engine)
    table_names = list(schema.keys())
    yield {
        "stage": "schema_discovery",
        "status": "done",
        "data": {
            "tables": table_names,
            "details": {
                name: {
                    "columns": info["columns"],
                    "row_count": info["row_count"],
                }
                for name, info in schema.items()
            },
        },
    }

    # ── Stage 2: Prompt Assembly ────────────────────────────────────
    yield {"stage": "prompt_assembly", "status": "running", "data": None}

    system_prompt = f"""You are an expert SQL analyst. Given a natural language question, generate a valid SQLite SQL query.

DATABASE SCHEMA:
{schema_text}

RULES:
- Output ONLY the SQL query, nothing else.
- Use proper SQLite syntax.
- Use table aliases for readability.
- If the question is ambiguous, make reasonable assumptions.
- Never use DELETE, DROP, UPDATE, INSERT, ALTER, or any DDL/DML statements.
- Only use SELECT statements.
"""

    yield {
        "stage": "prompt_assembly",
        "status": "done",
        "data": {
            "system_prompt": system_prompt,
            "user_query": natural_query,
        },
    }

    # ── Stage 3: LLM Thinking ──────────────────────────────────────
    yield {"stage": "llm_thinking", "status": "running", "data": None}

    llm = ChatOllama(
        model="minimax-m2.5:cloud",
        temperature=0,
    )

    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=natural_query),
    ]

    full_response = ""
    start_time = time.time()

    async for chunk in llm.astream(messages):
        token = chunk.content
        if token:
            full_response += token
            yield {
                "stage": "llm_thinking",
                "status": "streaming",
                "data": {"token": token, "accumulated": full_response},
            }

    elapsed_llm = round(time.time() - start_time, 2)
    yield {
        "stage": "llm_thinking",
        "status": "done",
        "data": {"full_response": full_response, "elapsed_seconds": elapsed_llm},
    }

    # ── Stage 4: SQL Extraction ─────────────────────────────────────
    yield {"stage": "sql_extraction", "status": "running", "data": None}

    # Try to extract SQL from code blocks first, else use the full response
    sql_match = re.search(r"```(?:sql)?\s*(.*?)```", full_response, re.DOTALL)
    if sql_match:
        sql_query = sql_match.group(1).strip()
    else:
        # Clean up the response — take lines thavggt look like SQL
        sql_query = full_response.strip()
        # Remove any markdown artifacts
        sql_query = re.sub(r"^```\w*\n?", "", sql_query)
        sql_query = re.sub(r"\n?```$", "", sql_query)

    # Safety check
    dangerous = re.search(
        r"\b(DROP|DELETE|UPDATE|INSERT|ALTER|CREATE|TRUNCATE)\b",
        sql_query,
        re.IGNORECASE,
    )
    if dangerous:
        yield {
            "stage": "sql_extraction",
            "status": "error",
            "data": {"error": "Dangerous SQL detected. Only SELECT queries are allowed."},
        }
        return

    yield {
        "stage": "sql_extraction",
        "status": "done",
        "data": {"sql": sql_query},
    }

    # ── Stage 5: SQL Execution ──────────────────────────────────────
    yield {"stage": "sql_execution", "status": "running", "data": None}

    try:
        exec_start = time.time()
        with engine.connect() as conn:
            result = conn.execute(text(sql_query))
            columns = list(result.keys())
            rows = [dict(zip(columns, row)) for row in result.fetchall()]
        exec_time = round(time.time() - exec_start, 4)

        yield {
            "stage": "sql_execution",
            "status": "done",
            "data": {
                "columns": columns,
                "rows": rows,
                "row_count": len(rows),
                "execution_time_seconds": exec_time,
            },
        }
    except Exception as e:
        yield {
            "stage": "sql_execution",
            "status": "error",
            "data": {"error": str(e)},
        }
        return

    # ── Stage 6: Complete ───────────────────────────────────────────
    yield {
        "stage": "complete",
        "status": "done",
        "data": {
            "summary": f"Found {len(rows)} row(s) in {exec_time}s (LLM: {elapsed_llm}s)",
        },
    }
