"""Answer plain-English questions from the cleaned upload only. No AI model is involved: a question is
matched to a metric, a period and an optional country, and the number is calculated with SQL on the
trusted tables built from the uploaded file. Anything not understood is refused, never guessed."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

from engine.pipeline import Engine

MONTHS = {"january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3, "april": 4, "apr": 4, "may": 5,
          "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8, "september": 9, "sept": 9, "sep": 9,
          "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12}
MON_RE = "|".join(sorted(MONTHS, key=len, reverse=True))
YEAR = r"((?:19|20)\d{2})"

LABELS = {"net": "Net revenue", "gross": "Gross sales", "returns": "Returns", "orders": "The number of orders",
          "units": "Units sold", "aov": "Average order value", "return_rate": "The return rate",
          "active": "The number of active customers", "new": "The number of new customers",
          "returning": "The number of returning customers", "returning_share": "The returning-customer share"}
DEFINITIONS = {
    "net": "Net revenue = gross sales + returns (returns are negative). Valid product lines only.",
    "gross": "Gross sales = quantity x price on sale invoices (invoice id not starting with C), before returns.",
    "returns": "Returns = quantity x price on cancellation invoices (id starting with C). Shown as a negative number.",
    "orders": "An order is one sale invoice.",
    "units": "Units sold = total quantity on sale invoices.",
    "aov": "Average order value = gross sales / number of sale invoices.",
    "return_rate": "Return rate = returns (as a positive number) / gross sales.",
    "active": "An active customer has at least one sale invoice in the period. Guest checkouts (no customer id) are not counted.",
    "new": "A new customer has their first-ever sale invoice in the period.",
    "returning": "Returning customers = active customers whose first-ever purchase was before the period.",
    "returning_share": "Returning share = returning customers / active customers.",
}
PCT = {"return_rate", "returning_share"}
COUNT = {"orders", "units", "active", "new", "returning"}
COUNTRY_ALIASES = {"uk": "United Kingdom", "u.k.": "United Kingdom", "britain": "United Kingdom", "england": "United Kingdom",
                   "usa": "USA", "america": "USA", "holland": "Netherlands"}


@dataclass
class Period:
    start: pd.Timestamp | None
    end: pd.Timestamp | None
    label: str
    kind: str  # month | quarter | year | all


@dataclass
class Answer:
    ok: bool
    text: str
    sql: str | None = None
    definition: str | None = None
    notes: list = field(default_factory=list)
    table: pd.DataFrame | None = None


class NeedYear(Exception):
    pass


def _month_period(y: int, m: int) -> Period:
    s = pd.Timestamp(y, m, 1)
    return Period(s, s + pd.offsets.MonthBegin(1), s.strftime("%B %Y"), "month")


def parse_period(q: str, eng: Engine) -> tuple[Period, bool]:
    """Return (period, defaulted). Raises NeedYear when a month is named without a year and the file has several."""
    m = re.search(rf"\b({MON_RE})\.?,?\s+(?:of\s+)?{YEAR}\b", q)
    if m:
        return _month_period(int(m.group(2)), MONTHS[m.group(1)]), False
    m = re.search(rf"\b{YEAR}[-/](0?[1-9]|1[0-2])\b", q)
    if m:
        return _month_period(int(m.group(1)), int(m.group(2))), False
    m = re.search(rf"\b(0?[1-9]|1[0-2])/{YEAR}\b", q)
    if m:
        return _month_period(int(m.group(2)), int(m.group(1))), False
    m = re.search(rf"\bq([1-4])\s*,?\s*{YEAR}\b", q)
    if m:
        qn, y = int(m.group(1)), int(m.group(2))
        s = pd.Timestamp(y, 3 * qn - 2, 1)
        return Period(s, s + pd.DateOffset(months=3), f"Q{qn} {y}", "quarter"), False
    m = re.search(rf"\b{YEAR}\b", q)
    if m:
        y = int(m.group(1))
        return Period(pd.Timestamp(y, 1, 1), pd.Timestamp(y + 1, 1, 1), str(y), "year"), False
    m = re.search(rf"\b(?:in|during|for|of|on|since)\s+({MON_RE})\b", q) or re.search(rf"\b({MON_RE})\b", q.replace(" may ", " "))
    if m:
        mo = MONTHS[m.group(1)]
        years = [r[0] for r in eng.query(f"select distinct year(invoice_ts) from fct where month(invoice_ts) = {mo} order by 1")[1]]
        if len(years) == 1:
            return _month_period(int(years[0]), mo), False
        if len(years) > 1:
            raise NeedYear(f"This file has {pd.Timestamp(2000, mo, 1):%B} in more than one year ({', '.join(str(int(y)) for y in years)}). Please include the year, for example \"{pd.Timestamp(2000, mo, 1):%B} {int(years[-1])}\".")
        return _month_period(eng.last_ts.year, mo), False
    if re.search(r"\b(all time|overall|in total|total|ever|so far|whole|entire|lifetime|altogether)\b", q):
        return Period(None, None, "the whole file", "all"), False
    return Period(None, None, "the whole file", "all"), True


def parse_country(q: str, eng: Engine) -> str | None:
    best = None
    for c in eng.countries:
        if re.search(rf"(?<![a-z]){re.escape(c.lower())}(?![a-z])", q) and (best is None or len(c) > len(best)):
            best = c
    for alias, target in COUNTRY_ALIASES.items():
        if target in eng.countries and re.search(rf"(?<![a-z]){re.escape(alias)}(?![a-z])", q) and best is None:
            best = target
    return best


def detect_metric(q: str) -> str | None:
    rules = [
        (r"average order|avg order|\baov\b|average basket|order value", "aov"),
        (r"return rate|returns rate|refund rate|percentage of returns|% returned|share of returns", "return_rate"),
        (r"(returning|repeat) customers?.*(share|percent|proportion|rate|%)|(share|percent|proportion|rate|%).*(returning|repeat) customers?", "returning_share"),
        (r"returning customers?|repeat customers?|repeat buyers?", "returning"),
        (r"new customers?|new buyers?|first[- ]time", "new"),
        (r"customers?|buyers?|shoppers?", "active"),
        (r"\borders?\b|invoices?|transactions?|purchases", "orders"),
        (r"units|items sold|pieces|quantity|how many items", "units"),
        (r"\breturns?\b|refunds?|returned", "returns"),
        (r"gross (sales|revenue)", "gross"),
        (r"net revenue|revenue|turnover|income|earn", "net"),
        (r"\bsales\b|\bsold\b", "gross"),
    ]
    for pat, metric in rules:
        if re.search(pat, q):
            return metric
    return None


def _where(period: Period, country: str | None, extra: str = "") -> str:
    parts = []
    if period.start is not None:
        parts.append(f"invoice_ts >= '{period.start:%Y-%m-%d}' and invoice_ts < '{period.end:%Y-%m-%d}'")
    if country:
        parts.append("country = '" + country.replace("'", "''") + "'")
    if extra:
        parts.append(extra)
    return ("where " + " and ".join(parts)) if parts else ""


SALE = "filter (where line_type = 'sale')"
RET = "filter (where line_type = 'return')"
EXPR = {
    "gross": f"sum(line_total) {SALE}", "returns": f"sum(line_total) {RET}", "net": "sum(line_total)",
    "orders": f"count(distinct invoice_id) {SALE}", "units": f"sum(quantity) {SALE}",
    "aov": f"sum(line_total) {SALE} / nullif(count(distinct invoice_id) {SALE}, 0)",
    "return_rate": f"-sum(line_total) {RET} / nullif(sum(line_total) {SALE}, 0)",
    "active": "count(distinct customer_id) filter (where line_type = 'sale' and customer_id is not null)",
}


def metric_sql(metric: str, period: Period, country: str | None) -> str:
    w = _where(period, country)
    if metric in EXPR:
        return f"select {EXPR[metric]} as value from fct {w}"
    new_w = "" if period.start is None else f"where first_order_ts >= '{period.start:%Y-%m-%d}' and first_order_ts < '{period.end:%Y-%m-%d}'"
    new = f"(select count(*) from dim_customers {new_w})"
    active = f"(select {EXPR['active']} from fct {w})"
    if metric == "new":
        return f"select {new} as value"
    if metric == "returning":
        return f"select {active} - {new} as value"
    return f"select ({active} - {new}) * 1.0 / nullif({active}, 0) as value"  # returning_share


def fmt(metric: str, v: float) -> str:
    if metric in PCT:
        return f"{v * 100:.1f}%"
    if metric in COUNT:
        return f"{v:,.0f}"
    return f"{v:,.2f}"


def _coverage_notes(period: Period, eng: Engine) -> list:
    notes = []
    r = eng.report
    if period.kind == "all":
        return notes
    if r["partial_first_month"] and period.start <= eng.first_ts < period.end:
        notes.append(f"The file starts on {eng.first_ts:%d %B %Y}, so the first month is only partly covered.")
    if r["partial_last_month"] and period.start <= eng.last_ts < period.end:
        notes.append(f"The file ends on {eng.last_ts:%d %B %Y}, so the last month is only partly covered.")
    return notes


def _ranking(q: str, eng: Engine, period: Period, defaulted: bool) -> Answer | None:
    ent = None
    for pat, name in ((r"countr(?:y|ies)", "country"), (r"products?|items?", "product"), (r"customers?", "customer")):
        if re.search(pat, q):
            ent = name
            break
    if ent is None or not re.search(r"\b(top|best[- ]selling|best|highest|biggest|largest|most|which)\b", q) or re.search(r"how many|number of", q):
        return None
    m = re.search(r"\btop\s*(\d+)", q)
    singular = not re.search(r"countries|products|items|customers", q)
    n = int(m.group(1)) if m else (1 if singular else 5)
    n = max(1, min(n, 20))
    if re.search(r"\borders?\b", q):
        measure, mlabel, expr = "orders", "number of orders", EXPR["orders"]
    elif re.search(r"units|best[- ]selling|most sold|quantity|selling", q):
        measure, mlabel, expr = "units", "units sold", EXPR["units"]
    elif re.search(r"\bsales\b", q) and not re.search(r"revenue", q):
        measure, mlabel, expr = "gross", "gross sales", EXPR["gross"]
    else:
        measure, mlabel, expr = "net", "net revenue", EXPR["net"]
    w = _where(period, None, "customer_id is not null" if ent == "customer" else "")
    if ent == "country":
        sel, grp = "country as country", "country"
    elif ent == "product":
        sel, grp = "stock_code, mode(description) as description", "stock_code"
    else:
        sel, grp = "customer_id", "customer_id"
    sql = f"select {sel}, {expr} as {measure} from fct {w} group by {grp} order by {measure} desc limit {n}"
    cols, rows = eng.query(sql)
    if not rows:
        return Answer(False, f"No sales were found in this file for {period.label}.")
    df = pd.DataFrame(rows, columns=cols)
    word = {"country": "countries", "product": "products", "customer": "customers"}[ent]
    first = df.iloc[0]
    name = first.iloc[0] if ent == "country" else (f"{first.iloc[0]} ({first.iloc[1]})" if ent == "product" else f"customer {int(first.iloc[0])}")
    val = first.iloc[-1]
    if n == 1:
        text = f"The top {ent} by {mlabel} in {period.label} was {name}, with {val:,.0f}." if measure in ("units", "orders") else f"The top {ent} by {mlabel} in {period.label} was {name}, with {val:,.2f}."
    else:
        text = f"Top {len(df)} {word} by {mlabel} in {period.label} are listed below. Number 1 is {name}."
    notes = _coverage_notes(period, eng)
    if defaulted:
        notes.insert(0, "You did not name a period, so I used the whole file.")
    return Answer(True, text, sql, f"Ranked by {mlabel}. " + DEFINITIONS.get(measure, ""), notes, df)


def _month_ranking(q: str, eng: Engine) -> Answer | None:
    if not re.search(r"which month|best month|worst month|busiest month|highest month|lowest month|slowest month", q):
        return None
    metric = detect_metric(q) or "net"
    if metric not in EXPR:
        return Answer(False, "I can rank months by revenue, gross sales, returns, orders, units, average order value, return rate or active customers.")
    asc = bool(re.search(r"worst|lowest|slowest|least|smallest|fewest|minimum", q))
    ff, ef = eng.first_full_month, eng.end_full_months
    if ff >= ef:
        return Answer(False, "The file does not contain a complete month, so I cannot rank months.")
    sql = (f"select strftime(date_trunc('month', invoice_ts), '%B %Y') as month, {EXPR[metric]} as value from fct "
           f"where invoice_ts >= '{ff:%Y-%m-%d}' and invoice_ts < '{ef:%Y-%m-%d}' "
           f"group by date_trunc('month', invoice_ts) order by value {'asc' if asc else 'desc'} limit 5")
    cols, rows = eng.query(sql)
    df = pd.DataFrame(rows, columns=["month", "value"])
    top = df.iloc[0]
    text = f"{'Lowest' if asc else 'Highest'} month for {LABELS[metric].lower().removeprefix('the ')}: {top['month']}, at {fmt(metric, top['value'])}."
    return Answer(True, text, sql, DEFINITIONS[metric], ["Months only partly covered at the start or end of the file were left out of the ranking."], df)


def examples(eng: Engine) -> list:
    mid = eng.first_full_month + pd.DateOffset(months=max(0, (eng.end_full_months.to_period("M") - eng.first_full_month.to_period("M")).n // 2))
    out = [f"What was the revenue in {mid:%B %Y}?", "What was the average order value overall?", "Top 5 countries by revenue"]
    if len(eng.countries) > 1:
        out.append(f"How many orders came from {eng.countries[1]}?")
    out.append("Which month had the highest revenue?")
    return out


def answer(eng: Engine, question: str) -> Answer:
    q = " ".join(question.lower().replace("?", " ").replace(",", " , ").split()).replace(" , ", ", ")
    if not q:
        return Answer(False, "Type a question about the file.")
    if re.search(r"\b(why|forecast|predict|prediction|will|should|recommend|explain|reason|cause|because|compare|versus|vs|trend|opinion|likely)\b", q):
        return Answer(False, "I only report numbers that can be calculated from the file (totals, averages, counts, rankings). "
                             "I cannot explain reasons, compare periods, forecast or give opinions. Try: \"" + examples(eng)[0] + "\"")
    try:
        period, defaulted = parse_period(q, eng)
    except NeedYear as e:
        return Answer(False, str(e))
    if period.start is not None and (period.end <= eng.first_ts or period.start > eng.last_ts):
        return Answer(False, f"This file has no sales for {period.label}. It covers {eng.first_ts:%d %B %Y} to {eng.last_ts:%d %B %Y}.")
    ranked = _month_ranking(q, eng) or _ranking(q, eng, period, defaulted)
    if ranked:
        return ranked
    metric = detect_metric(q)
    country = parse_country(q, eng)
    if metric is None:
        return Answer(False, "I did not recognise the metric in that question. I can answer about: revenue, gross sales, returns, orders, units sold, "
                             "average order value, return rate, customers (active, new, returning), top countries/products/customers, and best or worst month. "
                             "Try: \"" + examples(eng)[0] + "\"")
    if country and metric in {"new", "returning", "returning_share"}:
        return Answer(False, "New and returning customers cannot be split by country (a customer's first purchase may have been in another country). "
                             "Ask for the whole file instead, or use revenue, orders or active customers by country.")
    if metric in {"returning", "returning_share"} and period.kind == "all":
        return Answer(False, "Returning customers need a specific month, quarter or year to compare against. For example: \"returning customer share in " + f"{eng.last_ts.year}\".")
    sql = metric_sql(metric, period, country)
    cols, rows = eng.query(sql)
    value = rows[0][0] if rows else None
    if value is None:
        return Answer(False, f"No matching sales were found in this file for {period.label}{' in ' + country if country else ''}.")
    where = f" in {country}" if country else ""
    when = "across the whole file" if period.kind == "all" else f"in {period.label}"
    text = f"{LABELS[metric]}{where} {when} was {fmt(metric, value)}."
    notes = []
    if defaulted:
        notes.append("You did not name a period, so I used the whole file.")
    notes += _coverage_notes(period, eng)
    if metric not in PCT and metric not in COUNT:
        notes.append("Amounts are in the currency used in your file.")
    return Answer(True, text, sql, DEFINITIONS[metric], notes)
