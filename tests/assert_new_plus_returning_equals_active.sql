select * from {{ ref('mart_revenue_monthly') }}
where new_customers + returning_customers <> active_customers or returning_customers < 0
