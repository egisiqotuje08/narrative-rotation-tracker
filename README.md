# Narrative Rotation Tracker — Solana narrative rotation, scored and cited.

A cited report and dashboard that aggregate Solana tokens and DEX pools into narratives, separating activity leadership from momentum leadership.

![Narrative Rotation Tracker dashboard](screenshots/01-hero.png)

**Python stdlib only · 12 tests passing · offline reproducible**

Superteam Earn entry: **Long Tail Analytics, Data & Media**

Live demo: https://egisiqotuje08.github.io/narrative-rotation-tracker/ · Repo: https://github.com/egisiqotuje08/narrative-rotation-tracker · Video: https://github.com/egisiqotuje08/narrative-rotation-tracker/releases/download/v1.0.0/narrative-rotation-tracker-demo.mp4

## The question

**Which Solana narratives are gaining activity, and is that activity broad or concentrated?**

Solana's long tail spans established tokens, newly launched pools, and narratives with little observed local activity.
A token leaderboard can show individual winners without showing whether a narrative is gaining share.

This project addresses four gaps in token-level dashboards:

- **No narrative aggregation:** individual movers do not explain sector-level rotation.
- **No cited methodology:** rankings are difficult to audit without inputs and scoring rules.
- **Stablecoin dominance:** settlement volume can drown out the rotation signal.
- **No snapshot comparison:** a current leaderboard alone cannot establish a change in share.

The tracker distinguishes activity share, price momentum, breadth, and buy inflow.
It also measures new-pool creation by DEX as a separate launchpad signal.

## What the latest snapshot says

Sealed snapshot: **2026-12-11T11:50Z (full coverage)** — 100 CoinGecko (CG) tokens, 120 GeckoTerminal (GT) pools, and **$1.60B** in combined activity volume, a mixed-venue proxy.

| Narrative | Score | Activity share |
| --- | ---: | ---: |
| Memecoins | 62.4 | 15.73% |
| DeFi | 62.0 | 30.51% |
| Gaming | 49.1 | 6.52% |
| Unclassified Long Tail | 48.1 | 5.52% |
| Infrastructure & Oracles | 44.6 | 15.41% |
| RWA & Tokenized Assets | 40.9 | 13.97% |
| DePIN | 37.3 | 3.45% |
| AI Agents | 32.2 | 1.62% |
| Launchpad Infrastructure | 30.0 | 3.56% |
| Liquid Staking & Restaking | 23.9 | 3.71% |
| Prediction Markets | Unscored — no observed activity | — |
| Stablecoins | Excluded (91.58%) | — |
| Base & Wrapped Assets | Excluded (5.93%) | — |

The stablecoin percentage uses **total CG volume**, not the mixed-venue activity-share denominator.

### Five findings

1. **Memecoins (62.4) edges DeFi (62.0) by 0.4 points.** DeFi holds 30.51% of activity share versus Memecoins’ 15.73%, but Memecoins leads 24h momentum at 103.04%. Share leadership and momentum leadership are different narratives.
2. **Pump.fun dominates new-pool creation:** 43 pools, or 71.7% of new-pool share, versus PumpSwap’s 6 pools and 10.0%.
3. **Momentum is outlier-sensitive.** Volume-weighted memecoin momentum of 103.04% is lifted by individual pools up several hundred percent and by assets counted in both CG and GT venues. The score component clamps at ±20%, and the report names the driving pool.
4. **Stablecoins are 91.58% of total CG volume.** Excluding them is what makes rotation visible.
5. **Prediction Markets has zero observed Solana activity in the sample** and remains unscored despite global category strength — a long-tail gap. Memecoins’ share also moved +0.41 percentage points versus the previous full snapshot: rotation is measurable, not just level.

## How it works

```text
fetch → classify → score → report → dashboard
  │         │         │        │          │
raw API   narrative  weighted  cited     narrative views
payloads  assignment metrics   snapshot  + rotation chart
```

### Narrative taxonomy

| Narrative | Treatment |
| --- | --- |
| AI Agents | Rotation |
| Memecoins | Rotation |
| DeFi | Rotation |
| Liquid Staking & Restaking | Rotation |
| DePIN | Rotation |
| RWA & Tokenized Assets | Rotation |
| Gaming | Rotation |
| Prediction Markets | Rotation; unscored without observed activity |
| Infrastructure & Oracles | Rotation |
| Launchpad Infrastructure | Rotation |
| Stablecoins | Excluded; retained as context |
| Base & Wrapped Assets | Excluded |
| Unclassified Long Tail | Rotation; conservative fallback |

### Classification

- A curated token map covers **96/100** tokens in the sealed snapshot; 4 opaque tickers remain unclassified by design (`atlantis-coin-2`, `chip-2`, `perle`, `cash-4`). Coverage is reported per snapshot via the unclassified `token_count`/`pool_count`.
- A DEX-based memecoin rule classifies applicable pool activity.
- Word-boundary keywords provide additional classification without loose substring matching.
- Unresolved assets remain **Unclassified Long Tail** rather than receiving a speculative label.
- Excluded narratives remain visible as context but do not compete in the rotation ranking.

### Scoring

Each narrative receives a **0–100** rotation score from available components:

| Component | Weight | Role |
| --- | ---: | --- |
| Activity share | 35% | Relative activity |
| 24h momentum | 30% | Price movement; clamped at ±20% |
| Breadth | 20% | Participation across the narrative |
| Buy inflow | 15% | Pool-level buying signal |

For component scores `C` on the scoring scale and available-component set `A`:

