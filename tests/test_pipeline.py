"""Regression tests for the Narrative Rotation Tracker pipeline."""

import copy
import json
import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "pipeline"))

from fetch import fetch_all
from narratives import classify_cg_token, classify_gt_pool
from report import build_report, render_markdown
from score import compute_rotation, rank_narratives


def field(record, *names):
    """Read a metric while allowing equivalent unit-qualified field names."""
    for name in names:
        if name in record:
            return record[name]
    raise AssertionError("Missing field: " + " or ".join(names))


def narrative_id(record):
    if isinstance(record, str):
        return record
    return field(record, "id", "narrative_id", "narrative")


def indexed_narratives(records):
    """Normalize keyed and record-list narrative collections."""
    if isinstance(records, dict):
        return records
    return {narrative_id(record): record for record in records}


def pool_fixture(dex="pump-fun", name="Example / SOL", base_name="Example"):
    """A small normalized pool fixture with explicit transaction counts."""
    return {
        "address": "test-pool-1",
        "name": name,
        "dex_id": dex,
        "base_symbol": "EXAMPLE",
        "base_name": base_name,
        "price_usd": 0.01,
        "fdv_usd": 5000.0,
        "reserve_usd": 1000.0,
        "volume_h24_usd": 50.0,
        "change_h1_pct": 5.0,
        "change_h6_pct": 20.0,
        "change_h24_pct": 50.0,
        "txns_h24_buys": 30,
        "txns_h24_sells": 10,
        "txns_h24_buyers": 20,
        "txns_h24_sellers": 8,
        "pool_created_at": "2026-01-01T00:00:00Z",
    }


def tiny_data():
    return {
        "fetched_at": "2026-01-01T00:00:00Z",
        "mode": "offline",
        "sources": [],
        "cg_markets": [
            {
                "id": "bonk",
                "symbol": "bonk",
                "name": "Bonk",
                "price_usd": 0.001,
                "market_cap_usd": 10000.0,
                "volume_24h_usd": 100.0,
                "change_24h_pct": 10.0,
                "change_7d_pct": 20.0,
                "rank": 50,
            },
            {
                "id": "jupiter-exchange-solana",
                "symbol": "jup",
                "name": "Jupiter",
                "price_usd": 0.5,
                "market_cap_usd": 50000.0,
                "volume_24h_usd": 300.0,
                "change_24h_pct": -5.0,
                "change_7d_pct": -2.0,
                "rank": 30,
            },
        ],
        "cg_categories": [],
        "cg_global": {},
        "gt_trending": [pool_fixture()],
        "gt_new": [],
    }


