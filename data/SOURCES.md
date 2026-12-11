# Data sources and provenance

## Raw API payloads

All files below are stored in `data/raw/`.

| File | Provider | Endpoint | Records | Role in pipeline |
| --- | --- | --- | ---: | --- |
| `cg_markets_solana.json` | CoinGecko | `/coins/markets?category=solana-ecosystem` | 100 | Solana ecosystem market data for narrative aggregation and rotation scoring. |
| `cg_categories.json` | CoinGecko | `/coins/categories` | 785 | Category context for narrative classification and comparison. |
| `cg_global.json` | CoinGecko | `/global` | 1 | Global market context for the rotation computation. |
| `gt_trending_p1.json` | GeckoTerminal | `/networks/solana/trending_pools?page=1` | 20 | Trending Solana pools for onchain activity signals and coverage. |
| `gt_trending_p2.json` | GeckoTerminal | `/networks/solana/trending_pools?page=2` | 20 | Additional trending Solana pools for onchain activity signals and coverage. |
| `gt_trending_p3.json` | GeckoTerminal | `/networks/solana/trending_pools?page=3` | 20 | Additional trending Solana pools for onchain activity signals and coverage. |
| `gt_new_p1.json` | GeckoTerminal | `/networks/solana/new_pools?page=1` | 20 | New Solana pools for emerging narrative signals and coverage. |
| `gt_new_p2.json` | GeckoTerminal | `/networks/solana/new_pools?page=2` | 20 | Additional new Solana pools for emerging narrative signals and coverage. |
| `gt_new_p3.json` | GeckoTerminal | `/networks/solana/new_pools?page=3` | 20 | Additional new Solana pools for emerging narrative signals and coverage. |

Raw files are refreshed on each live run by `save_raw`. The sealed snapshot's citations record exact fetch timestamps and attempt counts. Offline replay reads these saved files without network access and reproduces the report.

## Snapshots and derived artifacts

The following files are stored in `data/snapshots/` and derive from the raw API payloads listed above.

| File | Provenance and purpose |
| --- | --- |
| `snapshot-<UTC>.json` | Full rotation computation per run, including sealed citations recording exact source fetch timestamps and attempt counts. `<UTC>` identifies the run's UTC timestamp. |
| `series.json` | Aggregates shares, scores, and coverage per snapshot. |
| `report-latest.json` | Newest report in machine-readable form, derived from the latest rotation computation. |
| `report-latest.md` | Newest report in Markdown form, derived from the latest rotation computation. |
| `run-log.jsonl` | One line per run recording mode, counts, and top narratives. |

## Licensing and attribution

Data is provided via the CoinGecko API and GeckoTerminal (CoinGecko onchain).

**Powered by CoinGecko**

Raw payloads are redistributed for reproducibility of this entry. This provenance statement does not grant additional rights or replace the providers' applicable licensing and API terms.
