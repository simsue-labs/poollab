# Pool Lab

**Live report → https://simsue-labs.github.io/poollab/**

One written trading rule, run across **30 Solana liquidity pools** on CoinGecko onchain
candles — with the number most backtests leave out: what fees and slippage took.

![Pool Lab report — cards and the rule in force](docs/screenshot.png)

![Every pool, worst to best, with the cost-drag column](docs/screenshot-table.png)

The 30-second walkthrough: [YouTube — 31s](https://youtu.be/Jj2FBNX6weU) · same file in the repo: [docs/poollab-demo.mp4](docs/poollab-demo.mp4)

## What it answers

A Solana trader picking a pool sees today's leaderboard: pools with volume, pools with
life. They do not see what a rule would have paid after the DEX took its cut, or how the
same rule behaved on the pools that stopped trading. Pool Lab is one page that says, for a
rule stated in full:

- **return after costs** per pool, next to buy-and-hold over the same window;
- **cost drag** — the same trades priced at zero fees minus the real run, i.e. how much of
  the result is a fee bill rather than a market call;
- **risk**: max drawdown, worst trade, profit factor, expectancy per trade, exposure;
- the verdict in one line: how many pools the rule beat holding, and by how much.

The rule is deliberately dumb — long when `EMA12 > EMA48` and 6-hour momentum is positive,
flat when `EMA12 < EMA48`, one position, 25 bps fee + 30 bps slippage per side — because the
tool's job is to make a rule *auditable*, not to sell a strategy.

## Snapshot result (2026-12-11)

| metric | value |
|---|---|
| pools in sample (≥200 hourly candles, stable/stable pairs excluded) | 30 |
| closed trades | 319 |
| median return, after costs | **−20.9%** |
| median buy & hold, same windows | −39.1% |
| **median cost drag** | **+9.5 pp** |
| pools where the rule beat holding | 22 / 30 |
| median max drawdown | 23.6% |

Read plainly: this rule mostly means *holding less of a falling market*, and the fee bill is
a certainty while the edge is not. That is the trade-off a pool picker should see before
sizing anything — and the reason a backtest without the cost line is worse than no backtest.

## How CoinGecko API is used

Every number comes from the **CoinGecko onchain API (GeckoTerminal v2)**, attributed
wherever shown:

| endpoint | what it supplies |
|---|---|
| `GET /networks/solana/pools?page=…&sort=h24_volume_usd_desc` | pool universe, 24h volume, reserve, creation time |
| `GET /networks/solana/pools/{address}/ohlcv/hour?aggregate=1&limit=1000` | 1,000 hourly candles per pool (≈41 days) |

`scripts/fetch_universe.py` and `scripts/fetch_ohlcv.py` are the only code that touches the
network; responses are cached under `data/` so a reviewer can re-render offline. A Pro key is
supported through `.env` (`COINGECKO_API_KEY` + `POOLLAB_TIER=pro`); the committed snapshot
was fetched on the public onchain tier, which is rate-limited to 30 requests/minute, so both
fetchers space their calls and back off on HTTP 429.

## How Solana is used

The sample is Solana **onchain** data: each row is a live Solana pool (Raydium, Orca, Meteora
and friends) keyed by its on-chain pool address, priced in USD, and the costs modelled are the
ones a Solana DEX charges. The universe is read with `network=solana`, so no other chain's
candles enter the file.

## Run it

```bash
git clone https://github.com/simsue-labs/poollab && cd poollab
python3 scripts/fetch_universe.py     # pool universes → data/universe.json
python3 scripts/fetch_ohlcv.py         # hourly candles   → data/ohlcv/*.json
python3 scripts/backtest.py            # metrics          → data/results.json
python3 scripts/render.py              # report           → index.html
python3 scripts/verify.py              # re-checks every published number (must PASS)
```

No dependencies beyond the Python 3 standard library. `.env.example` shows the optional keys.

## What was built from 1 December onwards

This is a new project built for the Long Tail hackathon (1–15 December 2026): the fetchers,
the engine, the renderer, the verifier and every number in the report were written in that
window. It does not reuse code from any earlier submission.

## Limits, stated plainly

Hourly candles only; no intra-hour fills; slippage is a flat assumption rather than a depth
model; pools that died before reaching 200 candles are not in the sample (19 fetched pools
were excluded for that reason and the count is kept in `data/results.json`). Pools are
sampled from the public onchain list, so the sample is a volume-ranked slice, not the whole
Solana pool population.

Not investment advice.

## License

MIT.