def empty_data():
    return {
        "fetched_at": "2026-01-01T00:00:00Z",
        "mode": "offline",
        "sources": [],
        "cg_markets": [],
        "cg_categories": [],
        "cg_global": {},
        "gt_trending": [],
        "gt_new": [],
    }


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.offline_data = fetch_all(offline_dir=PROJECT_ROOT / "data" / "raw")
        cls.offline_rotation = compute_rotation(copy.deepcopy(cls.offline_data))
        cls.offline_report = build_report(copy.deepcopy(cls.offline_rotation))

    def test_classify_cg_token(self):
        cases = {
            "bonk": "memecoins",
            "jito-staked-sol": "liquid-staking",
            "tether": "stablecoins",
            "definitely-not-a-known-token-id": "unclassified",
        }
        for coin_id, expected in cases.items():
            with self.subTest(coin_id=coin_id):
                self.assertEqual(classify_cg_token(coin_id), expected)

    def test_classify_gt_pool(self):
        cases = [
            (pool_fixture(dex="pump-fun"), "memecoins"),
            (
                pool_fixture(
                    dex="raydium",
                    name="AI Agent X / SOL",
                    base_name="AI Agent X",
                ),
                "ai-agents",
            ),
            (
                pool_fixture(
                    dex="orca",
                    name="Chainlink / SOL",
                    base_name="Chainlink",
                ),
                "unclassified",
            ),
        ]
        for pool, expected in cases:
            with self.subTest(dex=pool["dex_id"], base_name=pool["base_name"]):
                self.assertEqual(classify_gt_pool(pool), expected)

    def test_fetch_offline(self):
        data = self.offline_data
        required_keys = {
            "fetched_at",
            "mode",
            "sources",
            "cg_markets",
            "cg_categories",
            "cg_global",
            "gt_trending",
            "gt_new",
        }
        self.assertTrue(required_keys.issubset(data))
        self.assertEqual(data["mode"], "offline")
        self.assertEqual(len(data["cg_markets"]), 100)
        # GT pages may repeat a pool across pages; dedupe makes 59-60 valid.
        self.assertTrue(55 <= len(data["gt_trending"]) <= 60)
        self.assertTrue(50 <= len(data["gt_new"]) <= 60)
        gt_records = sum(
            s["records"] for s in data["sources"] if s["name"].startswith("gt_")
        )
        self.assertGreaterEqual(
            gt_records, len(data["gt_trending"]) + len(data["gt_new"])
        )
        self.assertTrue(data["sources"])

        for source in data["sources"]:
            with self.subTest(source=source.get("name")):
                self.assertTrue(
                    {"name", "url", "fetched_at", "records"}.issubset(source)
                )

        volume = data["gt_trending"][0]["volume_h24_usd"]
        self.assertIsInstance(volume, (int, float))
        self.assertNotIsInstance(volume, bool)

    def test_compute_rotation_offline(self):
        rotation = self.offline_rotation
        narratives = indexed_narratives(rotation["narratives"])

        self.assertEqual(rotation["totals"]["cg_tokens"], 100)
        shares = [
            record["volume_share_pct"]
            for record in narratives.values()
            if record["volume_share_pct"] is not None
        ]
        self.assertAlmostEqual(sum(shares), 100.0, delta=0.01)
        self.assertIsNone(narratives["stablecoins"]["volume_share_pct"])
        self.assertIsNone(narratives["prediction"]["rotation_score"])

        scored = [
            record
            for record in narratives.values()
            if record["rotation_score"] is not None
        ]
        self.assertTrue(scored)
        for record in scored:
            with self.subTest(narrative=narrative_id(record)):
                self.assertGreaterEqual(record["rotation_score"], 0)
                self.assertLessEqual(record["rotation_score"], 100)

        self.assertGreater(narratives["memecoins"]["pool_count"], 0)

        if self.offline_data["gt_new"]:
            shares = [
                item["share_pct"]
                for item in self.offline_rotation["launch_velocity"]
            ]
            self.assertAlmostEqual(sum(shares), 100.0, delta=0.01)

    def test_compute_rotation_synthetic(self):
        rotation = compute_rotation(tiny_data())
        narratives = indexed_narratives(rotation["narratives"])
        memecoins = narratives["memecoins"]
        defi = narratives["defi"]

        self.assertEqual(field(memecoins, "cg_volume", "cg_volume_usd"), 100.0)
        self.assertAlmostEqual(field(defi, "cg_share", "cg_share_pct"), 75.0)
        self.assertAlmostEqual(memecoins["inflow_ratio"], 0.75)
        self.assertIsNotNone(memecoins["rotation_score"])
        self.assertIsNotNone(defi["rotation_score"])
        self.assertAlmostEqual(
            sum(
                record["volume_share_pct"]
                for record in narratives.values()
                if record["volume_share_pct"] is not None
            ),
            100.0,
            delta=0.01,
        )

    def test_delta_share_tracks_volume_change(self):
        data = tiny_data()
        first = compute_rotation(copy.deepcopy(data))
        data["cg_markets"][0]["volume_24h_usd"] = 200.0
        second = compute_rotation(data, previous=copy.deepcopy(first))

        before = indexed_narratives(first["narratives"])["memecoins"]
        after = indexed_narratives(second["narratives"])["memecoins"]
        delta = after["delta_share_pp"]
        direction = after["volume_share_pct"] - before["volume_share_pct"]

        self.assertIsNotNone(delta)
        self.assertGreater(direction, 0)
        self.assertGreater(delta, 0)
        self.assertGreater(delta * direction, 0)

    def test_build_report(self):
        report = self.offline_report
        self.assertIsInstance(report["headline"], str)
        self.assertTrue(report["headline"].strip())
        self.assertGreaterEqual(len(report["findings"]), 4)

        for finding in report["findings"]:
            with self.subTest(finding=finding):
                self.assertTrue(finding["citation"])
                self.assertNotEqual(
                    finding["citation"], "sources listed in report citations"
                )

        ranked = report["ranked"]
        self.assertTrue(ranked)
        scores = [record["rotation_score"] for record in ranked]
        self.assertTrue(all(score is not None for score in scores))
        self.assertEqual(scores, sorted(scores, reverse=True))

        unscored = indexed_narratives(report["unscored"])
        self.assertIn("prediction", unscored)
        self.assertNotIn("stablecoins", unscored)

        pipeline_ranked = rank_narratives(copy.deepcopy(self.offline_rotation))
        pipeline_scores = [record["rotation_score"] for record in pipeline_ranked]
        self.assertTrue(all(score is not None for score in pipeline_scores))
        self.assertEqual(pipeline_scores, sorted(pipeline_scores, reverse=True))

    def test_partial_cg_missing_is_disclosed(self):
        data = tiny_data()
        data["cg_markets"] = []
        rotation = compute_rotation(data)
        report = build_report(rotation)
        self.assertEqual(report["data_quality"], "partial_cg_missing")
        self.assertTrue(report["headline"].startswith("Partial data (CoinGecko unavailable):"))
        self.assertTrue(any("not directly comparable" in note for note in report["method_notes"]))

    def test_full_coverage_quality(self):
        report = build_report(compute_rotation(tiny_data()))
        self.assertEqual(report["data_quality"], "full")
        self.assertFalse(report["headline"].startswith("Partial data"))

    def test_render_markdown(self):
        markdown = render_markdown(copy.deepcopy(self.offline_report))
        for text in (
            "# Solana Narrative Rotation Report",
            "## Ranked narratives",
            "## Findings",
            "## Sources",
            "CoinGecko",
        ):
            with self.subTest(text=text):
                self.assertIn(text, markdown)
        self.assertNotIn("None", markdown)

    def test_empty_data_is_reported_without_ranking(self):
        rotation = compute_rotation(empty_data())
        self.assertEqual(
            field(
                rotation["totals"],
                "combined_volume",
                "combined_volume_usd",
                "combined",
            ),
            0,
        )
        self.assertEqual(rank_narratives(rotation), [])

        report = build_report(rotation)
        self.assertEqual(report["ranked"], [])
        self.assertEqual(
            report["headline"],
            "Insufficient data to rank narratives in this snapshot.",
        )

    def test_compute_rotation_is_deterministic(self):
        first = compute_rotation(copy.deepcopy(self.offline_data))
        second = compute_rotation(copy.deepcopy(self.offline_data))
        first.pop("generated_at", None)
        second.pop("generated_at", None)

        self.assertEqual(
            json.dumps(first, sort_keys=True),
            json.dumps(second, sort_keys=True),
        )


if __name__ == "__main__":
    unittest.main()
