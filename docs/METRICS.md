# Metric definitions (the single source of truth)

All figures are in GBP. Data: UK online gift-ware retailer, 1 Dec 2009 to 9 Dec 2011 (see README for source).
Always read the `marts` tables, never `raw` or `staging`.

| Metric | Definition | Table.column |
|---|---|---|
| Gross sales | Sum of quantity x price on **sale** invoices (invoice id does not start with C) | `mart_revenue_monthly.gross_sales_gbp` |
| Returns | Sum of quantity x price on **cancellation** invoices (id starts with C). A negative number | `returns_gbp` |
| Net revenue | Gross sales + returns. **This is what "revenue" means.** | `net_revenue_gbp` |
| Order | One sale invoice | `orders` |
| Average order value | Gross sales / orders | `avg_order_value_gbp` |
| Return rate | Returns / gross sales (shown as a positive share) | `return_rate` |
| Active customer | A customer id with at least one sale invoice in the month | `active_customers` |
| New customer | An active customer whose first-ever sale invoice is in that month | `new_customers` |
| Returning customer | Active customer who is not new | `returning_customers` |
| Returning share | Returning customers / active customers | `returning_customer_share` |

**What counts as a valid line:** product lines only. Excluded: bad-debt adjustments (invoice starts with A),
non-product codes (POST, DOT, M, BANK CHARGES, ADJUST, etc.) and lines with price 0 or less.

**Guest checkouts** have no customer id. They count in revenue and orders (about 13% of sale revenue) but
cannot be counted as customers.
