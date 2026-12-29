"""Get company financials from official SEC filings (free and public, US companies only)."""

import json
from datetime import date, timedelta
from pathlib import Path

import requests

# The number the SEC uses for each company
CIK = {
    "AAPL": "0000320193",
    "MSFT": "0000789019",
    "NVDA": "0001045810",
    "GOOGL": "0001652044",
    "AMZN": "0001018724",
}

# Companies use different names for the same thing, so we try each in order
NAMES = {
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax"],
    "operating": ["OperatingIncomeLoss"],
    "profit": ["NetIncomeLoss"],
    "eps": ["EarningsPerShareDiluted"],
    "cash_in": ["NetCashProvidedByUsedInOperatingActivities"],
    "spending": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
}
SAVED = Path(__file__).parent / "data" / "financials.json"


def read_periods(facts, names):
    """Return {(start, end): value}, using the newest filing for each period."""
    result = {}
    for name in reversed(names):  # the first name is read last, so it wins
        found = {}
        for values in facts.get(name, {}).get("units", {}).values():
            for v in values:
                if "start" in v and v["form"][:4] in ("10-K", "10-Q"):
                    key = (date.fromisoformat(v["start"]), date.fromisoformat(v["end"]))
                    if key not in found or v["filed"] >= found[key][0]:
                        found[key] = (v["filed"], v["val"])
        result.update({key: value for key, (_, value) in found.items()})
    return result


def full_years(periods):
    """Only the periods that last about one year, as {end: value}."""
    return {end: v for (start, end), v in periods.items() if 350 <= (end - start).days <= 380}


def near(a, b):
    return abs((a - b).days) <= 10


def last_12_months(periods, year_end):
    """Last full year + this year so far - the same part of last year."""
    total = full_years(periods)[year_end]
    so_far = [(end, start, v) for (start, end), v in periods.items()
              if near(start, year_end + timedelta(days=1)) and end > year_end]
    if not so_far:
        return total, year_end
    end, start, value = max(so_far)
    year = timedelta(days=364)
    before = [v for (s, e), v in periods.items() if near(s, start - year) and near(e, end - year)]
    if not before:
        raise ValueError(f"no matching period a year before {end}")
    return total + value - before[0], end


def debt_on(facts, day):
    """Long-term debt on one day: the part due within a year plus the rest."""
    total = 0
    for name in ("LongTermDebtCurrent", "LongTermDebtNoncurrent"):
        found = [(v["filed"], v["val"]) for v in facts[name]["units"]["USD"]
                 if near(date.fromisoformat(v["end"]), day)]
        if not found:
            raise ValueError(f"no debt figure for {day}")
        total += max(found)[1]  # the newest filing
    return total


def adjust_for_splits(rows):
    """Old filings show profit per share from before a share split. Put it on today's basis."""
    for older, newer in zip(rows[-2::-1], rows[:0:-1]):  # newest pair first
        shares_before = older["profit"] / older["eps"]
        shares_after = newer["profit"] / newer["eps"]
        split = round(shares_after / shares_before)
        if split >= 2:
            older["eps"] = round(older["eps"] / split, 2)


def read_company(facts):
    periods = {key: read_periods(facts, names) for key, names in NAMES.items()}
    years = {key: full_years(p) for key, p in periods.items()}
    ends = sorted(set.intersection(*(set(y) for y in years.values())))[-5:]
    if len(ends) < 5 or (date.today() - ends[-1]).days > 500:
        raise ValueError("full-year figures are missing or old")

    rows = [{"end": end.isoformat(), **{key: years[key][end] for key in NAMES}} for end in ends]
    adjust_for_splits(rows)
    latest, latest_ends = {}, set()
    for key in NAMES:
        latest[key], end = last_12_months(periods[key], ends[-1])
        latest_ends.add(end)
    if len(latest_ends) != 1:
        raise ValueError("the latest figures cover different dates")
    end = latest_ends.pop()
    latest["end"] = end.isoformat()
    latest["debt"] = debt_on(facts, end)
    latest["debt_before"] = debt_on(facts, end - timedelta(days=364))

    for row in rows + [latest]:
        row["free_cash"] = row["cash_in"] - row["spending"]
    return {"years": rows, "latest": latest}


def get_financials():
    """Read the newest filings. If the SEC can't be reached, use the last saved copy."""
    saved = json.loads(SAVED.read_text(encoding="utf-8")) if SAVED.exists() else {}
    for ticker, cik in CIK.items():
        try:
            reply = requests.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json",
                                 headers={"User-Agent": "research-script"}, timeout=30)
            reply.raise_for_status()
            saved[ticker] = read_company(reply.json()["facts"]["us-gaap"])
        except (requests.RequestException, ValueError, KeyError) as error:
            if ticker not in saved:
                raise SystemExit(f"{ticker}: no financials ({error}), so nothing was built")
            print(f"{ticker}: using saved financials ({error})")
    SAVED.parent.mkdir(exist_ok=True)
    SAVED.write_text(json.dumps(saved, indent=1), encoding="utf-8")
    return saved
