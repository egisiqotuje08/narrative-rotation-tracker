"""Run the narrative-rotation analytics pipeline.

Examples:
    Offline demo:  python3 pipeline/run.py --once --offline /path/to/raw-data
    Live run:      python3 pipeline/run.py --once
    Watch every 6h: python3 pipeline/run.py --watch
    Watch interval: python3 pipeline/run.py --watch --interval 21600
    Cron:          python3 pipeline/run.py --once
"""

import argparse
import json
import os
import re
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from fetch import fetch_all, save_raw
    from score import compute_rotation
    from report import build_report, render_markdown
except ImportError:
    from .fetch import fetch_all, save_raw
    from .score import compute_rotation
    from .report import build_report, render_markdown


ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
SNAPSHOTS_DIR = DATA_DIR / "snapshots"


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, sort_keys=False)
        stream.write("\n")


def _timestamp_for_filename(generated_at: Any) -> str:
    """Convert a generated_at value to a filesystem-safe timestamp."""
    value = str(generated_at).strip()
    try:
        normalized = value[:-1] + "+00:00" if value.endswith(("Z", "z")) else value
        parsed = datetime.fromisoformat(normalized)
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(timezone.utc)
        return parsed.strftime("%Y%m%dT%H%M%SZ")
    except (TypeError, ValueError):
        sanitized = re.sub(r"[^A-Za-z0-9_-]", "", value)
        if sanitized:
            return sanitized
        return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _latest_full_snapshot() -> dict[str, Any] | None:
    if not SNAPSHOTS_DIR.is_dir():
        return None

    for path in sorted(SNAPSHOTS_DIR.glob("snapshot-*.json"), key=lambda item: item.name, reverse=True):
        try:
            with path.open("r", encoding="utf-8") as stream:
                value = json.load(stream)
            if isinstance(value, dict):
                totals = value.get("totals") or {}
                if (totals.get("cg_tokens") or 0) > 0 and (totals.get("gt_pools") or 0) > 0:
                    return value
        except (OSError, json.JSONDecodeError):
            continue
    return None


def _narratives(rotation: Any) -> list[tuple[str | None, dict[str, Any]]]:
    if not isinstance(rotation, dict):
        return []

    entries = rotation.get("narratives", [])
    if isinstance(entries, dict):
        result = []
        for key, value in entries.items():
            if isinstance(value, dict):
                result.append((str(key), value))
        return result

    if not isinstance(entries, list):
        return []

    result = []
    for value in entries:
        if isinstance(value, dict):
            result.append((None, value))
    return result


def _narrative_id(key: str | None, narrative: dict[str, Any]) -> Any:
    return narrative.get("narrative_id", narrative.get("id", key))


def _number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _rotation_score(narrative: dict[str, Any]) -> Any:
    return narrative.get("rotation_score", narrative.get("score"))


def _volume_share(narrative: dict[str, Any]) -> Any:
    return narrative.get("volume_share_pct")


def _combined_volume(rotation: Any) -> float:
    if not isinstance(rotation, dict):
        return 0.0
    for key in ("combined_volume_usd", "total_volume_usd"):
        value = _number(rotation.get(key))
        if value is not None:
            return value
    return 0.0


def _rebuild_series() -> None:
    points: list[dict[str, Any]] = []
    if SNAPSHOTS_DIR.is_dir():
        snapshots: list[tuple[str, dict[str, Any]]] = []
        for path in SNAPSHOTS_DIR.glob("snapshot-*.json"):
            try:
                with path.open("r", encoding="utf-8") as stream:
                    rotation = json.load(stream)
                if isinstance(rotation, dict):
                    ts = rotation.get("generated_at")
                    if ts is not None:
                        snapshots.append((str(ts), rotation))
            except (OSError, json.JSONDecodeError):
                continue

        for ts, rotation in sorted(snapshots, key=lambda item: item[0]):
            shares: dict[str, Any] = {}
            scores: dict[str, Any] = {}
            for key, narrative in _narratives(rotation):
                narrative_id = _narrative_id(key, narrative)
                if narrative_id is None:
                    continue
                narrative_id = str(narrative_id)
                share = _volume_share(narrative)
                score = _rotation_score(narrative)
                if share is not None:
                    shares[narrative_id] = share
                if score is not None:
                    scores[narrative_id] = score

            totals = rotation.get("totals") or {}
            points.append(
                {
                    "ts": ts,
                    "shares": shares,
                    "scores": scores,
                    "combined_volume_usd": _combined_volume(rotation),
                    "coverage": (
                        "full"
                        if (totals.get("cg_tokens") or 0) > 0
                        and (totals.get("gt_pools") or 0) > 0
                        else "partial"
                    ),
                }
            )

    _write_json(DATA_DIR / "series.json", {"points": points})


