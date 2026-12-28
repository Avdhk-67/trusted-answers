"""Trusted Answers: upload a sales file, see how it was cleaned, and ask questions answered from that file only.
Run:  streamlit run app.py   (the pages that compare raw and cleaned data need dev.duckdb from `dbt build`)"""
import html
import json
import sys
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
from ask import check_sql  # noqa: E402

from engine.pipeline import UploadError, build, from_frame, monthly_table, read_upload  # noqa: E402
from engine.qa import answer, examples  # noqa: E402

st.set_page_config(page_title="Trusted Answers", layout="centered", initial_sidebar_state="expanded")

st.markdown("""
<style>
.block-container{padding-top:2.2rem;max-width:860px}
h1,h2,h3,.serif{font-family:Georgia,'Iowan Old Style','Times New Roman',serif!important;letter-spacing:-.01em}
[data-testid="stSidebar"]{border-right:1px solid #E4DFD3}
.brand{font-family:Georgia,serif;font-size:1.45rem;font-weight:700;color:#1F5F4A;margin:.2rem 0 .1rem}
.brand-sub{font-size:.82rem;color:#6B746E;margin-bottom:1rem;line-height:1.4}
.hero h1{font-size:2.15rem;line-height:1.2;margin:.1rem 0 .5rem}
.hero p{font-size:1.05rem;color:#46524B;line-height:1.55;margin:0 0 1.2rem}
.step{display:flex;gap:.8rem;align-items:flex-start;margin:1.7rem 0 .7rem}
.num{flex:0 0 auto;width:1.9rem;height:1.9rem;border-radius:50%;background:#1F5F4A;color:#fff;font-weight:600;display:flex;align-items:center;justify-content:center;font-size:.95rem;margin-top:.1rem}
.num.off{background:#C9C4B6}
.st-title{font-family:Georgia,serif;font-size:1.3rem;font-weight:700;line-height:1.3}
.st-sub{font-size:.93rem;color:#6B746E;margin-top:.1rem}
.tile{background:#fff;border:1px solid #E4DFD3;border-radius:10px;padding:.7rem .9rem}
.t-num{font-family:Georgia,serif;font-size:1.55rem;font-weight:700;line-height:1.2}
.t-lab{font-size:.8rem;color:#6B746E;margin-top:.1rem}
.answer{background:#fff;border:1px solid #E4DFD3;border-left:5px solid #1F5F4A;border-radius:8px;padding:1rem 1.2rem;font-family:Georgia,serif;font-size:1.35rem;line-height:1.4;margin:.6rem 0}
.answer.no{border-left-color:#B45309;font-size:1.05rem;font-family:inherit;color:#5B4A2A}
.pill{display:inline-block;font-size:.8rem;padding:.12rem .55rem;border-radius:999px;font-weight:600}
.pill.bad{background:#F8E3E0;color:#A32D2D}.pill.good{background:#DDEEE6;color:#1F5F4A}
.card{background:#fff;border:1px solid #E4DFD3;border-radius:10px;padding:.9rem 1.1rem;height:100%}
.card h4{font-size:.8rem;text-transform:uppercase;letter-spacing:.06em;color:#6B746E;margin:0 0 .4rem;font-family:inherit}
.card .big{font-family:Georgia,serif;font-size:1.9rem;font-weight:700;margin:.1rem 0}
.muted{color:#6B746E;font-size:.9rem}
.waiting{border:1.5px dashed #CFC9BA;border-radius:10px;padding:1rem 1.2rem;color:#8A8F86;font-size:.95rem;margin:.3rem 0}
.callout{background:#FFF4DE;border:1px solid #EBD39E;border-radius:8px;padding:.6rem .9rem;font-size:.92rem;margin:.6rem 0;color:#5B4A2A}
</style>
""", unsafe_allow_html=True)

WHY = {
    "q1": "Three errors partly cancel out: +£431,717 of duplicated lines, +£76,882 of postage and fee lines, -£147,614 of bad-debt adjustments.",
    "q2": "The file repeats 1-9 Dec 2010 on two sheets, so those days were counted twice.",
    "q3": "Counted 950 extra invoices: 576 cancellations plus 374 invoices that hold only postage, fees or zero-price items.",
    "q4": "Averaged per invoice LINE instead of per invoice (order).",
    "q5": "Counted 44 customers whose only activity that month was a cancellation or a non-product line.",
    "q6": "Misread 'returning' as 'ordered more than once this month' instead of 'first purchase was earlier'.",
    "q7": "Counted 90 customers who only ever had cancellations or invalid lines.",
}
PAGES = ["Ask your data", "Why raw data misleads", "How we know it is right", "About"]


