# Trusted Answers

**Making sure an AI tool gives the right number when someone asks a business question.**

A company wants its staff to ask "what was revenue last month?" and get an answer from an AI tool. The risk:
the tool queries the messy raw data, picks its own definition of "revenue", and returns a confident wrong number.
This project shows the fix on real public data: **clean the data once, write down what each metric means,
test it against an independent answer key, and let the AI read only the trusted tables.**

## Result in numbers

| | |
|---|---|
| Data | 1,067,371 real invoice lines from a UK online retailer, Dec 2009 to Dec 2011 |
| Removed as duplicates | 34,335 lines (22,523 from a repeated sheet, 11,812 identical repeats) |
| Questions answered by first-draft AI-style SQL on raw data | **7 of 7 wrong** (errors from +1.5% to -96.5%) |
| Same 7 questions on the trusted tables | **7 of 7 correct** (within 0.001%) |
| Checks | 17 dbt data tests, plus 9 unit tests on the query guard; all pass |

Headline example: revenue for December 2010 comes out **48.6% too high** from the raw file, because the Excel file
repeats 1 to 9 December 2010 on two sheets. Full table: [docs/AI_CHECK.md](docs/AI_CHECK.md).

## How it works (read top to bottom)

```
raw invoice lines  ->  staging (clean, flag)  ->  marts (metrics)  ->  AI tool reads ONLY marts
                              |                        |
                  34,335 duplicate lines out     tests compare marts to an independent
                                                   pandas answer key (seed: golden_answers)
```

| Folder | What it does |
|---|---|
| `scripts/prepare_data.py`, `load_raw.py` | Turn the downloaded Excel file into a raw database table, with no cleaning |
| `models/staging/` | Types the columns, removes the repeated rows, flags cancellations, adjustments and guests |
| `models/marts/` | The trusted tables: monthly revenue, country, product, customers |
| `seeds/golden_answers.csv` | The answer key, computed in pandas by `scripts/independent_truth.py` |
| `tests/` | Known-answer test, cross-table agreement, no double-counting of Dec 2010, sign checks, a guest-share warning |
| `docs/METRICS.md` | What "revenue", "order", "returning customer" mean |
| `docs/DECISIONS.md` | Every cleaning rule, with how many rows and pounds it moves |
| `ai_check/`, `scripts/ai_answer_check.py` | Seven questions: first-draft SQL vs trusted SQL vs the answer key |
| `app.py` | The web demo described above |
| `scripts/ask.py` | Ask in plain English; the model may only run read-only queries on `marts` (guard is tested) |

## Run it

```bash
python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
mkdir -p data/raw/uci data/processed
curl -L -o data/raw/uci/o.zip "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
unzip data/raw/uci/o.zip -d data/raw/uci
python -I scripts/prepare_data.py data/raw/uci/online_retail_II.xlsx data/processed/online_retail_ii.parquet
python scripts/load_raw.py data/processed/online_retail_ii.parquet dev.duckdb
dbt build --profiles-dir .
python -I scripts/independent_truth.py data/processed/online_retail_ii.parquet reference/truth.json
python scripts/ai_answer_check.py dev.duckdb reference/truth.json reference/ai_check_results.json
```

## Web demo

```bash
pip install -r requirements-app.txt
streamlit run app.py
```

Four tabs: the idea in plain words, the same question answered from raw data and from the trusted tables,
a chart of raw against trusted monthly revenue, and a box to try the query guard. Run `dbt build` first.

## Data source

Chen, D. (2012). *Online Retail II* [Dataset]. UCI Machine Learning Repository.
https://doi.org/10.24432/C5CG6D. Licence: CC BY 4.0. The data is not stored in this repo; the commands above download it.

## How this was built

I built this project with Claude (Anthropic) as my AI assistant, which helped write the code, SQL and documentation.
Every number in this repo is produced by the code here and can be reproduced with the commands above.

## Honest limits

- I wrote the "first-draft" queries in `ai_check/` with Claude, knowing where the traps are. They illustrate the
  method; they are not a measurement of any particular AI tool.
- One real dataset, one retailer. Runs on DuckDB (local), not tested on Snowflake or BigQuery.
- The live model call in `scripts/ask.py` needs your own API key and was not exercised in testing; its safety guard is.
- Cleaning rules are judgment calls, listed with their size in [docs/DECISIONS.md](docs/DECISIONS.md). Open issues:
  [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md).
