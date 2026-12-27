"""Ask a business question in plain English. The model may only write SELECT queries against the
trusted `marts` schema; everything it writes is validated before it runs, and the SQL is always shown.

Usage:  ANTHROPIC_API_KEY=... python scripts/ask.py "What was revenue in June 2011?"
The guard (check_sql / run_safe_sql) is unit-tested. The live model call needs your own API key and
was NOT exercised in this repo's tests.
"""
import os
import re
import sys
from pathlib import Path

import duckdb

DB = Path(__file__).resolve().parent.parent / "dev.duckdb"
ALLOWED_SCHEMA = "marts"
FORBIDDEN = re.compile(r"\b(insert|update|delete|drop|alter|create|attach|copy|pragma|install|load|export|call)\b", re.I)


def check_sql(sql: str) -> str:
    """Return the cleaned query or raise ValueError. One SELECT/WITH statement, marts tables only."""
    s = sql.strip().rstrip(";").strip()
    if ";" in s:
        raise ValueError("only one statement allowed")
    if not re.match(r"^(select|with)\b", s, re.I):
        raise ValueError("only SELECT queries allowed")
    if FORBIDDEN.search(s):
        raise ValueError("query contains a forbidden keyword")
    if re.search(r"\b(raw|staging)\s*\.", s, re.I) or re.search(r"read_(csv|parquet|json)", s, re.I):
        raise ValueError("only the trusted marts schema may be queried")
    ctes = {c.lower() for c in re.findall(r"(?:\bwith|,)\s*([a-z_][a-z0-9_]*)\s+as\s*\(", s, re.I)}
    tables = re.findall(r"\b(?:from|join)\s+([a-z_][a-z0-9_\.]*)", s, re.I)
    for t in tables:
        if t.lower() in ctes:
            continue
        if not t.lower().startswith(ALLOWED_SCHEMA + "."):
            raise ValueError(f"table '{t}' is not in the {ALLOWED_SCHEMA} schema")
    return s


def run_safe_sql(sql: str, db: Path = DB):
    s = check_sql(sql)
    con = duckdb.connect(str(db), read_only=True)
    cur = con.execute(s)
    return [d[0] for d in cur.description], cur.fetchmany(50)


def schema_prompt(db: Path = DB) -> str:
    con = duckdb.connect(str(db), read_only=True)
    cols = con.execute("select table_name, string_agg(column_name, ', ' order by ordinal_position) "
                       "from information_schema.columns where table_schema='marts' group by 1").fetchall()
    return "\n".join(f"marts.{t}({c})" for t, c in cols) + "\n" + Path(__file__).resolve().parent.parent.joinpath("docs/METRICS.md").read_text()


def ask(question: str):
    import anthropic  # imported here so the guard and tests need no API package

    client = anthropic.Anthropic()
    msg = client.messages.create(
        model=os.environ.get("ASK_MODEL", "claude-sonnet-5-6"), max_tokens=600,
        system="You write one DuckDB SELECT query that answers the question using ONLY the marts tables "
               "and the metric definitions below. Reply with the SQL only.\n\n" + schema_prompt(),
        messages=[{"role": "user", "content": question}])
    sql = msg.content[0].text.strip().strip("`").removeprefix("sql").strip()
    print("SQL written by the model:\n", sql, "\n")
    cols, rows = run_safe_sql(sql)
    print(cols)
    for r in rows:
        print(r)


if __name__ == "__main__":
    ask(" ".join(sys.argv[1:]) or "What was total revenue?")
