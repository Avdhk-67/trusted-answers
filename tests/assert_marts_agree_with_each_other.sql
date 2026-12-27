-- Three different marts must tell the same revenue story. Returns rows only when they disagree.
with t as (
    select 'monthly vs country' as check_name,
           (select sum(net_revenue_gbp) from {{ ref('mart_revenue_monthly') }}) as a,
           (select sum(net_revenue_gbp) from {{ ref('mart_country_monthly') }}) as b
    union all
    select 'monthly vs fact',
           (select sum(net_revenue_gbp) from {{ ref('mart_revenue_monthly') }}),
           (select sum(line_total_gbp) from {{ ref('fct_sales_lines') }})
)
select * from t where abs(a - b) > 0.01
