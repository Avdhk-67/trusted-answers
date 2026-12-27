"""Recompute headline numbers with pandas, NOT SQL, straight from the source file.
This is the independent 'answer key' that dbt output and AI answers are compared against.
Usage: python -I scripts/independent_truth.py <parquet> <out.json>"""
import json
import sys

import pandas as pd

df = pd.read_parquet(sys.argv[1])
df = df.rename(columns={"Invoice": "inv", "StockCode": "sc", "Quantity": "qty", "InvoiceDate": "ts",
                        "Price": "price", "Customer ID": "cust", "Country": "country"})
# 1) drop the duplicated sheet overlap  2) drop identical repeat lines
cut = df.loc[df.source_sheet == "Year 2009-2010", "ts"].max()
df = df[~((df.source_sheet == "Year 2010-2011") & (df.ts <= cut))]
df = df.drop_duplicates(subset=["inv", "sc", "Description", "qty", "ts", "price", "cust", "country"])
# valid product lines only
df = df[~df.inv.str.startswith("A") & df.sc.str.match(r"^[0-9]{5}") & (df.price > 0)].copy()
df["total"] = df.qty * df.price
df["ret"] = df.inv.str.startswith("C")
df["month"] = df.ts.dt.to_period("M").astype(str)

def month(m):
    d = df[df.month == m]
    s, r = d[~d.ret], d[d.ret]
    active = set(s.cust.dropna())
    first = df[~df.ret].dropna(subset=["cust"]).groupby("cust").ts.min().dt.to_period("M").astype(str)
    new = set(first[first == m].index)
    return {
        "gross_sales": round(s.total.sum(), 2), "returns": round(r.total.sum(), 2),
        "net_revenue": round(d.total.sum(), 2), "orders": int(s.inv.nunique()),
        "avg_order_value": round(s.total.sum() / s.inv.nunique(), 2),
        "active_customers": len(active), "new_customers": len(active & new),
        "returning_share": round(len(active - new) / len(active), 4),
    }

truth = {
    "total_net_revenue": round(df.total.sum(), 2),
    "total_gross_sales": round(df[~df.ret].total.sum(), 2),
    "total_returns": round(df[df.ret].total.sum(), 2),
    "total_orders": int(df[~df.ret].inv.nunique()),
    "total_customers": int(df[~df.ret].cust.nunique()),
    "months": {m: month(m) for m in ["2010-11", "2010-12", "2011-01", "2011-06", "2011-11"]},
    "top_country_2011": df[(df.ts.dt.year == 2011) & ~df.ret].groupby("country").total.sum().sort_values(ascending=False).head(3).round(2).to_dict(),
    "top_product_by_sales": df[~df.ret].groupby("sc").total.sum().sort_values(ascending=False).head(3).round(2).to_dict(),
}
json.dump(truth, open(sys.argv[2], "w"), indent=1, default=float)
print(json.dumps(truth, indent=1, default=float))
