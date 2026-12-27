-- Grain: month. The table an AI tool should read for "how are we doing" questions.
with m as (
    select
        cast(date_trunc('month', invoice_ts) as date)                         as month,
        sum(line_total_gbp) filter (where line_type = 'sale')                 as gross_sales_gbp,
        sum(line_total_gbp) filter (where line_type = 'return')               as returns_gbp,
        sum(line_total_gbp)                                                   as net_revenue_gbp,
        count(distinct invoice_id) filter (where line_type = 'sale')          as orders,
        sum(quantity) filter (where line_type = 'sale')                       as units_sold
    from {{ ref('fct_sales_lines') }}
    group by 1
),
active as (
    select cast(date_trunc('month', invoice_ts) as date) as month,
           count(distinct customer_id)                    as active_customers
    from {{ ref('fct_sales_lines') }}
    where line_type = 'sale' and customer_id is not null
    group by 1
),
newc as (
    select first_order_month as month, count(*) as new_customers
    from {{ ref('dim_customers') }} group by 1
)
select
    m.month,
    m.gross_sales_gbp,
    m.returns_gbp,
    m.net_revenue_gbp,
    -m.returns_gbp / nullif(m.gross_sales_gbp, 0)                             as return_rate,
    m.orders,
    m.units_sold,
    m.gross_sales_gbp / nullif(m.orders, 0)                                   as avg_order_value_gbp,
    a.active_customers,
    coalesce(n.new_customers, 0)                                              as new_customers,
    a.active_customers - coalesce(n.new_customers, 0)                         as returning_customers,
    (a.active_customers - coalesce(n.new_customers, 0)) * 1.0 / nullif(a.active_customers, 0) as returning_customer_share
from m
left join active a using (month)
left join newc n using (month)
