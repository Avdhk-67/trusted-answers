"""Load the prepared Parquet file into DuckDB as raw.invoice_lines (no cleaning at all).
Usage: python scripts/load_raw.py <parquet> <duckdb file>"""
import sys

import duckdb

parquet, db = sys.argv[1], sys.argv[2]
con = duckdb.connect(db)
con.execute("create schema if not exists raw")
con.execute(f"create or replace table raw.invoice_lines as select * from read_parquet('{parquet}')")
print(con.execute("select count(*) from raw.invoice_lines").fetchone()[0], "rows loaded into raw.invoice_lines")
