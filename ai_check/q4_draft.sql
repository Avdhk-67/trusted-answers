select avg("Quantity" * "Price") as answer from raw.invoice_lines where "InvoiceDate" >= '2010-11-01' and "InvoiceDate" < '2010-12-01'
