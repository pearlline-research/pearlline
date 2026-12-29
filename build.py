"""Build the Pearlline website into the site folder.

GitHub runs this after every trading day. If any prices are missing or old, it stops
with an error, so the last good version of the website stays online.
"""

import json
import shutil
import sys
from datetime import date, datetime, timezone
from html import escape
from pathlib import Path

import pandas as pd
from markdown_it import MarkdownIt

from company_page import company_content, comparison_rows
from financials import get_financials
from prices import get_prices, return_since, volatility, worst_fall, yearly_return

FIRM = "Pearlline"
WATCHLIST = ["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "2222.SR"]
# A new US company also needs its number in financials.py and a file in the notes folder
MARKET = "SPY"         # a fund that follows the S&P 500
MAX_AGE_DAYS = 7       # prices older than this mean something is wrong

HERE = Path(__file__).parent
SITE = HERE / "site"


# ---------- Data ----------

def get_numbers(prices):
    return {
        "year1": return_since(prices, 1),
        "year3": return_since(prices, 3),
        "per_year": yearly_return(prices),
        "worst": worst_fall(prices),
        "volatility": volatility(prices),
    }


def growth_of_100(prices):
    return [round(float(p), 2) for p in prices / prices.iloc[0] * 100]


def check_fresh(ticker, prices):
    age = (date.today() - prices.index[-1].date()).days
    if age > MAX_AGE_DAYS:
        sys.exit(f"{ticker}: the latest price is {age} days old, so nothing was built")


def build_report(ticker, market):
    stock, name, currency = get_prices(ticker)
    if stock is None:
        sys.exit(f"{ticker}: no prices found, so nothing was built")

    # Compare both over the same dates
    both = pd.DataFrame({"stock": stock, "market": market}).dropna()
    if len(both) < 30:
        sys.exit(f"{ticker}: not enough price history, so nothing was built")
    check_fresh(ticker, both)

    first_day = both.index[0]
    print(f"{ticker}: done")
    return {
        "ticker": ticker,
        "name": name,
        "currency": currency,
        "price": float(both["stock"].iloc[-1]),
        "start": f"{first_day:%Y-%m-%d}",
        "days": [int(d) for d in (both.index - first_day).days],
        "stock_line": growth_of_100(both["stock"]),
        "market_line": growth_of_100(both["market"]),
        "stock": get_numbers(both["stock"]),
        "market": get_numbers(both["market"]),
    }


# ---------- Pieces of pages ----------

def long_date(day):
    return f"{day.day} {day:%b %Y}"


def hero_line(market):
    """Draw the S&P 500 as a line that ends in a pearl."""
    points = market.iloc[::-5].iloc[::-1]  # every fifth day, always keeping the last one
    low, high = points.min(), points.max()
    last = len(points) - 1
    xy = [(i / last * 930, 310 - (p - low) / (high - low) * 250)
          for i, p in enumerate(points)]
    path = "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in xy)
    x, y = xy[-1]
    return (f'<path d="{path}"/><circle cx="{x:.1f}" cy="{y:.1f}" r="30" fill="url(#pearl)"/>'
            f'<ellipse cx="{x - 10:.1f}" cy="{y - 12:.1f}" rx="8" ry="5" fill="#fff" opacity=".9"/>')


def company_rows(reports):
    rows = []
    for r in reports:
        rows.append(
            f'<tr><th scope="row"><a href="{r["page"] or "research.html#" + slug(r["ticker"])}">{escape(r["name"])}</a></th>'
            f'<td>{r["stock_line"][-1]:.0f}</td><td>{r["market_line"][-1]:.0f}</td>'
            f'<td>\u2212{abs(r["stock"]["worst"]):.0%}</td></tr>')
    return "\n".join(rows)


def slug(ticker):
    """2222.SR becomes 2222-sr. report.js uses the same rule."""
    return "".join(c if c.isalnum() else "-" for c in ticker.lower())


def to_html(text):
    return MarkdownIt("commonmark", {"html": False}).render(text)


def load_articles():
    """Articles are files like 2026-12-29-my-title.md. The first line is '# Title'."""
    articles = []
    for path in sorted((HERE / "articles").glob("*.md"), reverse=True):
        title, _, body = path.read_text(encoding="utf-8").partition("\n")
        articles.append({
            "title": title.lstrip("# ").strip(),
            "date": datetime.strptime(path.name[:10], "%Y-%m-%d"),
            "url": f"articles/{path.stem[11:]}.html",
            "body": to_html(body),
        })
    return articles


def article_list(articles):
    return "\n".join(
        f'<li><a href="{a["url"]}">{escape(a["title"])}</a><span>{long_date(a["date"])}</span></li>'
        for a in articles)


# ---------- Whole pages ----------

def write_page(filename, title, description, content, root=None):
    """Put the content inside base.html, which holds the menu and the footer."""
    page = (HERE / "pages" / "base.html").read_text(encoding="utf-8")
    values = {
        "content": content,  # first, so {{firm}} and {{root}} inside it are filled in too
        "title": escape(title),
        "description": escape(description),
        "firm": FIRM,
        "root": root if root is not None else "../" if "/" in filename else "",
        "year": str(date.today().year),
    }
    for key, value in values.items():
        page = page.replace("{{" + key + "}}", value)
    path = SITE / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page, encoding="utf-8")


