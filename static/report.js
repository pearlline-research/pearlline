{
const {built, reports} = JSON.parse(document.getElementById('data').textContent);
const $ = id => document.getElementById(id);
const NS = 'http://www.w3.org/2000/svg';

// ----- Small helpers -----
const sign = v => v === null ? 'n/a' : (v < 0 ? '\u2212' : '+') + Math.abs(v * 100).toFixed(1) + '%';
const size = v => (v * 100).toFixed(1) + '%';
const slug = r => r.ticker.toLowerCase().replace(/[^a-z0-9]+/g, '-');
const longDate = d => d.toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC'});
const dayOf = (r, i) => new Date(Date.parse(r.start + 'T00:00:00Z') + r.days[i] * 864e5);
function add(parent, tag, text, cls) {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (cls) e.className = cls;
  parent.append(e);
  return e;
}
function shape(parent, tag, attrs, text) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (text !== undefined) e.textContent = text;
  parent.append(e);
  return e;
}
function falls(line) {
  let high = 0;
  return line.map(v => { high = Math.max(high, v); return (v / high - 1) * 100; });
}

// ----- Charts -----
let current = reports[0], picked = null;
const charts = [
  {svg: $('growth'), read: $('growth-read'), lines: r => [r.stock_line, r.market_line], show: v => v.toFixed(0)},
  {svg: $('fall'), read: $('fall-read'), lines: r => [falls(r.stock_line), falls(r.market_line)], show: v => (v <= -0.5 ? '\u2212' : '') + Math.abs(v).toFixed(0) + '%'},
];
const L = 44, R = 10, T = 10, B = 26;

function draw(c) {
  const r = current, lines = c.lines(r), svg = c.svg;
  const w = svg.clientWidth, h = svg.clientHeight;
  if (!w) return;
  svg.replaceChildren();
  svg.setAttribute('viewBox', `0 0 ${w} ${h}`);
  const all = lines.flat(), low = Math.min(...all), high = Math.max(...all);
  const rough = (high - low) / 4 || 1, ten = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map(m => m * ten).find(s => s >= rough);
  const min = Math.floor(low / step) * step, max = Math.ceil(high / step) * step || (low < 0 ? 0 : step);
  const last = r.days.at(-1);
  const x = i => L + r.days[i] / last * (w - L - R);
  const y = v => T + (max - v) / (max - min) * (h - T - B);
  for (let n = 0; n <= Math.round((max - min) / step); n++) {
    const v = min + n * step;
    shape(svg, 'line', {x1: L, x2: w - R, y1: y(v), y2: y(v), stroke: 'var(--rule)'});
    shape(svg, 'text', {x: L - 8, y: y(v) + 4, 'text-anchor': 'end'}, c.show(v));
  }
  const first = dayOf(r, 0), end = dayOf(r, r.days.length - 1);
  for (let yr = first.getUTCFullYear() + 1; yr <= end.getUTCFullYear(); yr++) {
    const at = L + (Date.UTC(yr, 0, 1) - first) / 864e5 / last * (w - L - R);
    if (at < w - 24) shape(svg, 'text', {x: at, y: h - 6, 'text-anchor': 'middle'}, yr);
  }
  ['var(--market)', 'var(--stock)'].forEach((color, n) => {
    const line = lines[1 - n];
    shape(svg, 'path', {d: 'M' + line.map((v, i) => x(i).toFixed(1) + ',' + y(v).toFixed(1)).join('L'), fill: 'none', stroke: color, 'stroke-width': 2, 'stroke-linejoin': 'round'});
  });
  c.cross = shape(svg, 'line', {y1: T, y2: h - B, stroke: 'var(--ink)', visibility: 'hidden'});
  c.x = x;
  c.values = lines;
}

function readout() {
  const i = picked ?? current.days.length - 1;
  for (const c of charts) {
    if (!c.values) continue;
    c.cross.setAttribute('visibility', picked === null ? 'hidden' : 'visible');
    c.cross.setAttribute('x1', c.x(i));
    c.cross.setAttribute('x2', c.x(i));
    c.read.replaceChildren();
    [[current.ticker, '--stock'], ['S&P 500', '--market']].forEach(([label, color], n) => {
      const s = add(c.read, 'span');
      add(s, 'i').style.background = `var(${color})`;
      add(s, 'strong', c.show(c.values[n][i]));
      s.append(' ' + label);
    });
    add(c.read, 'span', longDate(dayOf(current, i))).style.color = 'var(--soft)';
  }
}

