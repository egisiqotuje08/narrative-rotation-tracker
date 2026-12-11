try:
    from score import rank_narratives
except ImportError:
    from pipeline.score import rank_narratives

import math


def _num(x):
    """Return a finite float, or None when x is missing or not numeric."""
    if x is None:
        return None
    try:
        value = float(x)
    except (TypeError, ValueError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def _usd(x):
    value = _num(x)
    if value is None:
        return "—"
    if abs(value) >= 1_000_000_000:
        return f"${value / 1_000_000_000:,.2f}B"
    if abs(value) >= 1_000_000:
        return f"${value / 1_000_000:,.2f}M"
    return f"${value:,.0f}"


def _pct(x):
    value = _num(x)
    return "—" if value is None else f"{value:.2f}%"


def _score(x):
    value = _num(x)
    return "—" if value is None else f"{value:.1f}"


def _signed(x, suffix=""):
    value = _num(x)
    return "—" if value is None else f"{value:+.2f}{suffix}"


def _count(x):
    value = _num(x)
    return "—" if value is None else f"{value:,.0f}"


def _summary(n):
    keys = (
        "id",
        "name",
        "rotation_score",
        "volume_share_pct",
        "cg_share_pct",
        "cg_volume_usd",
        "gt_volume_usd",
        "momentum_24h",
        "momentum_7d",
        "breadth_pct",
        "inflow_ratio",
        "delta_share_pp",
        "delta_score",
        "token_count",
        "pool_count",
        "top_tokens",
        "top_pools",
        "components",
    )
    return {key: n.get(key) for key in keys}


def _citation_for(rotation, *source_names):
    requested = [str(source).strip().lower() for source in source_names]
    groups = {}

    for citation in rotation.get("citations", []):
        name = str(citation.get("name", ""))
        url = str(citation.get("url", ""))
        name_lower = name.lower()
        url_lower = url.lower()

        def matches(term):
            if term == "coingecko":
                return "coingecko" in url_lower or name_lower.startswith("cg_")
            if term == "geckoterminal":
                return "geckoterminal" in url_lower or name_lower.startswith("gt_")
            return bool(term) and (term in name_lower or term in url_lower)

        if not any(matches(term) for term in requested):
            continue

        if "/coins/markets" in url_lower:
            label = "CoinGecko /coins/markets (category=solana-ecosystem)"
        elif "/coins/categories" in url_lower:
            label = "CoinGecko /coins/categories"
        elif "/global" in url_lower:
            label = "CoinGecko /global"
        elif "trending_pools" in url_lower:
            label = "GeckoTerminal trending_pools"
        elif "new_pools" in url_lower:
            label = "GeckoTerminal new_pools"
        else:
            label = name

        if name_lower.startswith("gt_trending") or "trending_pools" in url_lower:
            key = ("pages", "gt_trending")
        elif name_lower.startswith("gt_new") or "new_pools" in url_lower:
            key = ("pages", "gt_new")
        else:
            key = ("citation", len(groups))

        if key not in groups:
            groups[key] = {"label": label, "citations": []}
        groups[key]["citations"].append(citation)

    entries = []
    for group in groups.values():
        citations = group["citations"]
        label = group["label"]
        if len(citations) > 1:
            label = f"{label} ({len(citations)} pages)"
        fetched_at = max(
            (str(citation.get("fetched_at") or "") for citation in citations),
            default="",
        )
        records = sum(citation.get("records", 0) or 0 for citation in citations)
        entries.append(f"{label}, fetched {fetched_at}, {_count(records)} records")

    return "; ".join(entries) or "sources listed in report citations"

def build_report(rotation) -> dict:
    narratives = rotation.get("narratives") or []
    scored = [
        n for n in narratives
        if _num(n.get("rotation_score")) is not None
    ]
    scored.sort(key=lambda n: _num(n.get("rotation_score")), reverse=True)

    ranked = [_summary(n) for n in scored]
    rotating_in = ranked[:3]
    rotating_in_ids = {item.get("id") for item in rotating_in}
    rotating_out = [
        _summary(n)
        for n in sorted(scored, key=lambda n: _num(n.get("rotation_score")))
        if n.get("id") not in rotating_in_ids
    ][:3]

    unscored = []
    for narrative in narratives:
        if narrative.get("rotation") is not True or _num(narrative.get("rotation_score")) is not None:
            continue
        inactive = (
            _num(narrative.get("token_count")) == 0
            and _num(narrative.get("pool_count")) == 0
        )
        unscored.append({
            "id": narrative.get("id"),
            "name": narrative.get("name"),
            "reason": (
                "no observed activity in this snapshot"
                if inactive else "insufficient component data"
            ),
        })

    excluded_context = [
        {
            "id": n.get("id"),
            "name": n.get("name"),
            "cg_share_pct": n.get("cg_share_pct"),
            "volume_usd": n.get("volume_usd"),
        }
        for n in narratives
        if n.get("rotation") is False
    ]

    findings = []
    source_names = ("CoinGecko", "GeckoTerminal")

    if scored:
        top = scored[0]
        components = top.get("components") or {}
        component_text = ", ".join(
            f"{key}: {_score(components.get(key))}"
            for key in ("share", "momentum", "breadth", "inflow")
        )
        findings.append({
            "claim": (
                f"{top.get('name', 'Unknown')} leads the rotation "
                f"with a score of {_score(top.get('rotation_score'))}."
            ),
            "evidence": (
                f"Components — {component_text}; activity share "
                f"{_pct(top.get('volume_share_pct'))}."
            ),
            "citation": _citation_for(rotation, *source_names),
        })

        share_candidates = [
            n for n in scored if _num(n.get("volume_share_pct")) is not None
        ]
        if share_candidates:
            largest = max(
                share_candidates, key=lambda n: _num(n.get("volume_share_pct"))
            )
            findings.append({
                "claim": (
                    f"{largest.get('name', 'Unknown')} has the largest "
                    f"activity share at {_pct(largest.get('volume_share_pct'))}."
                ),
                "evidence": (
                    f"CoinGecko volume {_usd(largest.get('cg_volume_usd'))} "
                    f"and GeckoTerminal volume {_usd(largest.get('gt_volume_usd'))}; "
                    f"{_count(largest.get('token_count'))} tokens and "
                    f"{_count(largest.get('pool_count'))} pools."
                ),
                "citation": _citation_for(rotation, *source_names),
            })

        momentum_candidates = [
            n for n in scored if _num(n.get("momentum_24h")) is not None
        ]
        if momentum_candidates:
            leader = max(
                momentum_candidates, key=lambda n: _num(n.get("momentum_24h"))
            )
            evidence = f"24-hour momentum is {_pct(leader.get('momentum_24h'))}."
            pools = leader.get("top_pools") or []
            if pools:
                pool = pools[0]
                pool_change = _num(pool.get("change_h24_pct"))
                if pool_change is not None and pool_change > 100:
                    pool_name = pool.get("name") or pool.get("dex_id") or "top pool"
                    evidence += (
                        f" Volume-weighted momentum is lifted by {pool_name} at "
                        f"{_pct(pool_change)} 24h; treat the level, not just the "
                        f"rank, with care."
                    )
            evidence += (
                " Momentum blends CoinGecko token changes with GeckoTerminal "
                "pool changes; an asset active in both venues contributes in "
                "both, which can concentrate the numerator — the score "
                "component clamps at ±20%."
            )
            findings.append({
                "claim": (
                    f"{leader.get('name', 'Unknown')} leads 24-hour momentum "
                    f"at {_pct(leader.get('momentum_24h'))}."
                ),
                "evidence": evidence,
                "citation": _citation_for(rotation, "CoinGecko", "GeckoTerminal"),
            })

    launch_velocity = rotation.get("launch_velocity") or []
    launch_candidates = [
        item for item in launch_velocity
        if _num(item.get("new_pools")) is not None
    ]
    if launch_candidates:
        launch_leader = max(
            launch_candidates, key=lambda item: _num(item.get("new_pools"))
        )
        dex_name = launch_leader.get("name") or launch_leader.get("dex_id") or "Unknown DEX"
        findings.append({
            "claim": f"{dex_name} leads launch velocity.",
            "evidence": (
                f"{_count(launch_leader.get('new_pools'))} new pools; "
                f"{_pct(launch_leader.get('share_pct'))} share."
            ),
            "citation": _citation_for(rotation, "GeckoTerminal"),
        })

    breadth_candidates = [
        n for n in scored if _num(n.get("breadth_pct")) is not None
    ]
    if breadth_candidates:
        broadest = max(breadth_candidates, key=lambda n: _num(n.get("breadth_pct")))
        narrowest = min(breadth_candidates, key=lambda n: _num(n.get("breadth_pct")))
        findings.append({
            "claim": "Narrative breadth varies across the ranked set.",
            "evidence": (
                f"Highest: {broadest.get('name', 'Unknown')} at "
                f"{_pct(broadest.get('breadth_pct'))}; lowest: "
                f"{narrowest.get('name', 'Unknown')} at "
                f"{_pct(narrowest.get('breadth_pct'))}."
            ),
            "citation": _citation_for(rotation, *source_names),
        })

    unclassified = next(
        (
            n for n in narratives
            if "unclassified" in str(n.get("id") or "").casefold()
            or "unclassified" in str(n.get("name") or "").casefold()
        ),
        None,
    )
    if unclassified is not None:
        findings.append({
            "claim": "Unclassified activity is reported separately from ranked narratives.",
            "evidence": (
                f"Share {_pct(unclassified.get('volume_share_pct'))}; "
                f"{_count(unclassified.get('token_count'))} tokens and "
                f"{_count(unclassified.get('pool_count'))} pools."
            ),
            "citation": _citation_for(rotation, *source_names),
        })

    delta_candidates = [
        n for n in scored if _num(n.get("delta_share_pp")) is not None
    ]
    if delta_candidates:
        gainer = max(delta_candidates, key=lambda n: _num(n.get("delta_share_pp")))
        loser = min(delta_candidates, key=lambda n: _num(n.get("delta_share_pp")))
        findings.append({
            "claim": "Narrative activity shares changed since the previous snapshot.",
            "evidence": (
                f"Biggest gainer: {gainer.get('name', 'Unknown')} "
                f"({_signed(gainer.get('delta_share_pp'), ' pp')}); biggest loser: "
                f"{loser.get('name', 'Unknown')} "
                f"({_signed(loser.get('delta_share_pp'), ' pp')})."
            ),
            "citation": _citation_for(rotation, *source_names),
        })

    if scored:
        top = scored[0]
        bottom = scored[-1]
        share_candidates = [
            n for n in scored if _num(n.get("volume_share_pct")) is not None
        ]
        largest = (
            max(share_candidates, key=lambda n: _num(n.get("volume_share_pct")))
            if share_candidates else None
        )
        largest_name = largest.get("name", "Unknown") if largest else "Unknown"
        largest_share = _pct(largest.get("volume_share_pct")) if largest else "—"
        headline = (
            f"Rotation favors {top.get('name', 'Unknown')} "
            f"(score {_score(top.get('rotation_score'))}) while "
            f"{bottom.get('name', 'Unknown')} lags "
            f"(score {_score(bottom.get('rotation_score'))}); "
            f"{largest_name} holds the largest activity share at {largest_share}."
        )
        delta = _num(top.get("delta_share_pp"))
        if delta is not None:
            headline += (
                f" {top.get('name', 'Unknown')} share moved "
                f"{_signed(delta, ' pp')} since the previous snapshot."
            )
    else:
        headline = "Insufficient data to rank narratives in this snapshot."

    totals = rotation.get("totals") or {}
    cg = totals.get("cg_tokens") or 0
    gt = totals.get("gt_pools") or 0
    method_notes = list(rotation.get("method_notes") or [])

    if cg > 0 and gt > 0:
        data_quality = "full"
    elif cg == 0 and gt > 0:
        data_quality = "partial_cg_missing"
        headline = "Partial data (CoinGecko unavailable): " + headline
        method_notes.append(
            "CoinGecko was unavailable for this snapshot (rate limit or outage); "
            "scores are computed from GeckoTerminal onchain pools only and are "
            "not directly comparable with full-coverage snapshots."
        )
    elif gt == 0 and cg > 0:
        data_quality = "partial_gt_missing"
        headline = "Partial data (GeckoTerminal unavailable): " + headline
        method_notes.append(
            "GeckoTerminal was unavailable for this snapshot; scores are "
            "computed from CoinGecko market data only and are not directly "
            "comparable with full-coverage snapshots."
        )
    else:
        data_quality = "empty"

    return {
        "data_quality": data_quality,
        "title": "Solana Narrative Rotation Report",
        "generated_at": rotation.get("generated_at"),
        "mode": rotation.get("mode"),
        "headline": headline,
        "rotating_in": rotating_in,
        "rotating_out": rotating_out,
        "ranked": ranked,
        "unscored": unscored,
        "excluded_context": excluded_context,
        "launch_velocity": rotation.get("launch_velocity") or [],
        "category_context": rotation.get("category_context") or [],
        "totals": rotation.get("totals") or {},
        "findings": findings,
        "citations": rotation.get("citations") or [],
        "method_notes": method_notes,
    }
def _md_text(value):
    if value is None or value == "":
        return "—"
    return str(value)


def _md_cell(value):
    return _md_text(value).replace("\n", " ").replace("|", r"\|")


def _md_table(headers, rows):
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    lines.extend("| " + " | ".join(_md_cell(value) for value in row) + " |" for row in rows)
    return lines


def _md_rotation_block(summary):
    name = _md_text(summary.get("name"))
    lines = [f"### {name} — score {_score(summary.get('rotation_score'))}"]

    components = summary.get("components") or {}
    lines.append(
        "Components: "
        f"share {_score(components.get('share'))} · "
        f"momentum {_score(components.get('momentum'))} · "
        f"breadth {_score(components.get('breadth'))} · "
        f"inflow {_score(components.get('inflow'))}"
    )

    tokens = summary.get("top_tokens") or []
    token_items = []
    for token in tokens[:5]:
        token_items.append(
            f"{_md_text(token.get('symbol'))} "
            f"({_signed(token.get('change_24h_pct'), '%')} 24h)"
        )
    if token_items:
        lines.append("Top tokens: " + ", ".join(token_items))

    pools = summary.get("top_pools") or []
    pool_items = []
    for pool in pools[:5]:
        pool_items.append(
            f"{_md_text(pool.get('name'))} "
            f"({_md_text(pool.get('dex_id'))}, "
            f"{_signed(pool.get('change_h24_pct'), '%')} 24h)"
        )
    if pool_items:
        lines.append("Top pools: " + ", ".join(pool_items))

    return lines


def render_markdown(report: dict) -> str:
    totals = report.get("totals") or {}
    lines = [
        f"# {_md_text(report.get('title'))}",
        "",
        (
            f"Generated {_md_text(report.get('generated_at'))} · "
            f"mode: {_md_text(report.get('mode'))} · "
            f"CG tokens: {int(_num(totals.get('cg_tokens'))) if _num(totals.get('cg_tokens')) is not None else '—'} · "
            f"GT pools: {int(_num(totals.get('gt_pools'))) if _num(totals.get('gt_pools')) is not None else '—'} · "
            f"combined activity volume: {_usd(totals.get('combined_volume_usd'))}"
        ),
        "",
        f"**{_md_text(report.get('headline'))}**",
        "",
        "## Ranked narratives",
    ]

    ranked_rows = []
    for index, summary in enumerate(report.get("ranked") or [], start=1):
        delta_share = summary.get("delta_share_pp")
        ranked_rows.append([
            index,
            summary.get("name"),
            _score(summary.get("rotation_score")),
            _pct(summary.get("volume_share_pct")),
            _pct(summary.get("cg_share_pct")),
            _pct(summary.get("momentum_24h")),
            _pct(summary.get("momentum_7d")),
            _pct(summary.get("breadth_pct")),
            _pct(summary.get("inflow_ratio") * 100 if summary.get("inflow_ratio") is not None else None),
            _signed(delta_share, " pp") if delta_share is not None else "—",
        ])
    lines.extend(_md_table(
        ["#", "Narrative", "Score", "Share", "CG share", "Mom 24h", "Mom 7d", "Breadth", "Inflow", "Δshare pp."],
        ranked_rows,
    ))

    for section, key in (("Rotating in", "rotating_in"), ("Rotating out", "rotating_out")):
        lines.extend(["", f"## {section}"])
        for summary in report.get(key) or []:
            lines.append("")
            lines.extend(_md_rotation_block(summary))

    unscored = report.get("unscored") or []
    if unscored:
        lines.extend(["", "## Not scored"])
        lines.extend(
            f"- {_md_text(item.get('name'))}: {_md_text(item.get('reason'))}"
            for item in unscored
        )

    excluded = report.get("excluded_context") or []
    if excluded:
        lines.extend([
            "",
            "## Excluded from rotation",
            "Stablecoins and base assets are context, not rotation.",
        ])
        for item in excluded:
            lines.append(
                f"- {_md_text(item.get('name'))} — CG share: "
                f"{_pct(item.get('cg_share_pct'))}; volume: {_usd(item.get('volume_usd'))}"
            )

    lines.extend(["", "## Launch velocity"])
    launch_rows = [
        [
            item.get("name"),
            item.get("kind"),
            _count(item.get("new_pools")),
            _pct(item.get("share_pct")),
            _count(item.get("trending_pools")),
        ]
        for item in report.get("launch_velocity") or []
    ]
    lines.extend(_md_table(
        ["DEX", "Kind", "New pools", "Share", "Trending pools"],
        launch_rows,
    ))

    lines.extend([
        "",
        "## Category context (CoinGecko, global)",
        "These CoinGecko categories are global (all chains), shown as macro context only.",
    ])
    category_rows = [
        [
            item.get("name"),
            _usd(item.get("market_cap_usd")),
            _usd(item.get("volume_24h_usd")),
            _pct(item.get("change_24h_pct")),
        ]
        for item in report.get("category_context") or []
    ]
    lines.extend(_md_table(
        ["Category", "Market cap", "Volume 24h", "Change 24h"],
        category_rows,
    ))

    lines.extend(["", "## Findings"])
    for index, finding in enumerate(report.get("findings") or [], start=1):
        lines.append(
            f"{index}. **{_md_text(finding.get('claim'))}** — "
            f"{_md_text(finding.get('evidence'))} "
            f"_{_md_text(finding.get('citation'))}_"
        )

    lines.extend(["", "## Method & limits"])
    lines.extend(f"- {_md_text(note)}" for note in report.get("method_notes") or [])

    lines.extend(["", "## Sources"])
    source_rows = [
        [
            item.get("name"),
            _count(item.get("records")),
            item.get("fetched_at"),
            item.get("mode"),
            item.get("url"),
        ]
        for item in report.get("citations") or []
    ]
    lines.extend(_md_table(
        ["Source", "Records", "Fetched", "Mode", "URL"],
        source_rows,
    ))

    lines.extend([
        "",
        "Data: CoinGecko API + GeckoTerminal (CoinGecko onchain). Generated by Narrative Rotation Tracker.",
    ])
    return "\n".join(lines).rstrip() + "\n"
