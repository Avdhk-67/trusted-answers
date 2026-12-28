"""Trusted Answers: a small web page that shows what the project does.
Run:  streamlit run app.py   (after `dbt build`, which creates dev.duckdb)"""
import json
import sys
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts"))
from ask import check_sql  # noqa: E402

st.set_page_config(page_title="Trusted Answers", layout="wide")

WHY = {
    "q1": "Three errors partly cancel out: +£431,717 of duplicated lines, +£76,882 of postage and fee lines, -£147,614 of bad-debt adjustments.",
    "q2": "The file repeats 1-9 Dec 2010 on two sheets, so those days were counted twice.",
    "q3": "Counted 950 extra invoices: 576 cancellations plus 374 invoices that hold only postage, fees or zero-price items.",
    "q4": "Averaged per invoice LINE instead of per invoice (order).",
    "q5": "Counted 44 customers whose only activity that month was a cancellation or a non-product line.",
    "q6": "Misread 'returning' as 'ordered more than once this month' instead of 'first purchase was earlier'.",
    "q7": "Counted 90 customers who only ever had cancellations or invalid lines.",
}


@st.cache_resource
def con():
    return duckdb.connect(str(ROOT / "dev.duckdb"), read_only=True)


@st.cache_data
def results():
    return json.load(open(ROOT / "reference" / "ai_check_results.json"))


def fmt(v):
    return f"{v:,.3f}" if abs(v) < 10 else f"{v:,.2f}"


st.title("Trusted Answers")
st.caption("Making sure an AI tool gives the right number when someone asks a business question. "
           "Data: UCI Online Retail II (real invoices of a UK online shop, 2009-2011), CC BY 4.0, https://doi.org/10.24432/C5CG6D")

tab1, tab2, tab3, tab4 = st.tabs(["1. The idea", "2. Same question, two answers", "3. The data, before and after", "4. Try a query"])

with tab1:
    c = st.columns(4)
    c[0].metric("Real invoice lines", "1,067,371")
    c[1].metric("Duplicate lines removed", "34,335")
    c[2].metric("Wrong on raw data", "7 of 7")
    c[3].metric("Right on trusted tables", "7 of 7")
    st.markdown("""
**The problem.** Staff ask an AI tool *"what was revenue last month?"*. If the tool reads the messy raw data, it picks its own
definition and gives a confident, wrong number.

**The fix, in four steps.**
1. **Clean once.** Remove repeated rows, separate returns from sales, drop postage and fee lines.
2. **Define once.** Write down what *revenue*, *order* and *returning customer* mean.
3. **Test it.** Compare the results with an answer key calculated separately in pandas. 17 tests run on every build.
4. **Let the AI read only the trusted tables.** A guard blocks anything else (try it in tab 4).
""")
    st.info("I built this with Claude (Anthropic) as my AI assistant. The first-draft queries were written knowing where the traps are, "
            "so this shows the method; it is not a benchmark of any AI product.")

with tab2:
    R = results()
    labels = {r["id"]: r["question"] for r in R}
    qid = st.selectbox("Pick a business question", list(labels), format_func=lambda k: labels[k])
    r = next(x for x in R if x["id"] == qid)
    a, b, k = st.columns(3)
    a.metric("First draft on raw data", fmt(r["ai_draft"]), f"{r['draft_error_pct']:+.1f}% vs key", delta_color="inverse")
    b.metric("Trusted tables", fmt(r["trusted"]), f"{r['trusted_error_pct']:+.3f}% vs key", delta_color="off")
    k.metric("Answer key (pandas)", fmt(r["truth"]))
    st.markdown(f"**Why the first draft is wrong:** {WHY[qid]}")
    left, rr = st.columns(2)
    left.markdown("**First-draft SQL (raw table)**")
    left.code((ROOT / "ai_check" / f"{qid}_draft.sql").read_text(), language="sql")
    rr.markdown("**Trusted SQL (marts)**")
    rr.code((ROOT / "ai_check" / f"{qid}_trusted.sql").read_text(), language="sql")

with tab3:
    raw = con().execute("""select cast(date_trunc('month', "InvoiceDate") as date) as month, sum("Quantity"*"Price") as v
                           from raw.invoice_lines group by 1 order by 1""").df().set_index("month")["v"]
    tr = con().execute("select month, net_revenue_gbp as v from marts.mart_revenue_monthly order by 1").df().set_index("month")["v"]
    df = pd.DataFrame({"Raw file, summed naively": raw, "Trusted tables": tr}).fillna(0)
    st.subheader("Monthly revenue (GBP)")
    st.line_chart(df, color=["#f97316", "#3b82f6"])
    diff = (df["Raw file, summed naively"] - df["Trusted tables"])
    m = diff.idxmax()
    st.markdown(f"The two lines separate most in **{m:%B %Y}**: the raw sum is £{df.loc[m, 'Raw file, summed naively']:,.0f} "
                f"against £{df.loc[m, 'Trusted tables']:,.0f} in the trusted table. That month is where the Excel file repeats nine days on two sheets.")
    st.subheader("Trusted monthly table")
    t = con().execute("""select month, round(gross_sales_gbp) gross_sales, round(returns_gbp) returns, round(net_revenue_gbp) net_revenue,
                         orders, round(avg_order_value_gbp) avg_order_value, active_customers, new_customers,
                         round(returning_customer_share,3) returning_share from marts.mart_revenue_monthly order by 1""").df()
    st.dataframe(t, use_container_width=True, hide_index=True)

with tab4:
    st.markdown("This is the safety guard from `scripts/ask.py`. An AI model may only run queries like the allowed one below. "
                "Edit the query, or paste one of the blocked examples, and run it.")
    ex = {"Allowed: June 2011 revenue": "select month, net_revenue_gbp from marts.mart_revenue_monthly where month = '2011-06-01'",
          "Blocked: raw table": "select * from raw.invoice_lines",
          "Blocked: delete data": "drop table marts.dim_customers",
          "Allowed: top 5 countries": "select country, sum(gross_sales_gbp) as sales from marts.mart_country_monthly group by 1 order by 2 desc limit 5"}
    pick = st.selectbox("Start from an example", list(ex))
    sql = st.text_area("SQL", ex[pick], height=110, key=pick)
    if st.button("Run through the guard"):
        try:
            clean = check_sql(sql)
            df = con().execute(clean).df()
            st.success("Allowed: one SELECT on the trusted marts schema.")
            st.dataframe(df, hide_index=True)
        except ValueError as e:
            st.error(f"Blocked: {e}")
        except Exception as e:  # SQL error (typo etc.)
            st.warning(f"The guard allowed it, but the query failed: {e}")
    st.caption("The live model call (plain-English question to SQL) needs your own API key and was not run during development. The guard is covered by 9 unit tests.")
