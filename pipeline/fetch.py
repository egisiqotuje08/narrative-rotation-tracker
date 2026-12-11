"""Fetch and normalize CoinGecko and GeckoTerminal data for rotation analysis.

Citation discipline: each source entry records the endpoint, fetch time, mode,
status, and number of normalized records contributed. Keep those entries with
downstream results so every reported number can be traced to its source.
GeckoTerminal keyless responses do not include token objects here, so
``base_name`` intentionally equals ``base_symbol``.
"""

from __future__ import annotations

import json
import math
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


_USER_AGENT = "narrative-rotation-tracker/1.0"
_TIMEOUT_SECONDS = 30
_REQUEST_DELAY_SECONDS = 2.5

_CG_MARKETS_URL = (
    "https://api.coingecko.com/api/v3/coins/markets"
    "?vs_currency=usd&category=solana-ecosystem&order=volume_desc"
    "&per_page=100&page=1&price_change_percentage=24h,7d"
)
_CG_CATEGORIES_URL = "https://api.coingecko.com/api/v3/coins/categories"
_CG_GLOBAL_URL = "https://api.coingecko.com/api/v3/global"

_GT_TRENDING_URL = (
    "https://api.geckoterminal.com/api/v2/networks/solana/"
    "trending_pools?page={page}"
)
_GT_NEW_URL = (
    "https://api.geckoterminal.com/api/v2/networks/solana/new_pools"
    "?page={page}"
)

_FILE_ENDPOINTS = {
    "cg_markets_solana.json": _CG_MARKETS_URL,
    "cg_categories.json": _CG_CATEGORIES_URL,
    "cg_global.json": _CG_GLOBAL_URL,
    **{
        f"gt_trending_p{page}.json": _GT_TRENDING_URL.format(page=page)
        for page in range(1, 4)
    },
    **{
        f"gt_new_p{page}.json": _GT_NEW_URL.format(page=page)
        for page in range(1, 4)
    },
}


