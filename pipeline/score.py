"""Narrative rotation scoring for Solana market and pool snapshots.

The module is intentionally side-effect free. It classifies the supplied snapshot,
aggregates activity, and scores configured rotation narratives.
"""

import math
from collections import defaultdict
from typing import Any

try:
    from narratives import DEX_LAUNCHPAD, NARRATIVES, classify_cg_token, classify_gt_pool
except ImportError:
    from pipeline.narratives import DEX_LAUNCHPAD, NARRATIVES, classify_cg_token, classify_gt_pool


_CATEGORY_WATCHLIST = (
    "solana-meme-coins",
    "ai-agents",
    "artificial-intelligence",
    "depin",
    "real-world-assets-rwa",
    "prediction-markets",
    "liquid-staking",
    "gaming",
    "launchpad",
    "decentralized-finance-defi",
)

_SCORE_WEIGHTS = {
    "share": 0.35,
    "momentum": 0.30,
    "breadth": 0.20,
    "inflow": 0.15,
}


def _r(value: Any) -> float | None:
    """Round a finite numeric value to four decimals, preserving missing values."""
    number = _number(value)
    if number is None:
        return None
    return float(round(number, 4))


def _number(value: Any) -> float | None:
    """Return a finite float, or None for missing or non-numeric input."""
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _nonnegative(value: Any) -> float:
    number = _number(value)
    return max(0.0, number) if number is not None else 0.0


def _items(value: Any) -> list:
    return value if isinstance(value, list) else []


def _narrative_definitions():
    """Return normalized narrative definitions."""
    definitions = []
    source = (
        ((narrative_id, definition) for narrative_id, definition in NARRATIVES.items())
        if isinstance(NARRATIVES, dict)
        else ((None, definition) for definition in NARRATIVES)
    )

    for keyed_id, definition in source:
        if isinstance(definition, dict):
            narrative_id = keyed_id if keyed_id is not None else definition.get("id")
            name = definition.get("name", "")
            rotation = definition.get("rotation", False)
            has_blurb = "blurb" in definition
            blurb = definition.get("blurb")
        else:
            narrative_id = keyed_id if keyed_id is not None else getattr(definition, "id", None)
            name = getattr(definition, "name", "")
            rotation = getattr(definition, "rotation", False)
            has_blurb = hasattr(definition, "blurb")
            blurb = getattr(definition, "blurb", None)

        if narrative_id is None:
            continue

        normalized = {
            "id": str(narrative_id),
            "name": str(name if name is not None else ""),
            "rotation": bool(rotation),
        }
        if has_blurb:
            normalized["blurb"] = blurb
        definitions.append(normalized)

    return definitions

def _classified_id(result: Any) -> str | None:
    """Extract a narrative id from common classifier result shapes."""
    if result is None:
        return None
    if isinstance(result, dict):
        result = result.get("id")
    elif not isinstance(result, (str, int, float)) and hasattr(result, "id"):
        result = getattr(result, "id")
    if result is None:
        return None
    return str(result)


def _safe_classify(classifier: Any, value: Any) -> str | None:
    try:
        return _classified_id(classifier(value))
    except (TypeError, ValueError, KeyError, AttributeError):
        return None


def _previous_narratives(previous: dict | None) -> dict[str, dict]:
    if not isinstance(previous, dict):
        return {}
    entries = previous.get("narratives")
    if not isinstance(entries, list):
        return {}
    result = {}
    for entry in entries:
        if isinstance(entry, dict) and entry.get("id") is not None:
            result[str(entry["id"])] = entry
    return result


def _weighted_mean(values: list[tuple[float, float]]) -> float | None:
    usable = [(value, weight) for value, weight in values if weight > 0]
    denominator = sum(weight for _, weight in usable)
    if denominator <= 0:
        return None
    return sum(value * weight for value, weight in usable) / denominator


