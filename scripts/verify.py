#!/usr/bin/env python3
"""Pool Lab — recompute every published number from the committed snapshot.

A reviewer should not have to trust the HTML: this script re-runs the engine over
data/ohlcv/ and compares the aggregate figures with what index.html was built from.
Exit 0 = the page tells the truth about the snapshot; exit 1 = it does not.
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
sys.path.insert(0, HERE)
import backtest as bt  # noqa: E402


def recompute() -> dict:
    uni = json.load(open(os.path.join(DATA, "universe.json"), encoding="utf-8"))
    meta = {p["address"]: p for p in uni["today"] + uni["window"]}
    results = []
    for name in sorted(os.listdir(os.path.join(DATA, "ohlcv"))):
        if not name.endswith(".json"):
            continue
        blk = json.load(open(os.path.join(DATA, "ohlcv", name), encoding="utf-8"))
        if len(blk["ohlcv"]) < bt.MIN_CANDLES:
            continue
        nm = (meta.get(blk["address"]) or {}).get("name") or ""
        if bt.is_stable_pair(nm):
            continue
        res = bt.backtest(blk["ohlcv"], bt.FEE_BPS + bt.SLIP_BPS)
        results.append(res)
    tradable = [r for r in results if (r["trades"] or 0) >= 3]
    return {
        "tradable": len(tradable),
        "median_return": bt._median([r["return"] for r in tradable]),
        "median_buy_hold": bt._median([r["buy_hold"] for r in tradable]),
        "median_dd": bt._median([r["max_dd"] for r in tradable]),
        "total_trades": sum(r["trades"] for r in tradable),
        "beat_bh": sum(1 for r in tradable if r["return"] > r["buy_hold"]),
    }


def main() -> int:
    have = json.load(open(os.path.join(DATA, "results.json"), encoding="utf-8"))["agg"]
    got = recompute()
    keys = ["tradable", "median_return", "median_buy_hold", "median_dd", "total_trades", "beat_bh"]
    bad = []
    for k in keys:
        a, b = have.get(k), got.get(k)
        if isinstance(a, float) and isinstance(b, float):
            ok = abs(a - b) < 1e-9
        else:
            ok = a == b
        print(f"{k:18s} page={a} recomputed={b} {'OK' if ok else 'MISMATCH'}")
        if not ok:
            bad.append(k)
    print("\nPASS" if not bad else f"\nFAIL: {bad}")
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
