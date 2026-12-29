"""Turn one company's numbers into a report page."""

from datetime import date
from html import escape

from financials import CIK


def billions(value):
    sign = "\u2212" if value < 0 else ""
    value = abs(value) / 1e9
    return f"{sign}${value:,.0f}bn" if value >= 10 else f"{sign}${value:.1f}bn"


def dollars(value):
    return f"${value:.2f}".replace("$-", "\u2212$")


def percent(value):
    return f"{value:.0%}".replace("-", "\u2212")


def month(text):
    return f"{date.fromisoformat(text):%b %Y}"


def measures(money, price):
    """The figures used to compare companies."""
    years, latest = money["years"], money["latest"]
    return {
        "growth": (years[-1]["revenue"] / years[0]["revenue"]) ** (1 / (len(years) - 1)) - 1,
        "margin": latest["operating"] / latest["revenue"],
        "cash_margin": latest["free_cash"] / latest["revenue"],
        "debt_years": latest["debt"] / latest["cash_in"],
        "pe": price / latest["eps"] if latest["eps"] > 0 else None,
        # Tax and interest normally make net profit smaller than operating profit
        "unusual_profit": latest["profit"] > latest["operating"],
    }


def bar_chart(title, years, key):
    """Five bars, one per year, with the value on each."""
    values = [y[key] for y in years]
    top, bottom = max(values + [0]), min(values + [0])
    scale = 120 / (top - bottom)
    zero = 30 + top * scale
    parts = []
    for i, (year, value) in enumerate(zip(years, values)):
        x = 6 + i * 60
        height = abs(value) * scale
        y = zero - height if value >= 0 else zero
        label_y = y - 6 if value >= 0 else y + height + 15
        parts.append(f'<rect x="{x}" y="{y:.1f}" width="48" height="{height:.1f}" rx="3"/>'
                     f'<text x="{x + 24}" y="{label_y:.1f}" class="value">{billions(value)[:-2].replace("$", "")}</text>'
                     f'<text x="{x + 24}" y="190">{date.fromisoformat(year["end"]).year}</text>')
    return (f'<figure><figcaption>{title}, $bn</figcaption>'
            f'<svg class="bars" viewBox="0 0 300 196" role="img" aria-label="{title} by year, also in the table below">'
            f'{"".join(parts)}<line x1="0" x2="300" y1="{zero:.1f}" y2="{zero:.1f}"/></svg></figure>')


def summary(years, m):
    """One sentence on what the numbers show. It is worked out again on every update."""
    first, last = years[0], years[-1]
    change = last["revenue"] / first["revenue"]
    sales = f"Sales grew to {change:.1f} times their size" if change >= 2 else f"Sales grew {percent(change - 1)}"
    if change < 1:
        sales = f"Sales fell {percent(1 - change)}"
    before = first["operating"] / first["revenue"]
    now = last["operating"] / last["revenue"]
    if now - before > 0.02:
        margin = "and it keeps more of each sale as profit"
    elif now - before < -0.02:
        margin = "but it keeps less of each sale as profit"
    else:
        margin = "and it keeps about the same share of each sale as profit"
    if change < 1:
        margin = margin.replace("but", "and")
    return f"{sales} in {len(years) - 1} years, {margin}"


def warnings(latest, m):
    """Things a reader should know before trusting the figures above."""
    texts = []
    if m["unusual_profit"]:
        texts.append(f'<strong>Be careful with price to earnings here.</strong> Net profit ({billions(latest["profit"])}) '
                     f'is higher than operating profit ({billions(latest["operating"])}). That usually means gains from '
                     "outside the main business, such as investments, which may not repeat. Without them, the stock "
                     "would look more expensive.")
    if latest["free_cash"] < 0:
        texts.append("<strong>Free cash flow is negative.</strong> The company spent more on buildings and equipment "
                     "than the cash its business made.")
    if latest["debt"] > 1.5 * latest["debt_before"] and m["debt_years"] > 0.5:
        texts.append(f'<strong>Debt is rising quickly.</strong> Long-term debt went from {billions(latest["debt_before"])} '
                     f'to {billions(latest["debt"])} in one year.')
    return "".join(f'<p class="note">{t}</p>' for t in texts)


def company_content(report, money, notes):
    years, latest = money["years"], money["latest"]
    m = measures(money, report["price"])
    ticker = report["ticker"]
    figures = [
        ("Sales", billions(latest["revenue"]), "last 12 months"),
        ("Operating margin", percent(m["margin"]), "profit from each sale, before interest and tax"),
        ("Free cash flow", billions(latest["free_cash"]), "cash left after spending on equipment and buildings"),
        ("Long-term debt", billions(latest["debt"]),
         f'{billions(latest["debt_before"])} a year earlier. Equal to {m["debt_years"]:.1f} years of cash from the business'),
        ("Price to earnings", f'{m["pe"]:.0f}' if m["pe"] else "n/a", "years of current profit to equal the price"),
    ]
    boxes = "".join(f'<div><dt>{a}</dt><dd class="big">{b}</dd><dd class="small">{c}</dd></div>'
                    for a, b, c in figures)
    charts = (bar_chart("Sales", years, "revenue") + bar_chart("Net profit", years, "profit")
              + bar_chart("Free cash flow", years, "free_cash"))
    rows = "".join(
        f'<tr><th scope="row">{month(y["end"])}</th><td>{billions(y["revenue"])}</td>'
        f'<td>{percent(y["operating"] / y["revenue"])}</td><td>{billions(y["profit"])}</td>'
        f'<td>{billions(y["free_cash"])}</td><td>{dollars(y["eps"])}</td></tr>' for y in years)
    link = f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&amp;CIK={CIK[ticker]}&amp;type=10-K"
    return f"""<section class="band">
  <p class="sub"><a href="{{{{root}}}}research.html">Research</a></p>
  <h1>{escape(report["name"])}</h1>
  <p class="lead">{summary(years, m)}.</p>
  <dl>{boxes}</dl>
  {warnings(latest, m)}
  <p class="sub">Figures for the 12 months to {month(latest["end"])}. <a href="{{{{root}}}}research.html#{ticker.lower()}">See the price chart and risk</a>.</p>
</section>
<section class="band panel">
  <h2>Five years of the business</h2>
  <div class="charts">{charts}</div>
  <div class="scroll"><table>
    <thead><tr><th scope="col">Year ending</th><th scope="col">Sales</th><th scope="col">Operating margin</th><th scope="col">Net profit</th><th scope="col">Free cash flow</th><th scope="col">Profit per share</th></tr></thead>
    <tbody>{rows}</tbody>
  </table></div>
  <p class="sub">Source: annual reports filed with the US SEC. <a href="{link}">Read the original filings</a>.</p>
</section>
<article class="band text">{notes}</article>"""


def comparison_rows(reports, financials):
    rows = []
    for r in reports:
        if r["ticker"] in financials:
            m = measures(financials[r["ticker"]], r["price"])
            pe = f'{m["pe"]:.0f}' if m["pe"] else "n/a"
            if m["unusual_profit"]:
                pe += "*"
            rows.append(f'<tr><th scope="row"><a href="{r["page"]}">{escape(r["name"])}</a></th>'
                        f'<td>{percent(m["growth"])}</td><td>{percent(m["margin"])}</td>'
                        f'<td>{percent(m["cash_margin"])}</td><td>{m["debt_years"]:.1f} years</td><td>{pe}</td></tr>')
    return "\n".join(rows)
