-- Grain: one row per VALID product invoice line. This is the only table revenue is calculated from.
-- Excluded on purpose: bad-debt adjustments (invoice starts with A), non-product codes such as
-- POST, DOT, M, BANK CHARGES, and lines with a zero or negative price.
select
    invoice_id,
    case when is_cancellation then 'return' else 'sale' end   as line_type,
    invoice_ts, invoice_date, customer_id, country,
    stock_code, description, quantity, unit_price_gbp, line_total_gbp
from {{ ref('stg_invoice_lines') }}
where not is_adjustment
  and is_product_line
  and unit_price_gbp > 0
