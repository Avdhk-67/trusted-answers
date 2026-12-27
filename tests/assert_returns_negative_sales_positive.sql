select * from {{ ref('fct_sales_lines') }}
where (line_type = 'sale' and quantity <= 0) or (line_type = 'return' and quantity >= 0)
