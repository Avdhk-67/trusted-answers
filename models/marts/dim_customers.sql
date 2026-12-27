-- Grain: one row per known customer. Guest checkouts (no customer id) cannot be tracked, so they
-- are not here (they still count in revenue).
select
    customer_id,
    min(invoice_ts)                                         as first_order_ts,
    cast(date_trunc('month', min(invoice_ts)) as date)      as first_order_month,
    count(distinct invoice_id)                              as orders,
    sum(line_total_gbp)                                     as lifetime_gross_sales_gbp,
    arg_max(country, invoice_ts)                            as country
from {{ ref('fct_sales_lines') }}
where line_type = 'sale' and customer_id is not null
group by customer_id
