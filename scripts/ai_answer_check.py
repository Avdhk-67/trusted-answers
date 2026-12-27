"""Compare first-draft SQL on raw data (what an AI tool often writes) with trusted SQL on the marts,
against the independent answer key. Writes reference/ai_check_results.json.
Usage: python scripts/ai_answer_check.py <duckdb file> <truth.json> <out.json>"""
import json
import sys

import duckdb

db, truth_path, out_path = sys.argv[1:4]
t = json.load(open(truth_path))
con = duckdb.connect(db, read_only=True)

QUESTIONS = [
    ("q1", "What is our total revenue (Dec 2009 to Dec 2011)?", t["total_net_revenue"]),
    ("q2", "What was revenue in December 2010?", t["months"]["2010-12"]["net_revenue"]),
    ("q3", "How many orders did we get in November 2010?", t["months"]["2010-11"]["orders"]),
    ("q4", "What was the average order value in November 2010?", t["months"]["2010-11"]["avg_order_value"]),
    ("q5", "How many customers bought in January 2011?", t["months"]["2011-01"]["active_customers"]),
    ("q6", "What share of June 2011 customers were returning customers?", t["months"]["2011-06"]["returning_share"]),
    ("q7", "How many customers have we ever had?", t["total_customers"]),
]
def run(f):
    return float(con.execute(open(f"ai_check/{f}.sql").read()).fetchone()[0])

results = []
for qid, text, truth in QUESTIONS:
    d, m = run(f"{qid}_draft"), run(f"{qid}_trusted")
    results.append({"id": qid, "question": text, "truth": truth, "ai_draft": d, "trusted": m,
                    "draft_error_pct": round((d - truth) / truth * 100, 2),
                    "trusted_error_pct": round((m - truth) / truth * 100, 4)})
json.dump(results, open(out_path, "w"), indent=1)
for r in results:
    print(f'{r["id"]}  truth={r["truth"]:>14,.4f}  draft={r["ai_draft"]:>14,.4f} ({r["draft_error_pct"]:+.2f}%)  trusted err {r["trusted_error_pct"]:+.4f}%')
