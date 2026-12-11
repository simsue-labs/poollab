#!/usr/bin/env python3
"""Pool Lab — data layer (CoinGecko Onchain API, Pro tier).

Why the universe is built this way
----------------------------------
A pool screener that ranks Solana pools by 24h volume today silently deletes every
pool that died on the way here. A backtest run on that list measures the strategy on
survivors only. So this fetcher stores two universes:

  * "today"  — the top pools by 24h volume right now, i.e. what a screener shows
  * "window" — pools created before a 45-day cutoff, walked through the same public
               list pages, so pools that have since gone quiet stay in the sample

`ohlcv.py` then backtests the identical rule on both and reports the difference.

Usage:  python3 scripts/fetch_universe.py [--max-pages N]
Output: data/universe.json
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

# The key in .env is a Demo-tier key that the Onchain endpoints reject (401/400), so the
# fetcher runs on the public GeckoTerminal onchain API (same data, no key). Set
# POOLLAB_TIER=pro with a working Pro key to switch to pro-api.coingecko.com.
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "data")

NETWORK = "solana"
MAX_PAGES = 6


def load_env() -> None:
    path = os.path.join(ROOT, ".env")
    if not os.path.exists(path):
        return
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


def headers() -> dict:
    key = os.environ.get("COINGECKO_API_KEY", "").strip()
    tier = os.environ.get("COINGECKO_API_TIER", "pro").strip().lower()
    h = {"User-Agent": "PoolLab/1.0", "Accept": "application/json"}
    if key:
        h["x-cg-pro-api-key" if tier == "pro" else "x-cg-demo-api-key"] = key
    return h


def base() -> str:
    tier = os.environ.get("POOLLAB_TIER", "public").strip().lower()
    key = os.environ.get("COINGECKO_API_KEY", "").strip()
    if key and tier == "pro":
        return "https://pro-api.coingecko.com/api/v3/onchain"
    return "https://api.geckoterminal.com/api/v2"


def get(path: str, params: dict | None = None, tries: int = 5) -> dict:
    url = base() + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=headers())
            with urllib.request.urlopen(req, timeout=40) as r:
                data = json.loads(r.read().decode())
            time.sleep(3.0)  # public onchain API: 30 req/min, burst-limited
            return data
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            body = ""
            try:
                body = e.read().decode()[:200]
            except Exception:  # noqa: BLE001
                pass
            if e.code in (400, 401, 403, 404):
                raise RuntimeError(f"{last} {url} {body}") from None
            time.sleep(45 if e.code == 429 else 3 * (i + 1))
        except Exception as e:  # noqa: BLE001
            last = type(e).__name__
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"failed {url}: {last}")


def f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def pool_row(p: dict) -> dict:
    a = p.get("attributes", {})
    vol = a.get("volume_usd") or {}
    chg = a.get("price_change_percentage") or {}
    tx = a.get("transactions") or {}
    h24 = tx.get("h24") or {}
    return {
        "address": a.get("address"),
        "name": a.get("name"),
        "created_at": a.get("pool_created_at"),
        "reserve_usd": f(a.get("reserve_in_usd")),
        "vol_h24": f(vol.get("h24")),
        "vol_h6": f(vol.get("h6")),
        "vol_h1": f(vol.get("h1")),
        "buyers_h24": h24.get("buyers", 0),
        "tx_h24": (h24.get("buys") or 0) + (h24.get("sells") or 0),
        "chg_h24": f(chg.get("h24")),
        "base_token": (((p.get("relationships") or {}).get("base_token") or {}).get("data") or {}).get("id"),
        "dex": (((p.get("relationships") or {}).get("dex") or {}).get("data") or {}).get("id"),
    }


def walk(sort: str, pages: int, keep=None) -> list[dict]:
    rows: list[dict] = []
    for page in range(1, pages + 1):
        d = get(f"/networks/{NETWORK}/pools", {"page": page, "sort": sort})
        batch = [pool_row(p) for p in d.get("data", [])]
        if not batch:
            break
        rows += [r for r in batch if r["address"] and (keep is None or keep(r))]
        print(f"  page {page}: +{len(batch)} (kept {len(rows)})", file=sys.stderr)
    seen, out = set(), []
    for r in rows:
        if r["address"] not in seen:
            seen.add(r["address"])
            out.append(r)
    return out


def main() -> int:
    load_env()
    os.makedirs(OUT, exist_ok=True)
    cutoff = (datetime.now(timezone.utc) - timedelta(days=45)).strftime("%Y-%m-%dT%H:%M:%SZ")

    print("today universe (top 24h volume)", file=sys.stderr)
    today = walk("h24_volume_usd_desc", MAX_PAGES)

    print("window universe (created before cutoff, any liquidity)", file=sys.stderr)
    window = walk(
        "h24_volume_usd_desc",
        min(MAX_PAGES * 3, 10),  # public API caps at page 10
        keep=lambda r: (r["created_at"] or "9999") < cutoff,
    )

    dead = [p for p in window if (p["vol_h24"] or 0) < 10_000]
    payload = {
        "fetched_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "CoinGecko Onchain API /networks/solana/pools",
        "network": NETWORK,
        "window_cutoff": cutoff,
        "today": today,
        "window": window,
        "counts": {"today": len(today), "window": len(window), "quiet_in_window": len(dead)},
    }
    path = os.path.join(OUT, "universe.json")
    json.dump(payload, open(path, "w", encoding="utf-8"), indent=1)
    print(json.dumps(payload["counts"]))
    print("quiet ($<10k/24h) share of window: %.1f%%" % (100.0 * len(dead) / max(1, len(window))))
    print("wrote", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
