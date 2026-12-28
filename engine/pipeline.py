"""Clean an uploaded sales file and build the trusted tables, in memory, from that file only.

The cleaning rules are the same ones the dbt project uses (see docs/DECISIONS.md), written here in
DuckDB SQL so they can run on any upload without dbt. tests_py/test_pipeline.py checks that this code
reproduces the dbt answer key on the full public dataset.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass

import duckdb
import pandas as pd

REQUIRED = ["Invoice", "StockCode", "Quantity", "InvoiceDate", "Price", "Customer ID", "Country"]
ALIASES = {
    "invoice": "Invoice", "invoiceno": "Invoice", "invoiceid": "Invoice",
    "stockcode": "StockCode", "description": "Description",
    "quantity": "Quantity", "qty": "Quantity",
    "invoicedate": "InvoiceDate", "price": "Price", "unitprice": "Price",
    "customerid": "Customer ID", "country": "Country",
}


class UploadError(ValueError):
    """The file cannot be used; the message says why in plain words."""


def _rename(df: pd.DataFrame) -> pd.DataFrame:
    return df.rename(columns={c: ALIASES.get(re.sub(r"[\s_]+", "", str(c).lower()), c) for c in df.columns})


def read_upload(name: str, data: bytes) -> pd.DataFrame:
    lower = name.lower()
    if lower.endswith((".xlsx", ".xlsm")):
        frames = []
        for i, (sheet, df) in enumerate(pd.read_excel(io.BytesIO(data), sheet_name=None, engine="openpyxl").items()):
            df = _rename(df)
            if not all(c in df.columns for c in REQUIRED):
                continue  # not a data sheet
            df["source_sheet"], df["sheet_order"] = sheet, i
            frames.append(df)
        if not frames:
            raise UploadError(_missing_message(set()))
        return pd.concat(frames, ignore_index=True)
    if lower.endswith(".csv"):
        for enc in ("utf-8", "latin-1"):
            try:
                df = pd.read_csv(io.BytesIO(data), encoding=enc, low_memory=False)
                break
            except UnicodeDecodeError:
                continue
        df = _rename(df)
        df["source_sheet"], df["sheet_order"] = name, 0
        return df
    if lower.endswith(".parquet"):
        return from_frame(pd.read_parquet(io.BytesIO(data)))
    raise UploadError("Please upload a .csv, .xlsx or .parquet file.")


def from_frame(df: pd.DataFrame) -> pd.DataFrame:
    df = _rename(df)
    if "source_sheet" not in df:
        df["source_sheet"] = "file"
    df["sheet_order"] = pd.factorize(df["source_sheet"])[0]  # order of first appearance
    return df


def _missing_message(found: set) -> str:
    miss = [c for c in REQUIRED if c not in found]
    return ("The file does not have the columns this tool needs. Missing: " + ", ".join(miss) +
            ". Expected columns: Invoice (or InvoiceNo), StockCode, Quantity, InvoiceDate, "
            "Price (or UnitPrice), Customer ID (or CustomerID), Country; Description is optional.")


def _coerce(df: pd.DataFrame) -> pd.DataFrame:
    if not all(c in df.columns for c in REQUIRED):
        raise UploadError(_missing_message(set(df.columns)))
    out = pd.DataFrame({
        "Invoice": df["Invoice"].astype("string").str.strip(),
        "StockCode": df["StockCode"].astype("string").str.strip().str.replace(r"\.0$", "", regex=True).fillna(""),
        "Description": df["Description"].astype("string") if "Description" in df else pd.Series(pd.NA, index=df.index, dtype="string"),
        "Quantity": pd.to_numeric(df["Quantity"], errors="coerce"),
        "InvoiceDate": pd.to_datetime(df["InvoiceDate"], errors="coerce"),
        "Price": pd.to_numeric(df["Price"], errors="coerce"),
        "Customer ID": pd.to_numeric(df["Customer ID"], errors="coerce").round().astype("Int64"),
        "Country": df["Country"].astype("string").str.strip().fillna("Unknown"),
        "sheet_order": df["sheet_order"], "source_sheet": df["source_sheet"],
    })
    return out


@dataclass
class Engine:
    con: duckdb.DuckDBPyConnection
    report: dict
    countries: list
    first_ts: pd.Timestamp
    last_ts: pd.Timestamp
    first_full_month: pd.Timestamp  # start of first complete month
    end_full_months: pd.Timestamp   # exclusive end of last complete month

    def query(self, sql: str):
        cur = self.con.cursor()
        res = cur.execute(sql)
        cols = [d[0] for d in res.description]
        return cols, res.fetchall()

    def frame(self, sql: str) -> pd.DataFrame:
        return self.con.cursor().execute(sql).df()


def build(df: pd.DataFrame, dedupe: bool = True) -> Engine:
    rows_in = len(df)
    clean = _coerce(df)
    ok = clean["Invoice"].notna() & clean["InvoiceDate"].notna() & clean["Quantity"].notna() & clean["Price"].notna()
    unreadable = int((~ok).sum())
    clean = clean[ok]
    if clean.empty:
        raise UploadError("No readable rows were found (invoice, date, quantity and price must all be present).")

    con = duckdb.connect(":memory:")
    con.register("clean_df", clean)
    con.execute("""
        create table src as select
            "Invoice" as invoice_id, "StockCode" as stock_code, "Description" as description,
            cast("Quantity" as bigint) as quantity, "InvoiceDate" as invoice_ts, cast("Price" as double) as unit_price,
            "Customer ID" as customer_id, "Country" as country, sheet_order
        from clean_df""")
    con.execute("""
        create table stg as
        with ranked as (
            select *,
                min(sheet_order) over w as first_sheet,
                row_number() over (w order by sheet_order) as copy_number
            from src
            window w as (partition by invoice_id, stock_code, description, quantity, invoice_ts, unit_price, customer_id, country)
        )
        select invoice_id, stock_code, description, quantity, invoice_ts, unit_price, customer_id, country,
            quantity * unit_price as line_total,
            sheet_order > first_sheet as is_sheet_overlap,
            (sheet_order = first_sheet and copy_number > 1) as is_repeat,
            invoice_id like 'C%' as is_cancellation,
            invoice_id like 'A%' as is_adjustment,
            regexp_matches(stock_code, '^[0-9]{5}') as is_product
        from ranked""")
    keep = "not is_sheet_overlap and not is_repeat" if dedupe else "not is_sheet_overlap"
    con.execute(f"create table kept as select * from stg where {keep}")
    con.execute("""
        create table fct as select invoice_id,
            case when is_cancellation then 'return' else 'sale' end as line_type,
            invoice_ts, customer_id, country, stock_code, description, quantity, unit_price, line_total
        from kept where not is_adjustment and is_product and unit_price > 0""")
    if con.execute("select count(*) from fct").fetchone()[0] == 0:
        raise UploadError("After cleaning, no valid product sales lines were left. Check that Price and StockCode are filled in.")
    con.execute("""
        create table dim_customers as select customer_id, min(invoice_ts) as first_order_ts
        from fct where line_type = 'sale' and customer_id is not null group by 1""")

    q = lambda s: con.execute(s).fetchone()  # noqa: E731
    first_ts, last_ts = q("select min(invoice_ts), max(invoice_ts) from fct")
    first_ts, last_ts = pd.Timestamp(first_ts), pd.Timestamp(last_ts)
    partial_first = first_ts.day > 1
    month_end = (last_ts + pd.offsets.MonthEnd(0)).normalize()
    partial_last = last_ts.normalize() < month_end
    first_full = (first_ts.to_period("M") + 1).to_timestamp() if partial_first else first_ts.to_period("M").to_timestamp()
    end_full = last_ts.to_period("M").to_timestamp() if partial_last else (last_ts.to_period("M") + 1).to_timestamp()

    gross, returns = q("select coalesce(sum(line_total) filter (where line_type='sale'),0), coalesce(sum(line_total) filter (where line_type='return'),0) from fct")
    guest = q("select coalesce(sum(line_total) filter (where customer_id is null and line_type='sale'),0) from fct")[0]
    report = {
        "rows_in": rows_in,
        "unreadable_rows": unreadable,
        "sheets": sorted(set(clean["source_sheet"].astype(str))),
        "sheet_overlap_lines": q("select count(*) from stg where is_sheet_overlap")[0],
        "sheet_overlap_value": float(q("select coalesce(sum(line_total),0) from stg where is_sheet_overlap")[0]),
        "repeat_lines": q("select count(*) from stg where is_repeat")[0],
        "repeats_removed": dedupe,
        "adjustment_lines": q("select count(*) from kept where is_adjustment")[0],
        "non_product_lines": q("select count(*) from kept where not is_adjustment and not is_product")[0],
        "zero_price_lines": q("select count(*) from kept where not is_adjustment and is_product and unit_price <= 0")[0],
        "valid_lines": q("select count(*) from fct")[0],
        "return_lines": q("select count(*) from fct where line_type='return'")[0],
        "orders": q("select count(distinct invoice_id) from fct where line_type='sale'")[0],
        "customers": q("select count(*) from dim_customers")[0],
        "gross_sales": float(gross), "returns": float(returns), "net_revenue": float(gross + returns),
        "guest_revenue_share": float(guest / gross) if gross else 0.0,
        "first_ts": str(first_ts), "last_ts": str(last_ts),
        "partial_first_month": partial_first, "partial_last_month": partial_last,
    }
    countries = [r[0] for r in con.execute("select country from fct group by 1 order by sum(line_total) desc").fetchall()]
    return Engine(con, report, countries, first_ts, last_ts, first_full, end_full)


def monthly_table(eng: Engine) -> pd.DataFrame:
    return eng.frame("""
        with m as (
            select date_trunc('month', invoice_ts) as month,
                sum(line_total) filter (where line_type='sale') as gross_sales,
                sum(line_total) filter (where line_type='return') as returns,
                sum(line_total) as net_revenue,
                count(distinct invoice_id) filter (where line_type='sale') as orders,
                count(distinct customer_id) filter (where line_type='sale') as active_customers
            from fct group by 1),
        n as (select date_trunc('month', first_order_ts) as month, count(*) as new_customers from dim_customers group by 1)
        select strftime(m.month, '%Y-%m') as month, round(gross_sales,2) as gross_sales, round(returns,2) as returns,
            round(net_revenue,2) as net_revenue, orders, round(gross_sales / nullif(orders,0),2) as avg_order_value,
            active_customers, coalesce(n.new_customers,0) as new_customers
        from m left join n using (month) order by m.month""")
