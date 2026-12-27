import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from ask import check_sql  # noqa: E402


def test_allows_marts_select():
    assert check_sql("select * from marts.mart_revenue_monthly;").startswith("select")


def test_allows_cte_with_join():
    check_sql("with a as (select * from marts.dim_customers) select * from a join marts.fct_sales_lines using (customer_id)")


@pytest.mark.parametrize("bad", [
    "select * from raw.invoice_lines",
    "select * from staging.stg_invoice_lines",
    "drop table marts.dim_customers",
    "select 1; drop table x",
    "select * from read_csv('/etc/passwd')",
    "select * from some_table",
    "update marts.dim_customers set country='x'",
])
def test_blocks_unsafe(bad):
    with pytest.raises(ValueError):
        check_sql(bad)