```text
rotation_score = Σ(wᵢ × Cᵢ) / Σ(wᵢ), for i ∈ A
weights = {activity: 0.35, momentum: 0.30, breadth: 0.20, buy_inflow: 0.15}
```

Weights are renormalized over available components; missing inputs are not silently treated as zero.
A narrative with no observed activity is unscored.

Share deltas compare the current snapshot with the **previous full-coverage snapshot**.
Launchpad launch velocity measures the share of observed new pools by DEX; it is reported separately.

## How CoinGecko API is used

CoinGecko supplies the token universe and macro context.
**GeckoTerminal is CoinGecko's onchain data product** and supplies Solana pool observations.

| API | Endpoint | Purpose | Records / coverage |
| --- | --- | --- | --- |
| CoinGecko v3 | `/coins/markets?category=solana-ecosystem` | Token universe, volume, 24h/7d changes | 100 tokens |
| CoinGecko v3 | `/coins/categories` | Global narrative context | 785 categories |
| CoinGecko v3 | `/global` | Market-wide context | Global response |
| GeckoTerminal v2 | `/networks/solana/trending_pools` | Active-pool sample | 3 pages |
| GeckoTerminal v2 | `/networks/solana/new_pools` | New-pool sample and launch velocity | 3 pages |

The latest sealed snapshot contains **110 pools** across the collected pool sample.

### Access and resilience

- Keyless access works with retry and backoff.
- Optional `COINGECKO_API_KEY` raises rate limits.
- The supported demo/analyst key is sent using the `x-cg-demo-api-key` header.
- Incomplete fetch coverage is disclosed through the report's `data_quality` field and a UI banner.
- Share deltas always use the previous full-coverage snapshot, including after partial fetches.

### Citation discipline

Every number carries its **source endpoint + fetch timestamp**.
Derived metrics retain the source context needed to inspect their inputs.

Exact API payloads are retained in `data/raw/`.
Offline replay reproduces the sealed report **byte-for-byte except timestamps**.

## How Solana is used

The project is scoped to Solana at both the token and pool layers:

- **Token universe:** CoinGecko's `solana-ecosystem` category.
- **Onchain activity:** GeckoTerminal pools on the `solana` network.
- **DEX coverage:** Pump.fun, PumpSwap, Raydium, Meteora, and Orca.
- **Launchpad signal:** each DEX's share of observed newly created pools.
- **Inflow signal:** pool-level buys and sells inform the buy-inflow component.

Global categories provide context, not a substitute for observed Solana activity.
The distinction matters when a globally prominent narrative is absent from the local sample.

## Run it in 2 minutes (judge quickstart)

Requires **Python 3.10+**. No pip installs are needed.

### Offline demo

From the repository root:

```bash
OFFLINE_RAW_DIR=data/raw python3 pipeline/run.py --once
python3 -m http.server 8000
```

Open **http://localhost:8000/web/**.

This replays the bundled API payloads without making live API requests.
The dashboard uses vanilla JavaScript and CSS with a dark navy theme.

### Live mode

```bash
python3 pipeline/run.py --once
```

For repeated collection:

```bash
python3 pipeline/run.py --watch 900
```

Optionally set `COINGECKO_API_KEY` in your environment before running live collection.
Keep the local HTTP server running to view the dashboard.

### Tests

```bash
python3 -m unittest discover -s tests -v
```

**12 unittest cases, all passing, fully offline.**

## Screenshots

### Overview

![Hero dashboard](screenshots/01-hero.png)

Narrative ranking and headline evidence from the sealed snapshot.

### Full dashboard

![Full dashboard](screenshots/02-full.png)

The wider dashboard view for reviewing narrative activity and rotation.

### Narrative detail

![Narrative detail](screenshots/03-narrative-detail.png)

A closer view of a narrative and the evidence behind its metrics.

The **Share this snapshot** card produces a one-click plain-text summary — headline, top 3 narratives, launch leader, sources + method line — ready to paste into X, Telegram, or a newsletter.

## Method & limits

- **Top-100 universe bias:** CoinGecko coverage is limited to the selected Solana-ecosystem tokens.
- **Pool sampling:** GeckoTerminal trending/new pools are a sample, not a census of Solana activity.
- **Momentum sensitivity:** volume weighting can amplify a single pool; the ±20% clamp limits the score contribution, and the report identifies the driver.
- **Mixed-venue proxy:** combined token and pool volume is an activity proxy, not deduplicated economic volume; overlapping activity may be represented.
- **Classification changes:** the curated map was completed on **2026-12-11**. Deltas against older snapshots partly reflect map completion, not only market rotation.
- **Version-aware interpretation:** read historical share changes alongside the classification-map completion note.
- **Partial coverage:** `data_quality` and the UI banner disclose incomplete snapshots; comparisons use the previous full-coverage snapshot.
- **Absence is sample-specific:** an unscored narrative indicates no observed activity in this sample, not ecosystem-wide absence.

## Project structure

```text
pipeline/          Python standard-library collection and reporting
  run.py           One-shot, watch, and offline replay entry point
web/               Vanilla JavaScript/CSS dashboard
data/
  raw/             Exact API payloads for replay and inspection
  snapshots/       Accumulated report snapshots
  series.json      Rotation-chart history
tests/             Offline unittest suite
screenshots/       Hero, full dashboard, and narrative-detail images
```

## Attribution & license

**Data:** CoinGecko API + GeckoTerminal (CoinGecko onchain).

**Powered by CoinGecko**

**Code license:** MIT.

Built **1–15 Dec 2026** for **Superteam Earn Long Tail Analytics**.