@st.cache_resource
def con():
    return duckdb.connect(str(ROOT / "dev.duckdb"), read_only=True)


@st.cache_data
def results():
    return json.load(open(ROOT / "reference" / "ai_check_results.json"))


def fmt(v):
    return f"{v:,.3f}" if abs(v) < 10 else f"{v:,.2f}"


def step(n, title, sub="", off=False):
    st.markdown(f'<div class="step"><div class="num{" off" if off else ""}">{n}</div><div><div class="st-title">{title}</div>'
                f'<div class="st-sub">{sub}</div></div></div>', unsafe_allow_html=True)


def tile(col, num, label):
    col.markdown(f'<div class="tile"><div class="t-num">{num}</div><div class="t-lab">{label}</div></div>', unsafe_allow_html=True)


with st.sidebar:
    st.markdown('<div class="brand">Trusted Answers</div><div class="brand-sub">Get the right number from a sales file, '
                'with every step shown.</div>', unsafe_allow_html=True)
    page = st.radio("Pages", PAGES, label_visibility="collapsed")
    st.markdown('<div class="muted" style="margin-top:1.5rem">Example data: UCI Online Retail II, real invoices of a UK online shop, '
                '2009 to 2011 (CC BY 4.0).</div>', unsafe_allow_html=True)

