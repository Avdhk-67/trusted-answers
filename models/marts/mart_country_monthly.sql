-- Grain: month x country.
select
    cast(date_trunc('month', invoice_ts) as date)                             as month,
    country,
    sum(line_total_gbp) filter (where line_type = 'sale')                     as gross_sales_gbp,
    sum(line_total_gbp) filter (where line_type = 'return')                   as returns_gbp,
    sum(line_total_gbp)                                                       as net_revenue_gbp,
    count(distinct invoice_id) filter (where line_type = 'sale')              as orders
from {{ ref('fct_sales_lines') }}
group by 1, 2
