-- Grain: product (stock code), all time.
select
    stock_code,
    mode(description)                                                         as description,
    sum(line_total_gbp) filter (where line_type = 'sale')                     as gross_sales_gbp,
    sum(quantity) filter (where line_type = 'sale')                           as units_sold,
    count(distinct invoice_id) filter (where line_type = 'sale')              as orders
from {{ ref('fct_sales_lines') }}
group by 1
