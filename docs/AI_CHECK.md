# AI answer check

Seven business questions, answered three ways: (1) a first-draft query on the raw table, the kind an AI tool writes
when it has no definitions; (2) the trusted query on the `marts` tables; (3) the independent answer key
(`scripts/independent_truth.py`, pandas, not SQL). Run it yourself: `python scripts/ai_answer_check.py dev.duckdb reference/truth.json reference/ai_check_results.json`.

| Question | Answer key | First draft (raw) | Error | Trusted marts | Why the draft is wrong |
|---|---|---|---|---|---|
| What is our total revenue (Dec 2009 to Dec 2011)? | 18,926,266.18 | 19,287,250.57 | +1.9% | 18,926,266.18 (-0.000%) | Three effects net out: +£431,717 of duplicated lines (sheet overlap and repeats), +£76,882 of postage and fee lines, -£147,614 of bad-debt adjustments. |
| What was revenue in December 2010? | 758,024.37 | 1,126,445.47 | +48.6% | 758,024.37 (-0.000%) | The December 2010 overlap was counted twice (22,523 lines on both sheets). |
| How many orders did we get in November 2010? | 2,719.00 | 3,669.00 | +34.9% | 2,719.00 (+0.000%) | Counted 950 extra invoices as orders: 576 cancellations plus 374 invoices that hold only postage, fees or zero-price items. |
| What was the average order value in November 2010? | 525.76 | 18.24 | -96.5% | 525.76 (+0.001%) | Averaged per invoice LINE instead of per invoice (order). |
| How many customers bought in January 2011? | 739.00 | 783.00 | +6.0% | 739.00 (+0.000%) | Counted 44 customers whose only activity that month was a cancellation or a non-product line. |
| What share of June 2011 customers were returning customers? | 0.8909 | 0.3159 | -64.5% | 0.8909 (+0.001%) | Misread 'returning' as 'ordered more than once this month' instead of 'first purchase was earlier'. |
| How many customers have we ever had? | 5,852.00 | 5,942.00 | +1.5% | 5,852.00 (+0.000%) | Counted 90 customers who only ever had cancellations or invalid lines. |

**Fairness note:** I wrote the drafts with Claude, my AI assistant, knowing where the traps were. This illustrates the method; it does not
measure any specific AI tool. The value is that every wrong draft can be explained and the trusted table fixes it once.
