-- Known-answer test: every headline number must equal the independently computed answer key.
-- Returns the rows that DISAGREE (a test passes when it returns zero rows).
with actual as (
    select 'total_net_revenue' as metric, 'all' as period, sum(net_revenue_gbp) as v from {{ ref('mart_revenue_monthly') }}
    union all select 'total_gross_sales', 'all', sum(gross_sales_gbp) from {{ ref('mart_revenue_monthly') }}
    union all select 'total_returns', 'all', sum(returns_gbp) from {{ ref('mart_revenue_monthly') }}
    union all select 'total_orders', 'all', sum(orders) from {{ ref('mart_revenue_monthly') }}
    union all select 'total_customers', 'all', count(*) from {{ ref('dim_customers') }}
    union all select 'gross_sales',      cast(month as varchar), gross_sales_gbp      from {{ ref('mart_revenue_monthly') }}
    union all select 'returns',          cast(month as varchar), returns_gbp          from {{ ref('mart_revenue_monthly') }}
    union all select 'net_revenue',      cast(month as varchar), net_revenue_gbp      from {{ ref('mart_revenue_monthly') }}
    union all select 'orders',           cast(month as varchar), orders               from {{ ref('mart_revenue_monthly') }}
    union all select 'avg_order_value',  cast(month as varchar), avg_order_value_gbp  from {{ ref('mart_revenue_monthly') }}
    union all select 'active_customers', cast(month as varchar), active_customers     from {{ ref('mart_revenue_monthly') }}
    union all select 'new_customers',    cast(month as varchar), new_customers        from {{ ref('mart_revenue_monthly') }}
    union all select 'returning_share',  cast(month as varchar), returning_customer_share from {{ ref('mart_revenue_monthly') }}
)
select g.metric, g.period, g.expected_value, a.v as actual_value
from {{ ref('golden_answers') }} g
left join actual a on a.metric = g.metric and a.period = g.period
where a.v is null or abs(a.v - g.expected_value) > 0.01 + 0.0001 * abs(g.expected_value)