def load_page(name, **values):
    text = (HERE / "pages" / name).read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def main():
    # Get all the data first. Nothing is written unless every company worked
    market, _, _ = get_prices(MARKET)
    if market is None:
        sys.exit("Could not get S&P 500 prices, so nothing was built")
    check_fresh(MARKET, market)
    reports = [build_report(ticker, market) for ticker in WATCHLIST]
    financials = get_financials()
    for r in reports:
        has_page = r["ticker"] in financials
        r["page"] = f'companies/{slug(r["ticker"])}.html' if has_page else None
    articles = load_articles()

    data = json.dumps({"built": datetime.now(timezone.utc).date().isoformat(), "reports": reports})
    data = data.replace("<", "\\u003c")  # stops text in the data acting as HTML

    write_page("index.html", f"{FIRM} | Stock research you can check",
               "Stock research in plain English: what a stock returned, and the risk it took.",
               load_page("home.html",
                         hero=hero_line(market),
                         market_now=f"{market.iloc[-1] / market.iloc[0] * 100:.0f}",
                         updated=long_date(market.index[-1]),
                         rows=company_rows(reports),
                         articles=article_list(articles)))
    write_page("research.html", f"Research | {FIRM}",
               "Reports on returns and risk, each compared with the S&P 500.",
               load_page("research.html", data=data,
                         comparison=comparison_rows(reports, financials)))
    for r in reports:
        if r["page"]:
            notes = (HERE / "notes" / f'{slug(r["ticker"])}.md').read_text(encoding="utf-8")
            write_page(r["page"], f'{r["name"]} | {FIRM}',
                       f'{r["name"]}: five years of sales, profit and cash, and what could go wrong.',
                       company_content(r, financials[r["ticker"]], to_html(notes)))
    write_page("method.html", f"How we work | {FIRM}",
               "How every number is calculated, and what it can't tell you.",
               load_page("method.html"))
    write_page("about.html", f"About | {FIRM}",
               "What Pearlline is, and what it is not.", load_page("about.html"))
    write_page("articles.html", f"Articles | {FIRM}", "The ideas behind our research, in plain English.",
               load_page("articles.html", articles=article_list(articles)))
    # GitHub shows this page for any wrong address, so its links need the full path
    write_page("404.html", f"Page not found | {FIRM}", "This page doesn't exist.",
               load_page("404.html"), root="/pearlline/")
    for a in articles:
        write_page(a["url"], f'{a["title"]} | {FIRM}', a["title"],
                   f'<article class="band text"><p class="sub">{long_date(a["date"])}</p>'
                   f'<h1>{escape(a["title"])}</h1>{a["body"]}</article>')

    for file in (HERE / "static").iterdir():
        shutil.copy(file, SITE / file.name)
    print(f"Website built: {len(reports)} reports, {len(articles)} articles")


if __name__ == "__main__":
    main()
