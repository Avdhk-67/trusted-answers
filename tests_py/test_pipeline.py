"""Cleaning rules and question answering on a tiny hand-made file with known answers, plus a check that the
upload pipeline reproduces the dbt answer key on the full public dataset (skipped if that file is absent)."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from engine.pipeline import UploadError, build, from_frame, monthly_table, read_upload  # noqa: E402
from engine.qa import answer  # noqa: E402

COLS = ["Invoice", "StockCode", "Description", "Quantity", "InvoiceDate", "Price", "Customer ID", "Country", "source_sheet"]


def tiny():
    s1, s2 = "sheet1", "sheet2"
    rows = [
        # invoice, stock, desc, qty, date, price, cust, country, sheet
        ("1001", "10001", "MUG", 2, "2011-01-01 10:00", 5.0, 1, "United Kingdom", s1),   # 10.00
        ("1001", "10002", "PLATE", 1, "2011-01-01 10:00", 10.0, 1, "United Kingdom", s1),  # 10.00  -> invoice 1001 = 20
        ("1002", "10001", "MUG", 4, "2011-01-20 12:00", 5.0, 2, "France", s1),           # 20.00
        ("1002", "10001", "MUG", 4, "2011-01-20 12:00", 5.0, 2, "France", s1),           # identical repeat within sheet
        ("1003", "10003", "BOWL", 3, "2011-02-10 09:00", 10.0, None, "United Kingdom", s1),  # guest, 30
        ("C1004", "10001", "MUG", -1, "2011-02-11 09:00", 5.0, 1, "United Kingdom", s1),  # return -5
        ("A1005", "B", "Adjust bad debt", 1, "2011-02-12 09:00", -100.0, None, "United Kingdom", s1),  # adjustment
        ("1006", "POST", "POSTAGE", 1, "2011-02-12 09:00", 15.0, 2, "France", s1),        # not a product
        ("1007", "10004", "FREE", 1, "2011-02-13 09:00", 0.0, 2, "France", s1),           # zero price
        ("1001", "10001", "MUG", 2, "2011-01-01 10:00", 5.0, 1, "United Kingdom", s2),   # sheet overlap copies
        ("1001", "10002", "PLATE", 1, "2011-01-01 10:00", 10.0, 1, "United Kingdom", s2),
        ("1008", "10001", "MUG", 1, "2011-02-28 09:00", 5.0, 1, "United Kingdom", s1),   # late sale by returning customer 1: 5
    ]
    df = pd.DataFrame(rows, columns=COLS)
    df["InvoiceDate"] = pd.to_datetime(df["InvoiceDate"])
    return from_frame(df)


@pytest.fixture(scope="module")
def eng():
    return build(tiny())


def test_cleaning_counts(eng):
    r = eng.report
    assert r["sheet_overlap_lines"] == 2 and r["repeat_lines"] == 1
    assert r["adjustment_lines"] == 1 and r["non_product_lines"] == 1 and r["zero_price_lines"] == 1
    assert r["valid_lines"] == 6            # 1001 x2, 1002, 1003, C1004, 1008
    assert r["orders"] == 4 and r["customers"] == 2


def test_totals(eng):
    r = eng.report
    assert r["gross_sales"] == 75.0 and r["returns"] == -5.0 and r["net_revenue"] == 70.0
    assert round(r["guest_revenue_share"], 4) == round(30 / 75, 4)


def test_without_dedupe_keeps_repeat():
    e = build(tiny(), dedupe=False)
    assert e.report["valid_lines"] == 7


def check(eng, q, expected):
    a = answer(eng, q)
    assert a.ok, a.text
    cols, rows = eng.query(a.sql)
    assert rows[0][0] == pytest.approx(expected), (q, rows)


def test_answers(eng):
    check(eng, "What was the revenue in January 2011?", 40.0)
    check(eng, "revenue in february 2011", 30.0)
    check(eng, "How many orders in Jan 2011?", 2)
    check(eng, "What was the average order value overall?", 75 / 4)
    check(eng, "gross sales in France", 20.0)
    check(eng, "returns in 2011", -5.0)
    check(eng, "how many customers in January 2011", 2)
    check(eng, "new customers in february 2011", 0)
    check(eng, "returning customer share in february 2011", 1.0)
    check(eng, "return rate in 2011", 5 / 75)


def test_ranking_and_month(eng):
    a = answer(eng, "Top 2 countries by revenue")
    assert a.ok and list(a.table["country"]) == ["United Kingdom", "France"]
    a = answer(eng, "Which month had the highest revenue?")
    assert a.ok and "January 2011" in a.text


def test_period_outside_file(eng):
    a = answer(eng, "revenue in March 2015")
    assert not a.ok and "no sales" in a.text.lower()


def test_unsupported_is_refused(eng):
    assert not answer(eng, "Why do customers like mugs?").ok
    assert not answer(eng, "").ok
    a = answer(eng, "new customers in France in 2011")
    assert not a.ok and "country" in a.text


def test_bad_files():
    with pytest.raises(UploadError):
        build(from_frame(pd.DataFrame({"a": [1], "b": [2]})))
    with pytest.raises(UploadError):
        read_upload("notes.txt", b"hello")


def test_csv_with_alternate_column_names():
    csv = "InvoiceNo,StockCode,Description,Quantity,InvoiceDate,UnitPrice,CustomerID,Country\n10,12345,MUG,2,2011-03-01 10:00,3.5,7,Spain\n".encode()
    e = build(read_upload("x.csv", csv))
    assert e.report["net_revenue"] == 7.0
    assert not monthly_table(e).empty


PARQUET = ROOT / "data" / "processed" / "online_retail_ii.parquet"


@pytest.mark.skipif(not PARQUET.exists(), reason="full public dataset not downloaded")
def test_full_dataset_matches_dbt_answer_key():
    from engine.qa import _month_period, metric_sql
    truth = json.load(open(ROOT / "reference" / "truth.json"))
    e = build(from_frame(pd.read_parquet(PARQUET)))
    assert e.report["net_revenue"] == pytest.approx(truth["total_net_revenue"], abs=0.01)
    assert e.report["orders"] == truth["total_orders"] and e.report["customers"] == truth["total_customers"]
    key = {"gross": "gross_sales", "returns": "returns", "net": "net_revenue", "orders": "orders", "aov": "avg_order_value",
           "active": "active_customers", "new": "new_customers", "returning_share": "returning_share"}
    for month, vals in truth["months"].items():
        y, m = map(int, month.split("-"))
        for metric, k in key.items():
            got = e.query(metric_sql(metric, _month_period(y, m), None))[1][0][0]
            assert got == pytest.approx(vals[k], abs=0.01 + 1e-4 * abs(vals[k])), (month, metric)
