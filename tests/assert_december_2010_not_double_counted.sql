-- The source file repeats 1-9 Dec 2010 in both sheets. After staging, that window must hold exactly
-- as many lines as one sheet alone (before removing repeats), never twice as many.
{{ config(severity='error') }}
with raw_one_sheet as (
    select count(*) as n from {{ source('retail', 'invoice_lines') }}
    where source_sheet = 'Year 2009-2010' and "InvoiceDate" >= '2010-12-01' and "InvoiceDate" < '2010-12-10'
), staged as (
    select count(*) as n from {{ ref('stg_invoice_lines') }}
    where invoice_ts >= '2010-12-01' and invoice_ts < '2010-12-10'
)
select staged.n as staged_lines, raw_one_sheet.n as one_sheet_lines
from staged, raw_one_sheet where staged.n > raw_one_sheet.n