# ---------------------------------------------------------------- Page 1
if page == PAGES[0]:
    st.markdown('<div class="hero"><h1>Ask questions about your sales data</h1>'
                '<p>Add an invoice file. It is cleaned first, and then every answer is calculated from your file only. '
                'No guessing: each number shows how it was worked out.</p></div>', unsafe_allow_html=True)

    step(1, "Add your file", "Or start with one of ours.")
    left, right = st.columns([3, 2])
    with left:
        up = st.file_uploader("Your file (.csv, .xlsx or .parquet)", type=["csv", "xlsx", "parquet"])
        with st.expander("What should my file look like?"):
            st.markdown("One row per line of an invoice, with these columns (the older names `InvoiceNo`, `UnitPrice`, `CustomerID` also work):")
            st.dataframe(pd.DataFrame([["536365", "85123A", "HEART T-LIGHT HOLDER", 6, "2010-12-01 08:26", 2.55, 17850, "United Kingdom"]],
                         columns=["Invoice", "StockCode", "Description", "Quantity", "InvoiceDate", "Price", "Customer ID", "Country"]),
                         hide_index=True, width="stretch")
            st.caption("Description is optional. Files in other layouts are rejected with a list of what is missing.")
        with st.expander("Advanced"):
            dedupe = st.checkbox("Remove identical repeated lines", value=True,
                                 help="Lines that are exactly the same (invoice, product, time, price, customer) are treated as double loads.")
    with right:
        st.markdown('<div class="muted" style="margin-bottom:.4rem">No file handy?</div>', unsafe_allow_html=True)
        if st.button("Use the sample file", width="stretch", help="5 days of real shop data, 21,205 lines, two sheets"):
            st.session_state["use"] = "sample"
        if st.button("Use the full public dataset", width="stretch", disabled=not (ROOT / "dev.duckdb").exists(),
                     help="1,067,371 lines. Needs dev.duckdb from dbt build"):
            st.session_state["use"] = "demo"

    if up is not None and st.session_state.get("last_up") != (up.name, up.size):
        st.session_state["last_up"] = (up.name, up.size)
        st.session_state["use"] = "upload"
    use = st.session_state.get("use")
    key = (use, dedupe, (up.name, up.size) if use == "upload" and up else None)
    if use and st.session_state.get("eng_key") != key:
        try:
            with st.spinner("Reading and cleaning the file..."):
                if use == "upload":
                    frame, name = read_upload(up.name, up.getvalue()), up.name
                elif use == "sample":
                    p = ROOT / "sample_data" / "sample_two_sheets.xlsx"
                    frame, name = read_upload(p.name, p.read_bytes()), "the sample file"
                else:
                    frame, name = from_frame(con().execute("select * from raw.invoice_lines").df()), "the full public dataset"
                st.session_state.update(eng=build(frame, dedupe=dedupe), eng_key=key, eng_name=name, q="")
        except UploadError as e:
            st.session_state.pop("eng", None)
            st.session_state.pop("eng_key", None)
            st.error(str(e))
        except Exception as e:
            st.session_state.pop("eng", None)
            st.session_state.pop("eng_key", None)
            st.error(f"That file could not be read: {e}")
    eng = st.session_state.get("eng")

    if eng is None:
        step(2, "Check the clean-up", off=True)
        st.markdown('<div class="waiting">Once a file is added, you will see here what was wrong with it and what was done.</div>', unsafe_allow_html=True)
        step(3, "Ask a question", off=True)
        st.markdown('<div class="waiting">Then ask things like "What was the revenue in March 2011?" and get an answer from your file.</div>', unsafe_allow_html=True)
    else:
        r = eng.report
        removed = r["sheet_overlap_lines"] + (r["repeat_lines"] if r["repeats_removed"] else 0)
        step(2, "Check the clean-up", f"What was done to {st.session_state['eng_name']}.")
        st.markdown(f"We read **{r['rows_in']:,}** lines. **{r['valid_lines']:,}** are real product sales or returns. "
                    f"**{removed:,}** were repeated copies and were removed, and **{r['adjustment_lines'] + r['non_product_lines'] + r['zero_price_lines']:,}** "
                    "were not sales (postage, fees, write-offs, free items) and were left out of the numbers.")
        c = st.columns(4)
        tile(c[0], f"{r['orders']:,}", "orders")
        tile(c[1], f"{r['customers']:,}", "known customers")
        tile(c[2], f"{r['net_revenue']:,.0f}", "net revenue")
        tile(c[3], f"{r['return_lines']:,}", "return lines")
        st.caption(f"Covers {eng.first_ts:%d %B %Y} to {eng.last_ts:%d %B %Y}.")
        if r["partial_first_month"] or r["partial_last_month"]:
            st.markdown('<div class="callout">The first or last month in this file is only partly covered. Do not compare it with a full month.</div>', unsafe_allow_html=True)
        with st.expander("See the clean-up in detail"):
            detail = pd.DataFrame([
                ("Rows missing invoice, date, quantity or price", r["unreadable_rows"], "Dropped"),
                ("Same lines repeated on a second sheet", r["sheet_overlap_lines"], f"Removed (worth {r['sheet_overlap_value']:,.2f} if counted twice)"),
                ("Identical repeated lines on one sheet", r["repeat_lines"], "Removed" if r["repeats_removed"] else "Kept (removal switched off)"),
                ("Bad-debt adjustments (invoice starts with A)", r["adjustment_lines"], "Left out of sales"),
                ("Postage, fee and other non-product codes", r["non_product_lines"], "Left out of sales"),
                ("Zero or negative price", r["zero_price_lines"], "Left out of sales"),
                ("Return lines (invoice starts with C)", r["return_lines"], "Kept, reported as returns"),
            ], columns=["What was found", "Lines", "What was done"])
            st.dataframe(detail, hide_index=True, width="stretch")
            if r["guest_revenue_share"] > 0:
                st.caption(f"Guest checkouts (no customer id) are {r['guest_revenue_share']:.1%} of sales. They count in revenue and orders, not in customer numbers.")
            mt = monthly_table(eng)
            st.markdown("**Month by month, from this file**")
            st.dataframe(mt, hide_index=True, width="stretch")
            st.download_button("Download this table (CSV)", mt.to_csv(index=False), "monthly_numbers.csv", "text/csv")

        step(3, "Ask a question", "Plain English. The answer comes from this file only.")
        st.markdown('<div class="muted">Try one:</div>', unsafe_allow_html=True)
        ex = examples(eng)
        grid = st.columns(2)
        for i, e in enumerate(ex):
            grid[i % 2].button(e, on_click=lambda e=e: st.session_state.update(q=e), width="stretch", key=f"ex_{e}")
        question = st.text_input("Or type your own", key="q", placeholder="e.g. How many orders came from Germany in 2011?")
        if question:
            a = answer(eng, question)
            st.markdown(f'<div class="answer {"" if a.ok else "no"}">{html.escape(a.text)}</div>', unsafe_allow_html=True)
            if a.table is not None:
                st.dataframe(a.table, hide_index=True, width="stretch")
            for n in a.notes:
                st.caption(n)
            if a.sql:
                with st.expander("How this number was worked out"):
                    if a.definition:
                        st.markdown(f"**What it means:** {a.definition}")
                    st.code(a.sql, language="sql")
        st.caption("It understands: revenue, gross sales, returns, orders, units, average order value, return rate, customers (active, new, "
                   "returning), top countries, products or customers, and best or worst month. Anything else is declined, never guessed.")

