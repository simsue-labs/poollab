#!/usr/bin/env python3
"""Pool Lab — backtest engine.

The rule is deliberately dumb and fully specified, because the point of the tool is not
a magic strategy: it is that a Solana LP/trader can see, for a rule they wrote down,
what the fees and the dead pools did to it.

Rule (long only, one hourly candle per step)
    enter  when EMA12 > EMA48  and  close/close[-6] - 1 > 0
    exit   when EMA12 < EMA48
    costs  fee_bps + slip_bps on every side (default 25 + 30 bps)

Every metric is computed on the realised equity curve with those costs included, and
the same run is repeated with zero costs so the cost drag is visible.
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")

FEE_BPS = 25
SLIP_BPS = 30
FAST, SLOW, MOM = 12, 48, 6
MIN_CANDLES = 200
STABLE = {"USDT", "USDC", "PYUSD", "DAI", "USDS", "FDUSD", "USDG", "USD1", "USDE", "USDF",
           "EURC", "CASH", "EUR", "USD", "RLUSD", "USDY", "AUSD", "USDR"}


def is_stable_pair(name: str) -> bool:
    """A stablecoin/stablecoin pool has no market to trade; its 'returns' are peg noise."""
    parts = [p.strip().split()[0].upper() if p.strip() else "" for p in (name or "").split("/")]
    return len(parts) == 2 and all(p in STABLE for p in parts)


def ema(vals: list[float], n: int) -> list[float]:
    k = 2 / (n + 1)
    out = [vals[0]]
    for v in vals[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def backtest(rows: list[list[float]], cost_bps: float) -> dict:
    closes = [r[4] for r in rows]
    ts = [r[0] for r in rows]
    ef, es = ema(closes, FAST), ema(closes, SLOW)
    cost = cost_bps / 10_000.0

    equity, curve, trades = 1.0, [], []
    in_pos, entry_px, entry_i = False, 0.0, 0
    peak, maxdd = 1.0, 0.0
    for i in range(SLOW, len(closes)):
        px = closes[i]
        if not in_pos:
            mom_ok = i >= MOM and closes[i - MOM] > 0 and px / closes[i - MOM] - 1 > 0
            if ef[i] > es[i] and mom_ok:
                in_pos, entry_px, entry_i = True, px * (1 + cost), i
        else:
            if ef[i] < es[i]:
                exit_px = px * (1 - cost)
                ret = exit_px / entry_px - 1
                trades.append(
                    {"entry_ts": ts[entry_i], "exit_ts": ts[i], "entry": entry_px,
                     "exit": exit_px, "ret": ret, "hours": i - entry_i}
                )
                equity *= 1 + ret
                in_pos = False
        mark = equity * (px / entry_px) if in_pos else equity
        peak = max(peak, mark)
        maxdd = max(maxdd, 1 - mark / peak)
        curve.append([ts[i], round(mark, 6)])
    if in_pos:  # mark-to-market the open position, do not count it as a closed trade
        open_ret = closes[-1] * (1 - cost) / entry_px - 1
        equity *= 1 + open_ret
    closed = [t["ret"] for t in trades]
    wins = [r for r in closed if r > 0]
    losses = [r for r in closed if r <= 0]
    gross_win = sum(wins)
    gross_loss = -sum(losses)
    bh = closes[-1] / closes[0] - 1
    return {
        "return": equity - 1,
        "buy_hold": bh,
        "trades": len(trades),
        "win_rate": (len(wins) / len(closed)) if closed else None,
        "avg_win": (sum(wins) / len(wins)) if wins else 0.0,
        "avg_loss": (sum(losses) / len(losses)) if losses else 0.0,
        "profit_factor": (gross_win / gross_loss) if gross_loss > 0 else None,
        "expectancy": (sum(closed) / len(closed)) if closed else None,
        "max_dd": maxdd,
        "exposure": (sum(t["hours"] for t in trades) / max(1, len(closes) - SLOW)),
        "closed": len(closed),
        "worst_trade": min(closed) if closed else None,
        "curve": curve,
    }


def main() -> int:
    uni = json.load(open(os.path.join(DATA, "universe.json"), encoding="utf-8"))
    meta = {p["address"]: p for p in uni["today"] + uni["window"]}
    results = []
    skipped_short = 0
    skipped_stable = 0
    for name in sorted(os.listdir(os.path.join(DATA, "ohlcv"))):
        if not name.endswith(".json"):
            continue
        blk = json.load(open(os.path.join(DATA, "ohlcv", name), encoding="utf-8"))
        rows = blk["ohlcv"]
        if len(rows) < MIN_CANDLES:
            skipped_short += 1
            continue
        addr = blk["address"]
        nm = (meta.get(addr) or {}).get("name") or ""
        if is_stable_pair(nm):
            skipped_stable += 1
            continue
        with_cost = backtest(rows, FEE_BPS + SLIP_BPS)
        no_cost = backtest(rows, 0)
        p = meta.get(addr, {})
        results.append({
            "address": addr,
            "name": p.get("name", name[:-5]),
            "created_at": p.get("created_at"),
            "vol_h24": p.get("vol_h24"),
            "reserve_usd": p.get("reserve_usd"),
            "candles": len(rows),
            "first_ts": rows[0][0],
            "last_ts": rows[-1][0],
            "with_cost": {k: v for k, v in with_cost.items() if k != "curve"},
            "no_cost": {k: v for k, v in no_cost.items() if k != "curve"},
            "cost_drag": no_cost["return"] - with_cost["return"],
            "curve": with_cost["curve"][-400:],
        })

    tradable = [r for r in results if (r["with_cost"]["trades"] or 0) >= 3]
    agg = {
        "pools": len(results), "tradable": len(tradable),
        "median_return": _median([r["with_cost"]["return"] for r in tradable]),
        "median_buy_hold": _median([r["with_cost"]["buy_hold"] for r in tradable]),
        "beat_bh": sum(1 for r in tradable if r["with_cost"]["return"] > r["with_cost"]["buy_hold"]),
        "profitable": sum(1 for r in tradable if r["with_cost"]["return"] > 0),
        "median_dd": _median([r["with_cost"]["max_dd"] for r in tradable]),
        "median_cost_drag": _median([r["cost_drag"] for r in tradable]),
        "total_trades": sum(r["with_cost"]["trades"] for r in tradable),
        "fee_bps": FEE_BPS, "slip_bps": SLIP_BPS,
        "rule": f"long when EMA{FAST}>EMA{SLOW} and {MOM}h momentum>0; exit when EMA{FAST}<EMA{SLOW}",
    }
    out = {"generated_at_utc": uni["fetched_at_utc"], "agg": agg, "skipped_short": skipped_short,
           "skipped_stable": skipped_stable, "results": results}
    json.dump(out, open(os.path.join(DATA, "results.json"), "w", encoding="utf-8"), indent=1)
    print(json.dumps(agg, indent=1, default=float))
    print(f"pools in file: {len(results)} (short: {skipped_short}, stable/stable: {skipped_stable})")
    return 0


def _median(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


if __name__ == "__main__":
    raise SystemExit(main())
