select count(distinct "Customer ID") as answer from raw.invoice_lines where "InvoiceDate" >= '2011-01-01' and "InvoiceDate" < '2011-02-01'