function redraw() { charts.forEach(draw); readout(); }

for (const c of charts) {
  const pick = e => {
    const box = c.svg.getBoundingClientRect(), days = current.days;
    const day = (e.clientX - box.left - L) / (box.width - L - R) * days.at(-1);
    let i = days.findIndex(d => d >= day);
    if (i < 0) i = days.length - 1;
    if (i > 0 && day - days[i - 1] < days[i] - day) i--;
    picked = i;
    readout();
  };
  c.svg.addEventListener('pointermove', pick);
  c.svg.addEventListener('pointerdown', pick);
  c.svg.addEventListener('pointerleave', () => { picked = null; readout(); });
  c.svg.addEventListener('blur', () => { picked = null; readout(); });
  c.svg.addEventListener('keydown', e => {
    const move = {ArrowLeft: -5, ArrowRight: 5}[e.key];
    if (!move) return;
    e.preventDefault();
    const end = current.days.length - 1;
    picked = Math.max(0, Math.min(end, (picked ?? end) + move));
    readout();
  });
}

// ----- One company -----
function show(r) {
  current = r;
  picked = null;
  $('name').textContent = r.name;
  $('price').textContent = `${r.price.toLocaleString('en-GB', {minimumFractionDigits: 2, maximumFractionDigits: 2})} ${r.currency} on ${longDate(dayOf(r, r.days.length - 1))}`;
  $('more').replaceChildren();
  if (r.page) add($('more'), 'a', 'Read the full company report').href = r.page;
  else $('more').textContent = 'Price report only. We add business figures when we can take them from official filings.';
  const s = r.stock_line.at(-1), m = r.market_line.at(-1);
  const growth = s > m ? 'grew more than' : 'grew less than';
  const risk = r.stock.volatility > r.market.volatility ? 'jumped around more' : 'jumped around less';
  const joined = (s > m) === (r.stock.volatility > r.market.volatility) ? 'but' : 'and';
  $('summary').textContent = s < 100
    ? `${r.ticker} lost money over this period, and its price ${risk} than the S&P 500`
    : `${r.ticker} ${growth} the S&P 500, ${joined} its price ${risk}`;
  $('figures').replaceChildren();
  for (const [label, key, format] of [['Return, 1 year', 'year1', sign], ['Return, 3 years', 'year3', sign], ['Return per year', 'per_year', sign], ['Worst fall', 'worst', sign], ['Volatility', 'volatility', size]]) {
    const box = add($('figures'), 'div');
    add(box, 'dt', label);
    add(box, 'dd', format(r.stock[key]), 'big');
    add(box, 'dd', 'S&P 500: ' + format(r.market[key]), 'small');
  }
  [...$('tabs').children].forEach((b, i) => b.setAttribute('aria-pressed', reports[i] === r));
  redraw();
}

// ----- Whole page -----
const winners = reports.filter(r => r.stock_line.at(-1) > r.market_line.at(-1)).length;
const spans = new Set(reports.map(r => Math.round(r.days.at(-1) / 365.25)));
const period = spans.size === 1 && !spans.has(0) && !spans.has(1) ? ` over ${[...spans][0]} years` : '';
$('headline').textContent = `${winners} of ${reports.length} companies beat the S&P 500${period}`;
$('built').textContent = longDate(new Date(built + 'T00:00:00Z'));
for (const r of reports) {
  add($('tabs'), 'button', r.ticker).addEventListener('click', () => {
    history.replaceState(null, '', '#' + slug(r));
    show(r);
  });
  const row = add($('rows'), 'tr');
  add(row, 'th', r.name).scope = 'row';
  for (const v of [sign(r.stock.year1), sign(r.stock.year3), sign(r.stock.per_year), sign(r.stock.worst), size(r.stock.volatility)]) add(row, 'td', v);
}
const fromHash = () => show(reports.find(r => '#' + slug(r) === location.hash) || reports[0]);
addEventListener('hashchange', fromHash);
fromHash();
const watcher = new ResizeObserver(redraw);
watcher.observe($('growth'));
}
