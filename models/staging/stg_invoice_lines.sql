-- One row per invoice line, typed and flagged. Rows removed: (1) the duplicated sheet overlap, always;
-- (2) identical repeated lines, unless the dedupe_exact_duplicates variable is false.
with src as (
    select
        "Invoice"                                         as invoice_id,
        "StockCode"                                       as stock_code,
        "Description"                                     as description,
        cast("Quantity" as integer)                       as quantity,
        cast("InvoiceDate" as timestamp)                  as invoice_ts,
        cast("Price" as double)                           as unit_price_gbp,
        cast("Customer ID" as bigint)                     as customer_id,
        "Country"                                         as country,
        source_sheet
    from {{ source('retail', 'invoice_lines') }}
),
-- The file has two sheets that both contain 1-9 Dec 2010 (22,523 identical rows each).
-- Keep that window only from the first sheet, otherwise December 2010 is counted twice.
no_overlap as (
    select * from src
    where not (source_sheet = 'Year 2010-2011'
               and invoice_ts <= (select max(invoice_ts) from src where source_sheet = 'Year 2009-2010'))
),
ranked as (
    select *,
        row_number() over (
            partition by invoice_id, stock_code, description, quantity, invoice_ts,
                         unit_price_gbp, customer_id, country
            order by invoice_id
        ) as copy_number
    from no_overlap
)
select
    invoice_id, stock_code, description, quantity, invoice_ts,
    cast(invoice_ts as date)                              as invoice_date,
    unit_price_gbp, customer_id, country,
    quantity * unit_price_gbp                             as line_total_gbp,
    invoice_id like 'C%'                                  as is_cancellation,
    invoice_id like 'A%'                                  as is_adjustment,
    regexp_matches(stock_code, '^[0-9]{5}')               as is_product_line,
    customer_id is null                                   as is_guest,
    copy_number > 1                                       as is_repeat_copy
from ranked
{% if var('dedupe_exact_duplicates') %}where copy_number = 1{% endif %}
