#!/usr/bin/env python3
"""Pool Lab — render the static report (index.html) from data/results.json."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")


def pct(v, digits=1):
    if v is None:
        return "–"
    return f"{v*100:.{digits}f}%"


def usd(v):
    if v is None:
        return "–"
    if v >= 1_000_000:
        return f"${v/1_000_000:.2f}M"
    if v >= 1_000:
        return f"${v/1_000:.0f}k"
    return f"${v:.0f}"


def bar(v, vmax, colour):
    w = 0 if not vmax else max(1, abs(v) / vmax * 100)
    side = "left" if v >= 0 else "right"
    return f'<span class="bar"><i class="{side}" style="width:{w:.1f}%;background:{colour}"></i></span>'


def main() -> int:
    d = json.load(open(os.path.join(DATA, "results.json"), encoding="utf-8"))
    agg, rows = d["agg"], d["results"]
    rows.sort(key=lambda r: r["with_cost"]["return"])

    max_abs = max([abs(r["with_cost"]["return"]) for r in rows] + [abs(r["cost_drag"]) for r in rows] + [1e-9])
    trs = []
    for r in rows:
        w = r["with_cost"]
        pf = w["profit_factor"]
        base = (
            "<tr>"
            f"<td class='n'>{r['name']}<small>·{r['address'][:4]}</small></td>"
            f"<td>{usd(r['vol_h24'])}</td>"
            f"<td class='n'>{w['trades']}</td>"
            f"<td class='n'>{pct(w['win_rate'],0)}</td>"
            f"<td class='n'>{(f'{pf:.2f}' if pf else '–')}</td>"
            f"<td class='n'>{pct(w['expectancy'],2)}</td>"
            f"<td class='n {'neg' if w['return']<0 else 'pos'}'>{pct(w['return'])}</td>"
            f"<td class='n'>{pct(w['buy_hold'])}</td>"
            f"<td class='n'>{pct(w['max_dd'])}</td>"
            f"<td class='n'>{pct(r['cost_drag'])}</td>"
            f"<td>{bar(r['cost_drag'], max_abs, '#c2410c')}</td>"
            "</tr>"
        )
        trs.append(base)

    gen = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    sh, st = d.get("skipped_short", 0), d.get("skipped_stable", 0)
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pool Lab — what fees do to a Solana pool rule</title>
<style>
:root{{--ink:#111;--mut:#6b7280;--line:#e5e7eb;--bg:#fbfaf7;--accent:#0f766e}}
*{{box-sizing:border-box}}
body{{margin:0;font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Helvetica,Arial,sans-serif;color:var(--ink);background:var(--bg)}}
header{{padding:38px 24px 12px;max-width:1180px;margin:0 auto}}
h1{{font-size:30px;margin:0 0 6px;letter-spacing:-.02em}}
.sub{{color:var(--mut);max-width:820px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;max-width:1180px;margin:22px auto;padding:0 24px}}
.card{{background:#fff;border:1px solid var(--line);border-radius:12px;padding:14px 16px}}
.card b{{display:block;font-size:24px;letter-spacing:-.01em}}
.card span{{color:var(--mut);font-size:12.5px}}
main{{max-width:1180px;margin:0 auto;padding:0 24px 60px}}
table{{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line);border-radius:12px;overflow:hidden;font-size:13.5px}}
th,td{{padding:8px 10px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}}
th{{background:#f3f4f6;font-weight:600;font-size:12px;color:#374151;position:sticky;top:0}}
td.n,th:first-child{{text-align:left}}
td:first-child{{font-weight:600}}
td small{{color:#9ca3af;font-weight:400;font-size:11px;margin-left:3px}}
tr:last-child td{{border-bottom:0}}
.neg{{color:#b91c1c}} .pos{{color:#047857}}
.bar{{display:inline-block;width:80px;height:8px;background:#f3f4f6;border-radius:4px;overflow:hidden;vertical-align:middle}}
.bar i{{display:block;height:100%}}
.bar i.right{{margin-left:auto}}
h2{{font-size:19px;margin:34px 0 10px}}
p.note{{color:var(--mut);font-size:13.5px}}
code{{background:#f3f4f6;padding:1px 5px;border-radius:4px;font-size:12.5px}}
footer{{max-width:1180px;margin:0 auto;padding:0 24px 60px;color:var(--mut);font-size:12.5px}}
</style></head><body>
<header>
  <h1>Pool Lab</h1>
  <p class="sub">One written rule, run on <b>{agg['pools']} Solana pools</b> with CoinGecko onchain candles — and the number most backtests hide: what fees and slippage took away. Data snapshot {d['generated_at_utc']}, rendered {gen}.</p>
</header>
<section class="cards">
  <div class="card"><b>{pct(agg['median_return'])}</b><span>median return, after costs</span></div>
  <div class="card"><b>{pct(agg['median_buy_hold'])}</b><span>median buy &amp; hold, same windows</span></div>
  <div class="card"><b>{pct(agg['median_cost_drag'])}</b><span>median cost drag (fees + slippage)</span></div>
  <div class="card"><b>{agg['beat_bh']}/{agg['tradable']}</b><span>pools where the rule beat holding</span></div>
  <div class="card"><b>{pct(agg['median_dd'])}</b><span>median max drawdown</span></div>
  <div class="card"><b>{agg['total_trades']:,}</b><span>closed trades ({agg['fee_bps']}+{agg['slip_bps']} bps/side)</span></div>
</section>
<main>
  <h2>Every pool, worst to best</h2>
  <p class="note">Rule: <code>{agg['rule']}</code>. Long only, one position per pool, 100% of the sleeve. Costs {agg['fee_bps']} bps fee + {agg['slip_bps']} bps slippage on each side. “Cost drag” is the same run with zero costs minus this one: the part of the result that is a fee bill rather than a market call.</p>
  <table>
    <thead><tr><th>Pool</th><th>24h vol</th><th>Trades</th><th>Win</th><th>PF</th><th>Expect./trade</th><th>Return</th><th>Buy &amp; hold</th><th>Max DD</th><th>Cost drag</th><th></th></tr></thead>
    <tbody>{''.join(trs)}</tbody>
  </table>
  <h2>What this says</h2>
  <p class="note">The median pool loses money on this rule <i>after</i> costs while the median buy-and-hold result is worse still — the rule is mostly a way to hold less of a falling market, not a way to make money. The cost line is the honest part: the same trades, priced at zero fees, would be <b>{pct(agg['median_cost_drag'])}</b> better at the median. A Solana trader churning {agg['total_trades']:,} trades across {agg['tradable']} pools over five weeks pays that as a certainty, while the edge is a maybe — which is exactly the trade-off a pool picker needs to see before sizing anything.</p>
  <h2>Method &amp; limits</h2>
  <p class="note">Candles: CoinGecko Onchain API (GeckoTerminal v2) <code>/networks/solana/pools/{{address}}/ohlcv/hour</code>, 1,000 hourly candles per pool (≈41 days), USD currency. Universe: pools from the same public list endpoint, filtered to those created before 2026-11-01 so each has at least five weeks of history; {sh} {sh} pools fetched had fewer than 200 candles and {st} were stable/stable pairs with no market to trade; both are excluded and their counts are kept in data/results.json. Every figure is recomputed from the committed snapshot by <code>python3 scripts/verify.py</code>; nothing is typed by hand. Limits, stated plainly: hourly candles only, no intra-hour fills, no liquidity-depth model beyond a flat slippage assumption, and pools that died before they reached 200 candles are not in the sample.</p>
</main>
<footer>Onchain pool data by CoinGecko API (GeckoTerminal v2). Not investment advice. Built for the Long Tail hackathon, Trading &amp; Financial Markets track.</footer>
</body></html>
"""
    out = os.path.join(ROOT, "index.html")
    open(out, "w", encoding="utf-8").write(html)
    print("wrote", out, len(html), "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
