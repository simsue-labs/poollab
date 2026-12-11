#!/usr/bin/env python3
"""Pool Lab — fetch hourly OHLCV for the sampled pools (cached).

CoinGecko Onchain API: /networks/solana/pools/{address}/ohlcv/hour
  aggregate=1 (1 hour candles), limit=1000 (≈41 days), currency=usd
Public tier allows page 1-10 and ~30 requests/min, so calls are spaced and cached:
a pool already in data/ohlcv/ is never fetched twice.
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_universe as fu  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CACHE = os.path.join(ROOT, "data", "ohlcv")


def ohlcv(address: str) -> list[list[float]]:
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, f"{address}.json")
    if os.path.exists(path):
        try:
            return json.load(open(path, encoding="utf-8"))["ohlcv"]
        except Exception:  # noqa: BLE001
            pass
    d = fu.get(
        f"/networks/solana/pools/{address}/ohlcv/hour",
        {"aggregate": 1, "limit": 1000, "currency": "usd"},
    )
    rows = ((d.get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
    rows = sorted(rows)  # oldest first
    json.dump({"address": address, "ohlcv": rows}, open(path, "w", encoding="utf-8"))
    return rows


def main() -> int:
    fu.load_env()
    uni = json.load(open(os.path.join(ROOT, "data", "universe.json"), encoding="utf-8"))
    cutoff = "2026-11-01"  # only pools with at least five weeks of hourly history
    today = [r for r in uni["today"] if (r.get("created_at") or "") < cutoff]
    window = [r for r in uni["window"] if (r.get("created_at") or "") < cutoff]
    seen: set[str] = set()
    jobs = []
    for row in today + window:
        if row["address"] in seen:
            continue
        seen.add(row["address"])
        jobs.append(row)
    print(f"fetching {len(jobs)} pools", file=sys.stderr)
    ok = 0
    for row in jobs:
        try:
            rows = ohlcv(row["address"])
            ok += 1 if len(rows) >= 200 else 0
            print(f"  {row['name'][:28]:30s} {len(rows):5d} candles", file=sys.stderr)
        except Exception as e:  # noqa: BLE001
            print(f"  {row['name'][:28]:30s} FAIL {str(e)[:90]}", file=sys.stderr)
    print(f"usable pools (>=200 candles): {ok}/{len(jobs)}")
    json.dump({"usable": ok, "requested": len(jobs)}, open(os.path.join(ROOT, "data", "fetch_report.json"), "w"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
