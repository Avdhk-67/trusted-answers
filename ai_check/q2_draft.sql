select sum("Quantity" * "Price") as answer from raw.invoice_lines where "InvoiceDate" >= '2010-12-01' and "InvoiceDate" < '2011-01-01'