# ---------------------------------------------------------------- Page 2
elif page == PAGES[1]:
    st.markdown('<div class="hero"><h1>Why raw data misleads</h1><p>The same question was asked two ways: straight on the raw file, '
                'and on the cleaned data. The correct answer was worked out separately in pandas.</p></div>', unsafe_allow_html=True)
    if not (ROOT / "dev.duckdb").exists():
        st.warning("This page needs the project database. Run `dbt build --profiles-dir .` first.")
        st.stop()
    R = results()
    labels = {r["id"]: r["question"] for r in R}
    qid = st.selectbox("Pick a question", list(labels), format_func=lambda k: labels[k])
    r = next(x for x in R if x["id"] == qid)
    a, b = st.columns(2)
    a.markdown(f'<div class="card"><h4>Asking the raw file</h4><div class="big">{fmt(r["ai_draft"])}</div>'
               f'<span class="pill bad">{r["draft_error_pct"]:+.1f}% off</span></div>', unsafe_allow_html=True)
    b.markdown(f'<div class="card"><h4>Asking the cleaned data</h4><div class="big">{fmt(r["trusted"])}</div>'
               f'<span class="pill good">matches the correct answer</span></div>', unsafe_allow_html=True)
    st.markdown(f'<div class="muted" style="margin:.6rem 0">Correct answer (worked out separately): <b>{fmt(r["truth"])}</b></div>', unsafe_allow_html=True)
    st.markdown(f"**Why the raw answer is wrong:** {WHY[qid]}")
    with st.expander("Show the two queries"):
        st.markdown("Query on the raw file")
        st.code((ROOT / "ai_check" / f"{qid}_draft.sql").read_text(), language="sql")
        st.markdown("Query on the cleaned data")
        st.code((ROOT / "ai_check" / f"{qid}_trusted.sql").read_text(), language="sql")
    st.markdown("### Month by month")
    raw = con().execute("""select cast(date_trunc('month', "InvoiceDate") as date) as month, sum("Quantity"*"Price") as v
                           from raw.invoice_lines group by 1 order by 1""").df().set_index("month")["v"]
    tr = con().execute("select month, net_revenue_gbp as v from marts.mart_revenue_monthly order by 1").df().set_index("month")["v"]
    df = pd.DataFrame({"Raw file added up": raw, "Cleaned data": tr}).fillna(0)
    st.line_chart(df, color=["#B45309", "#1F5F4A"])
    m = (df.iloc[:, 0] - df.iloc[:, 1]).idxmax()
    st.caption(f"The two lines split most in {m:%B %Y}: {df.loc[m].iloc[0]:,.0f} against {df.loc[m].iloc[1]:,.0f}. "
               "That is where the Excel file repeats nine days on two sheets.")
    st.markdown('<div class="muted">The raw-file queries were written knowing where the traps are, so this shows the method. '
                'It is not a test of any particular AI product.</div>', unsafe_allow_html=True)

