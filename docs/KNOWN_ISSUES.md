# Known issues and limits

- **Returns timing:** returns are matched to the month they were issued (decision 7), so a month with many
  returns of earlier sales shows a lower net revenue. January 2011 is an example (return rate about 13.7%).
- **New customers in Dec 2009:** the data starts in Dec 2009, so everyone active then looks "new".
- **Guest checkouts** (about 13% of revenue) are missing from customer metrics.
- **Repeat lines:** decision 2 is a judgment call. Turning it off raises gross sales; see DECISIONS.md.
- **Single retailer, 2009-2011:** one real dataset. It shows the method, not a general benchmark.
- **Runs on DuckDB** (a local database). It has not been run on Snowflake or BigQuery.
- **The AI first drafts** in `ai_check/` were written by me, with Claude's help, to show common mistakes. They are not a
  measurement of how often a particular AI tool is wrong.
- **`scripts/ask.py`:** the safety guard is unit-tested; the live model call needs your own API key and was not
  run during development.
- **Two giant same-day order-and-cancel pairs** distort gross sales and return rate in single months: customer 12346
  ordered and cancelled £77,184 of jars on 18 Jan 2011, and customer 16446 ordered and cancelled £168,470 of
  paper-craft kits on 9 Dec 2011. Net revenue is unaffected, but January 2011 shows a 13.7% return rate and
  December 2011 a 28.3% one. Both were left in on purpose and are documented, not hidden.
- **December 2011 is a partial month** (the data ends on 9 Dec 2011), so never compare it with a full month.
- **Upload tool (tab 5):** it only accepts the retail invoice-line layout; other layouts are rejected with the list of missing
  columns, not guessed. The cleaning rules are fixed and tuned to this layout. The question reader matches a fixed set of
  metrics and phrasings, so an unusual wording can be refused even when the number exists. It cannot split new or returning
  customers by country, and currency is whatever the file uses. The .xlsx path was tested on the small sample and the .csv and
  .parquet paths in unit tests; the full 45 MB Excel file was not uploaded through the page (use `dbt` or the demo-data button for it).