def _utc_now() -> str:
    """Return the current UTC time as an ISO-8601 string ending in Z."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _f(x: Any) -> float | None:
    """Convert a value to a finite float, returning None if conversion fails."""
    if x is None or isinstance(x, bool):
        return None
    try:
        value = float(x)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def _get_json(url: str, headers: dict[str, str]) -> tuple[int | None, Any | None, str]:
    """Fetch JSON from a URL and return status, payload, and a concise note."""
    request = Request(url, headers=headers)
    try:
        with urlopen(request, timeout=_TIMEOUT_SECONDS) as response:
            status = response.getcode()
            body = response.read()
        try:
            return status, json.loads(body.decode("utf-8")), "ok"
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            return status, None, f"bad JSON: {exc}"
    except HTTPError as exc:
        return exc.code, None, f"HTTP error: {exc.reason}"
    except (URLError, TimeoutError, OSError) as exc:
        return None, None, f"request failed: {exc}"
    except Exception as exc:
        # Keep an unexpected transport/runtime error isolated to this endpoint.
        return None, None, f"request failed: {exc}"


def _get_json_cg_retry(url, headers, kind):
    delays = (15, 30, 60)
    for attempts in range(1, 5):
        status, payload, note = _get_json(url, headers)
        retryable = (
            status == 429
            or (status is not None and status >= 500)
            or payload is None
            or (kind == "cg_markets" and isinstance(payload, list) and not payload)
        )
        if not retryable or attempts == 4:
            return status, payload, note, attempts
        time.sleep(delays[attempts - 1])


def _mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _cg_market(record: Any) -> dict[str, Any]:
    item = _mapping(record)
    rank_value = _f(item.get("market_cap_rank"))
    rank = int(rank_value) if rank_value is not None and rank_value.is_integer() else None
    return {
        "id": item.get("id"),
        "symbol": item.get("symbol"),
        "name": item.get("name"),
        "price_usd": _f(item.get("current_price")),
        "market_cap_usd": _f(item.get("market_cap")),
        "volume_24h_usd": _f(item.get("total_volume")),
        "change_24h_pct": _f(item.get("price_change_percentage_24h_in_currency")),
        "change_7d_pct": _f(item.get("price_change_percentage_7d_in_currency")),
        "rank": rank,
    }


def _cg_category(record: Any) -> dict[str, Any]:
    item = _mapping(record)
    return {
        "id": item.get("id"),
        "name": item.get("name"),
        "market_cap_usd": _f(item.get("market_cap")),
        "volume_24h_usd": _f(item.get("volume_24h")),
        "change_24h_pct": _f(item.get("market_cap_change_24h")),
    }


def _cg_global(payload: Any) -> dict[str, Any]:
    data = _mapping(_mapping(payload).get("data"))
    market_cap = _mapping(data.get("total_market_cap"))
    volume = _mapping(data.get("total_volume"))
    dominance = _mapping(data.get("market_cap_percentage"))
    return {
        "total_market_cap_usd": _f(market_cap.get("usd")),
        "total_volume_24h_usd": _f(volume.get("usd")),
        "market_cap_change_24h_pct": _f(
            _mapping(data.get("market_cap_change_percentage_24h")).get("usd")
        ),
        "btc_dominance_pct": _f(dominance.get("btc")),
        "eth_dominance_pct": _f(dominance.get("eth")),
    }


def _gt_pool(record: Any) -> dict[str, Any]:
    item = _mapping(record)
    attributes = _mapping(item.get("attributes"))
    relationships = _mapping(item.get("relationships"))
    dex_data = _mapping(_mapping(relationships.get("dex")).get("data"))

    name = attributes.get("name")
    base_symbol: str | None = None
    if isinstance(name, str):
        base_symbol = name.partition(" / ")[0].strip() or None

    address = attributes.get("address")
    if address is None:
        pool_id = item.get("id")
        if isinstance(pool_id, str):
            address = pool_id.partition("_")[2] or pool_id

    volume = _mapping(attributes.get("volume_usd"))
    changes = _mapping(attributes.get("price_change_percentage"))
    transactions = _mapping(attributes.get("transactions"))
    h24 = _mapping(transactions.get("h24"))

    return {
        "address": address,
        "name": name,
        "dex_id": dex_data.get("id"),
        "base_symbol": base_symbol,
        "base_name": base_symbol,
        "price_usd": _f(attributes.get("base_token_price_usd")),
        "fdv_usd": _f(attributes.get("fdv_usd")),
        "reserve_usd": _f(attributes.get("reserve_in_usd")),
        "volume_h24_usd": _f(volume.get("h24")),
        "change_h1_pct": _f(changes.get("h1")),
        "change_h6_pct": _f(changes.get("h6")),
        "change_h24_pct": _f(changes.get("h24")),
        "txns_h24_buys": _f(h24.get("buys")),
        "txns_h24_sells": _f(h24.get("sells")),
        "txns_h24_buyers": _f(h24.get("buyers")),
        "txns_h24_sellers": _f(h24.get("sellers")),
        "pool_created_at": attributes.get("pool_created_at"),
    }


def _source(
    name: str,
    url: str,
    mode: str,
    records: int,
    note: str,
    http_status: int | None,
) -> dict[str, Any]:
    return {
        "name": name,
        "url": url,
        "fetched_at": _utc_now(),
        "http_status": http_status,
        "mode": mode,
        "records": records,
        "note": note,
    }


def _list_payload(payload: Any) -> list[Any] | None:
    """Return a direct list or None when the response has an unexpected shape."""
    return payload if isinstance(payload, list) else None


def _gt_payload_records(payload: Any) -> list[Any] | None:
    """Extract GeckoTerminal's data array, or None for an unexpected shape."""
    data = _mapping(payload).get("data")
    return data if isinstance(data, list) else None