# ---------------------------------------------------------------- Page 3
elif page == PAGES[2]:
    st.markdown('<div class="hero"><h1>How we know it is right</h1><p>Three things protect the numbers: written-down rules, '
                'automatic checks, and a separate answer key.</p></div>', unsafe_allow_html=True)
    step(1, "The rules are written down", "Nothing is cleaned silently.")
    st.dataframe(pd.DataFrame([
        ("Repeated sheet", "22,523 lines (£377,488)", "Removed: same nine days sat on two sheets"),
        ("Identical repeats", "11,812 lines", "Removed (can be switched off)"),
        ("Postage and fee codes", "5,974 lines", "Left out of sales"),
        ("Bad-debt adjustments", "6 lines (-£147,614)", "Left out of sales"),
        ("Zero-price lines", "5,928 lines", "Left out (worth £0)"),
        ("Guest checkouts", "13.1% of revenue", "Kept in revenue, not in customer counts"),
    ], columns=["Problem in the data", "Size", "Decision"]), hide_index=True, width="stretch")
    st.caption("Full list with reasons: docs/DECISIONS.md. Definitions of revenue, order, returning customer: docs/METRICS.md.")
    step(2, "Automatic checks run on every build", "17 data checks and 19 unit tests, all passing.")
    st.dataframe(pd.DataFrame([
        ("Compare 45 headline numbers with the answer key", "Any number that drifts from the correct value"),
        ("Three tables must agree on total revenue", "Tables telling different stories"),
        ("December 2010 is not counted twice", "The repeated-sheet bug coming back (confirmed by switching the fix off)"),
        ("Sales are positive, returns negative, ids unique, nothing missing", "Basic data faults"),
        ("The upload pipeline reproduces the full-data answers", "The upload tool disagreeing with the main pipeline"),
    ], columns=["Check", "What it catches"]), hide_index=True, width="stretch")
    step(3, "A separate answer key", "Calculated in pandas, a different tool from the SQL.")
    st.markdown("If the SQL and the pandas calculation agree to the penny, a shared mistake is unlikely. "
                "The answer key covers 45 values: totals plus five months of detailed numbers.")
    step(4, "Safety check for AI-written queries", "An AI may only run read-only queries on the cleaned tables.")
    ex = {"Allowed: June 2011 revenue": "select month, net_revenue_gbp from marts.mart_revenue_monthly where month = '2011-06-01'",
          "Blocked: reads the raw file": "select * from raw.invoice_lines",
          "Blocked: deletes data": "drop table marts.dim_customers",
          "Allowed: top 5 countries": "select country, sum(gross_sales_gbp) as sales from marts.mart_country_monthly group by 1 order by 2 desc limit 5"}
    pick = st.selectbox("Start from an example", list(ex))
    sql = st.text_area("Query", ex[pick], height=100, key=pick)
    if st.button("Check this query"):
        try:
            clean = check_sql(sql)
            st.success("Allowed: one read-only query on the cleaned tables.")
            if (ROOT / "dev.duckdb").exists():
                st.dataframe(con().execute(clean).df(), hide_index=True)
        except ValueError as e:
            st.error(f"Blocked: {e}")
        except Exception as e:
            st.warning(f"Allowed by the guard, but the query failed: {e}")
    st.caption("The guard is unit-tested. The step where an AI model turns a plain-English question into SQL needs an API key and was not run.")

# ---------------------------------------------------------------- Page 4
else:
    st.markdown('<div class="hero"><h1>About this project</h1></div>', unsafe_allow_html=True)
    st.markdown("""
**What it is.** A layer that sits between messy sales data and anyone asking questions about it. It cleans the data once,
defines each metric in plain words, tests the results against a separately calculated answer key, and answers questions
only from the cleaned tables.

**The data.** Chen, D. (2012). *Online Retail II* [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5CG6D.
Licence CC BY 4.0. Real invoices of a UK online gift-ware shop, December 2009 to December 2011.

**How it was built.** I built this project with Claude (Anthropic) as my AI assistant, which helped write the code, SQL and documentation.
Every number shown here is produced by the code in the repository.

**Limits, stated plainly**
- The upload tool only understands the retail invoice-line layout. Other layouts are rejected, not guessed.
- The question box matches a fixed set of metrics and phrasings. It has no AI model, so unusual wording may be declined.
- The raw-versus-clean comparison uses first-draft queries written knowing where the traps are. It shows the method, not how any AI tool performs.
- One shop, one dataset. It runs on DuckDB locally and has not been tried on Snowflake or BigQuery.
- Cleaning rules, such as removing identical repeated lines, are judgment calls. Each one is listed with its size in the repository.

**Code:** github.com/Avdhk-67/trusted-answers
""")