def _count_items(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, (list, tuple, set, dict)):
        return len(value)
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value)
    return 0


def _source_count(data: Any, primary: str, aliases: tuple[str, ...]) -> int:
    if not isinstance(data, dict):
        return 0

    for key in (primary, *aliases):
        if key in data:
            return _count_items(data[key])

    nested_keys = ("coingecko", "coin_gecko", "geckoterminal", "gecko_terminal")
    for parent_key in nested_keys:
        nested = data.get(parent_key)
        if isinstance(nested, dict):
            for key in (primary, *aliases):
                if key in nested:
                    return _count_items(nested[key])
    return 0


def _top_narratives(rotation: Any) -> list[tuple[Any, float | None]]:
    ranked = []
    for key, narrative in _narratives(rotation):
        narrative_id = _narrative_id(key, narrative)
        if narrative_id is None:
            continue
        ranked.append((narrative_id, _number(_rotation_score(narrative))))
    ranked.sort(key=lambda item: item[1] if item[1] is not None else float("-inf"), reverse=True)
    return ranked[:3]


def run_once(offline_dir: str | None = None) -> None:
    mode = "offline" if offline_dir is not None else "live"
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)

    data = fetch_all(offline_dir=offline_dir)
    if mode == "live":
        save_raw(data, RAW_DIR)

    previous = _latest_full_snapshot()
    rotation = compute_rotation(data, previous)
    if not isinstance(rotation, dict):
        raise TypeError("compute_rotation must return a dictionary")

    generated_at = rotation.get("generated_at")
    if generated_at is None:
        raise ValueError("rotation output is missing generated_at")

    snapshot_name = f"snapshot-{_timestamp_for_filename(generated_at)}.json"
    snapshot_path = SNAPSHOTS_DIR / snapshot_name
    _write_json(snapshot_path, rotation)

    report = build_report(rotation)
    _write_json(DATA_DIR / "report-latest.json", report)
    markdown = render_markdown(report)
    (DATA_DIR / "report-latest.md").write_text(str(markdown), encoding="utf-8")

    _rebuild_series()

    cg_tokens = int(rotation["totals"].get("cg_tokens", 0))
    gt_pools = int(rotation["totals"].get("gt_pools", 0))
    top = _top_narratives(rotation)
    top_id = top[0][0] if top else None
    top_score = top[0][1] if top else None

    log_entry = {
        "ts": generated_at,
        "mode": mode,
        "cg_tokens": cg_tokens,
        "gt_pools": gt_pools,
        "top_narrative": top_id,
        "top_score": top_score,
        "snapshot": snapshot_name,
    }
    with (DATA_DIR / "run-log.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(log_entry, ensure_ascii=False, sort_keys=False) + "\n")

    print(f"Mode: {mode} | CoinGecko tokens: {cg_tokens} | GeckoTerminal pools: {gt_pools}")
    print("Top narratives:")
    if top:
        for narrative_id, score in top:
            score_text = f"{score:g}" if score is not None else "N/A"
            print(f"  {narrative_id}: {score_text}")
    else:
        print("  None")
    print(
        "Files written: "
        f"{snapshot_path}, {DATA_DIR / 'report-latest.json'}, "
        f"{DATA_DIR / 'report-latest.md'}, {DATA_DIR / 'series.json'}, "
        f"{DATA_DIR / 'run-log.jsonl'}"
    )


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the narrative-rotation analytics pipeline.")
    parser.add_argument("--once", action="store_true", help="Run the pipeline once (the default).")
    parser.add_argument("--watch", action="store_true", help="Run repeatedly at the configured interval.")
    parser.add_argument("--interval", type=int, default=21600, help="Seconds between watch runs (default: 21600).")
    parser.add_argument("--offline", metavar="DIR", help="Read raw inputs from DIR instead of fetching live data.")
    args = parser.parse_args(argv)
    if args.interval <= 0:
        parser.error("--interval must be a positive integer")
    return args


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    offline_dir = args.offline if args.offline is not None else os.environ.get("OFFLINE_RAW_DIR")
    if offline_dir == "":
        offline_dir = None

    if not args.watch:
        try:
            run_once(offline_dir)
            return 0
        except Exception:
            traceback.print_exc(file=sys.stderr)
            return 1

    try:
        while True:
            try:
                run_once(offline_dir)
            except Exception:
                traceback.print_exc(file=sys.stderr)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