def compute_rotation(data: dict, previous: dict | None = None) -> dict:
    """Compute narrative activity, rotation scores, launch velocity, and context.

    CG and GeckoTerminal volumes are retained as separate inputs but combined as
    an activity proxy; they are not directly comparable measures of market share.
    """
    if not isinstance(data, dict):
        data = {}

    definitions = _narrative_definitions()
    definitions_by_id = {definition["id"]: definition for definition in definitions}
    aggregates: dict[str, dict] = {
        definition["id"]: {
            "cg_volume": 0.0,
            "gt_volume": 0.0,
            "cg_tokens": [],
            "gt_pools": [],
            "momentum_values": [],
            "momentum_7d_values": [],
            "breadth_positive": 0,
            "breadth_known": 0,
            "buys": 0.0,
            "sells": 0.0,
        }
        for definition in definitions
    }

    cg_markets = _items(data.get("cg_markets"))
    cg_total_volume = 0.0
    cg_rotation_volume = 0.0

    for token in cg_markets:
        if not isinstance(token, dict):
            continue
        volume = _nonnegative(token.get("volume_24h_usd"))
        cg_total_volume += volume
        narrative_id = _safe_classify(classify_cg_token, token.get("id"))
        if narrative_id not in aggregates:
            continue

        aggregate = aggregates[narrative_id]
        aggregate["cg_volume"] += volume
        if definitions_by_id[narrative_id]["rotation"]:
            cg_rotation_volume += volume

        change_24h = _number(token.get("change_24h_pct"))
        change_7d = _number(token.get("change_7d_pct"))
        if change_24h is not None:
            aggregate["breadth_known"] += 1
            if change_24h > 0:
                aggregate["breadth_positive"] += 1
            if volume > 0:
                aggregate["momentum_values"].append((change_24h, volume))
        if change_7d is not None and volume > 0:
            aggregate["momentum_7d_values"].append((change_7d, volume))

        aggregate["cg_tokens"].append(
            {
                "id": token.get("id"),
                "symbol": token.get("symbol"),
                "name": token.get("name"),
                "volume_24h_usd": volume,
                "change_24h_pct": change_24h,
                "change_7d_pct": change_7d,
            }
        )

    # Process trending first so it wins when an address occurs in both lists.
    deduped_pools: list[tuple[dict, str]] = []
    seen_addresses: set[str] = set()
    for source_name in ("gt_trending", "gt_new"):
        for index, pool in enumerate(_items(data.get(source_name))):
            if not isinstance(pool, dict):
                continue
            address = pool.get("address")
            if address is not None:
                address_key = str(address)
                if address_key in seen_addresses:
                    continue
                seen_addresses.add(address_key)
            else:
                # Entries without addresses cannot safely be deduplicated.
                address_key = f"__missing_address_{source_name}_{index}"
            deduped_pools.append((pool, source_name))

    gt_total_volume = 0.0
    for pool, _source_name in deduped_pools:
        volume = _nonnegative(pool.get("volume_h24_usd"))
        gt_total_volume += volume
        narrative_id = _safe_classify(classify_gt_pool, pool)
        if narrative_id not in aggregates:
            continue

        aggregate = aggregates[narrative_id]
        aggregate["gt_volume"] += volume
        change_24h = _number(pool.get("change_h24_pct"))
        if change_24h is not None and volume > 0:
            aggregate["momentum_values"].append((change_24h, volume))

        buys = _nonnegative(pool.get("txns_h24_buys"))
        sells = _nonnegative(pool.get("txns_h24_sells"))
        aggregate["buys"] += buys
        aggregate["sells"] += sells

        aggregate["gt_pools"].append(
            {
                "name": pool.get("name"),
                "dex_id": pool.get("dex_id"),
                "volume_h24_usd": volume,
                "change_h24_pct": change_24h,
                "reserve_usd": _number(pool.get("reserve_usd")),
            }
        )

    combined_volume = cg_rotation_volume + gt_total_volume
    narrative_rows = []

    for definition in definitions:
        narrative_id = definition["id"]
        aggregate = aggregates[narrative_id]
        cg_volume = aggregate["cg_volume"]
        gt_volume = aggregate["gt_volume"]
        volume = cg_volume + gt_volume

        volume_share = (
            100.0 * volume / combined_volume
            if definition["rotation"] and combined_volume > 0
            else None
        )
        cg_share = (
            100.0 * cg_volume
            / (cg_rotation_volume if definition["rotation"] else cg_total_volume)
            if (cg_rotation_volume if definition["rotation"] else cg_total_volume) > 0
            else 0.0
        )
        momentum_24h = _weighted_mean(aggregate["momentum_values"])
        momentum_7d = _weighted_mean(aggregate["momentum_7d_values"])
        breadth = (
            100.0 * aggregate["breadth_positive"] / aggregate["breadth_known"]
            if aggregate["breadth_known"] > 0
            else None
        )
        txn_total = aggregate["buys"] + aggregate["sells"]
        inflow = aggregate["buys"] / txn_total if txn_total > 0 else None

        top_tokens = sorted(
            aggregate["cg_tokens"],
            key=lambda token: token["volume_24h_usd"],
            reverse=True,
        )[:5]
        top_pools = sorted(
            aggregate["gt_pools"],
            key=lambda pool: pool["volume_h24_usd"],
            reverse=True,
        )[:5]

        if definition["rotation"]:
            share_component = (
                100.0 * volume_share / max_rotation_share
                if volume > 0
                and combined_volume > 0
                and (max_rotation_share := max(
                    (
                        100.0
                        * (item["cg_volume"] + item["gt_volume"])
                        / combined_volume
                        if combined_volume > 0
                        else 0.0
                    )
                    for key, item in aggregates.items()
                    if definitions_by_id[key]["rotation"]
                )) > 0
                else None
            )
            momentum_component = (
                min(100.0, max(0.0, (momentum_24h + 20.0) * 2.5))
                if momentum_24h is not None
                else None
            )
            breadth_component = breadth
            inflow_component = inflow * 100.0 if inflow is not None else None
            components = {
                "share": share_component,
                "momentum": momentum_component,
                "breadth": breadth_component,
                "inflow": inflow_component,
            }
            available = [
                (components[key], weight)
                for key, weight in _SCORE_WEIGHTS.items()
                if components[key] is not None
            ]
            weight_total = sum(weight for _, weight in available)
            rotation_score = (
                sum(score * weight for score, weight in available) / weight_total
                if weight_total > 0
                else None
            )
        else:
            components = {
                "share": None,
                "momentum": None,
                "breadth": None,
                "inflow": None,
            }
            rotation_score = None

        narrative_rows.append(
            {
                "id": narrative_id,
                "name": definition["name"],
                "rotation": definition["rotation"],
                "cg_volume_usd": _r(cg_volume),
                "gt_volume_usd": _r(gt_volume),
                "volume_usd": _r(volume),
                "volume_share_pct": _r(volume_share),
                "cg_share_pct": _r(cg_share),
                "momentum_24h": _r(momentum_24h),
                "momentum_7d": _r(momentum_7d),
                "breadth_pct": _r(breadth),
                "inflow_ratio": _r(inflow),
                "token_count": len(aggregate["cg_tokens"]),
                "pool_count": len(aggregate["gt_pools"]),
                "top_tokens": [
                    {
                        "id": token["id"],
                        "symbol": token["symbol"],
                        "name": token["name"],
                        "volume_24h_usd": _r(token["volume_24h_usd"]),
                        "change_24h_pct": _r(token["change_24h_pct"]),
                        "change_7d_pct": _r(token["change_7d_pct"]),
                    }
                    for token in top_tokens
                ],
                "top_pools": [
                    {
                        "name": pool["name"],
                        "dex_id": pool["dex_id"],
                        "volume_h24_usd": _r(pool["volume_h24_usd"]),
                        "change_h24_pct": _r(pool["change_h24_pct"]),
                        "reserve_usd": _r(pool["reserve_usd"]),
                    }
                    for pool in top_pools
                ],
                "rotation_score": _r(rotation_score),
                "components": {
                    key: _r(value) for key, value in components.items()
                },
            }
        )

    prior_by_id = _previous_narratives(previous)
    for row in narrative_rows:
        prior = prior_by_id.get(row["id"])
        prior_share = _number(prior.get("volume_share_pct")) if prior else None
        prior_score = _number(prior.get("rotation_score")) if prior else None
        current_share = _number(row["volume_share_pct"])
        current_score = _number(row["rotation_score"])
        row["delta_share_pp"] = (
            _r(current_share - prior_share)
            if prior_share is not None and current_share is not None
            else None
        )
        row["delta_score"] = (
            _r(current_score - prior_score)
            if prior_score is not None and current_score is not None
            else None
        )

    dex_groups: dict[str, dict] = {}
    for pool, source_name in deduped_pools:
        dex_id = str(pool.get("dex_id") or "unknown")
        group = dex_groups.setdefault(
            dex_id,
            {"new_pools": 0, "trending_pools": 0},
        )
        if source_name == "gt_new":
            group["new_pools"] += 1
        else:
            group["trending_pools"] += 1

    new_pool_total = sum(group["new_pools"] for group in dex_groups.values())
    launch_velocity = [
        {
            "dex_id": dex_id,
            "name": DEX_LAUNCHPAD.get(dex_id, {}).get("name", dex_id),
            "kind": DEX_LAUNCHPAD.get(dex_id, {}).get("kind", "amm"),
            "new_pools": group["new_pools"],
            "share_pct": _r(
                100.0 * group["new_pools"] / new_pool_total
                if new_pool_total > 0
                else 0.0
            ),
            "trending_pools": group["trending_pools"],
        }
        for dex_id, group in dex_groups.items()
    ]
    launch_velocity.sort(key=lambda row: row["new_pools"], reverse=True)

    categories_by_id = {}
    for category in _items(data.get("cg_categories")):
        if isinstance(category, dict) and category.get("id") is not None:
            categories_by_id[str(category["id"])] = category
    category_context = []
    for category_id in _CATEGORY_WATCHLIST:
        category = categories_by_id.get(category_id)
        if category is None:
            continue
        category_context.append(
            {
                "id": category_id,
                "name": category.get("name"),
                "market_cap_usd": _r(category.get("market_cap_usd")),
                "volume_24h_usd": _r(category.get("volume_24h_usd")),
                "change_24h_pct": _r(category.get("market_cap_change_24h") if
                                     category.get("market_cap_change_24h") is not None
                                     else category.get("change_24h_pct")),
            }
        )

    method_notes = [
        "CG volume totals include only narratives marked rotation=True; cg_share_pct uses rotation-eligible CG volume as denominator for rotation narratives and total CG volume for excluded narratives (stablecoins, base-assets).",
        "Narrative volume_share_pct is narrative volume divided by combined rotation-eligible CG volume plus all deduplicated GT pool volume; it is null for excluded narratives and zero when that denominator is zero.",
        "CG and GT momentum_24h are volume-weighted means of available 24-hour percentage changes; momentum_7d is the CG-only volume-weighted mean.",
        "Momentum is outlier-sensitive: a single pool up several hundred percent in 24h can lift a narrative's volume-weighted momentum; the momentum score component clamps at +/-20%, so the ranking is less sensitive than the raw level.",
        "Breadth is the percentage of classified CG tokens with available 24-hour change that are positive; inflow_ratio is GT buys divided by buys plus sells.",
        "Share score is 100 times narrative volume share divided by the largest rotation narrative share; momentum maps -20% to 0 and +20% to 100 with values clamped.",
        "Breadth and inflow scores are breadth_pct and inflow_ratio times 100; component weights are 0.35, 0.30, 0.20, and 0.15, renormalized over available components.",
        "Launch-velocity share_pct is each DEX's share of deduplicated new pools; duplicate addresses use the trending record in preference to the new record.",
        "CG universe is the top-100 by volume, not all Solana tokens; the keyless GT sample contains trending and new pools only.",
        "Keyword classification is conservative, so unclassified assets may be omitted from narrative totals.",
        "Combined volume and volume shares mix CG-reported volume with onchain pool volume from different venues; they are an activity proxy, not a market-share claim.",
        "Share deltas between snapshots also reflect classification-map updates. The token-to-narrative map was completed on 2026-12-11, moving volume out of Unclassified Long Tail. Genuinely ambiguous tokens, including tokenized securities and opaque tickers, remain unclassified by design; each snapshot's unclassified token_count/pool_count shows its exact coverage.",
    ]

    return {
        "generated_at": data.get("fetched_at"),
        "mode": data.get("mode"),
        "totals": {
            "cg_tokens": len(cg_markets),
            "cg_volume_24h_usd": _r(cg_rotation_volume),
            "gt_pools": len(deduped_pools),
            "gt_volume_h24_usd": _r(gt_total_volume),
            "combined_volume_usd": _r(combined_volume),
        },
        "narratives": narrative_rows,
        "launch_velocity": launch_velocity,
        "category_context": category_context,
        "citations": data.get("sources"),
        "method_notes": method_notes,
    }


def rank_narratives(rotation: dict) -> list[dict]:
    """Return scored rotation narratives sorted by descending rotation score."""
    if not isinstance(rotation, dict):
        return []
    narratives = rotation.get("narratives")
    if not isinstance(narratives, list):
        return []
    ranked = [
        narrative
        for narrative in narratives
        if isinstance(narrative, dict)
        and narrative.get("rotation") is True
        and _number(narrative.get("rotation_score")) is not None
    ]
    return sorted(
        ranked,
        key=lambda narrative: _number(narrative.get("rotation_score")) or 0.0,
        reverse=True,
    )