def fetch_all(offline_dir: str | None = None) -> dict[str, Any]:
    """Fetch all configured endpoints, or replay their saved JSON offline.

    Endpoint failures are represented in ``sources`` and do not abort the run.
    In offline mode, missing or unreadable files likewise contribute no records.
    """
    mode = "offline" if offline_dir is not None else "live"
    sources: list[dict[str, Any]] = []
    raw_payloads: dict[str, Any] = {}

    cg_markets: list[dict[str, Any]] = []
    cg_categories: list[dict[str, Any]] = []
    cg_global: dict[str, Any] = {
        "total_market_cap_usd": None,
        "total_volume_24h_usd": None,
        "market_cap_change_24h_pct": None,
        "btc_dominance_pct": None,
        "eth_dominance_pct": None,
    }
    gt_trending: list[dict[str, Any]] = []
    gt_new: list[dict[str, Any]] = []
    seen_trending: set[str] = set()
    seen_new: set[str] = set()

    cg_headers = {"User-Agent": _USER_AGENT}
    api_key = os.environ.get("CG_API_KEY")
    if api_key:
        cg_headers["x-cg-demo-api-key"] = api_key
    gt_headers = {"User-Agent": _USER_AGENT}

    request_specs = [
        ("cg_markets_solana.json", "cg_markets", _CG_MARKETS_URL, cg_headers),
        ("cg_categories.json", "cg_categories", _CG_CATEGORIES_URL, cg_headers),
        ("cg_global.json", "cg_global", _CG_GLOBAL_URL, cg_headers),
        *[
            (
                f"gt_trending_p{page}.json",
                "gt_trending",
                _GT_TRENDING_URL.format(page=page),
                gt_headers,
            )
            for page in range(1, 4)
        ],
        *[
            (
                f"gt_new_p{page}.json",
                "gt_new",
                _GT_NEW_URL.format(page=page),
                gt_headers,
            )
            for page in range(1, 4)
        ],
    ]

    for index, (filename, kind, url, headers) in enumerate(request_specs):
        attempts = 0
        if mode == "live":
            if index:
                time.sleep(_REQUEST_DELAY_SECONDS)
            if kind in ("cg_markets", "cg_categories", "cg_global"):
                status, payload, note, attempts = _get_json_cg_retry(
                    url, headers, kind
                )
            else:
                status, payload, note = _get_json(url, headers)
                attempts = 1
            if payload is not None:
                raw_payloads[filename] = payload
        else:
            path = Path(offline_dir) / filename
            status = None
            if not path.is_file():
                payload, note = None, "missing offline file"
            else:
                try:
                    with path.open("r", encoding="utf-8") as file:
                        payload = json.load(file)
                    note = "ok"
                except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                    payload, note = None, f"bad offline JSON: {exc}"

        records = 0
        if kind == "cg_markets":
            items = _list_payload(payload)
            if items is None:
                if payload is not None:
                    note = "unexpected payload shape"
            else:
                cg_markets.extend(_cg_market(item) for item in items)
                records = len(items)
        elif kind == "cg_categories":
            items = _list_payload(payload)
            if items is None:
                if payload is not None:
                    note = "unexpected payload shape"
            else:
                cg_categories.extend(_cg_category(item) for item in items)
                records = len(items)
        elif kind == "cg_global":
            if isinstance(_mapping(payload).get("data"), dict):
                cg_global = _cg_global(payload)
                records = 1
            elif payload is not None:
                note = "unexpected payload shape"
        else:
            items = _gt_payload_records(payload)
            if items is None:
                if payload is not None:
                    note = "unexpected payload shape"
            else:
                normalized = [_gt_pool(item) for item in items]
                records = len(normalized)
                destination = gt_trending if kind == "gt_trending" else gt_new
                seen = seen_trending if kind == "gt_trending" else seen_new
                for pool in normalized:
                    address = pool.get("address")
                    if isinstance(address, str) and address:
                        if address in seen:
                            continue
                        seen.add(address)
                    destination.append(pool)

        source_record = _source(filename, url, mode, records, note, status)
        source_record["attempts"] = attempts
        sources.append(source_record)

    return {
        "fetched_at": _utc_now(),
        "mode": mode,
        "sources": sources,
        "cg_markets": cg_markets,
        "cg_categories": cg_categories,
        "cg_global": cg_global,
        "gt_trending": gt_trending,
        "gt_new": gt_new,
        "_raw": raw_payloads,
    }


def save_raw(data: dict[str, Any], raw_dir: str) -> list[str]:
    """Write live response payloads and a source manifest for offline replay.

    Offline results have no captured live payloads and are not rewritten.
    """
    if data.get("mode") != "live":
        return []

    output_dir = Path(raw_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []

    raw_payloads = data.get("_raw")
    if isinstance(raw_payloads, dict):
        for filename in _FILE_ENDPOINTS:
            if filename not in raw_payloads:
                continue
            path = output_dir / filename
            with path.open("w", encoding="utf-8") as file:
                json.dump(raw_payloads[filename], file, ensure_ascii=False, indent=2)
                file.write("\n")
            written.append(str(path))

    manifest_path = output_dir / "_manifest.json"
    manifest = {
        "fetched_at": data.get("fetched_at"),
        "mode": data.get("mode"),
        "sources": data.get("sources", []),
    }
    with manifest_path.open("w", encoding="utf-8") as file:
        json.dump(manifest, file, ensure_ascii=False, indent=2)
        file.write("\n")
    written.append(str(manifest_path))
    return written
