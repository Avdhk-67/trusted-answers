-- Known limitation surfaced on purpose: guest checkouts have no customer id, so customer metrics
-- (active, new, returning) cover only part of sales. Warns if guests exceed 20% of sale revenue.
{{ config(severity='warn') }}
select round(sum(line_total_gbp) filter (where customer_id is null) / sum(line_total_gbp), 4) as guest_revenue_share
from {{ ref('fct_sales_lines') }} where line_type = 'sale'
having sum(line_total_gbp) filter (where customer_id is null) / sum(line_total_gbp) > 0.20
