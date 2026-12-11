"""Narrative taxonomy and explicit classification rules for Solana market data.

Assignments are auditable: CoinGecko tokens use an explicit coin-id map, and
GeckoTerminal pools use an explicit DEX-origin rule or conservative keyword
rules. The keyword rules intentionally favor precision over coverage, and the
launchpad-origin rule treats pools from memecoin launchpads as memecoins even
when their names do not contain memecoin keywords. Unclassified is expected to
remain large in the long tail; it is preferable to guessing.
"""

import re


NARRATIVES: dict[str, dict[str, str | bool]] = {
    "ai-agents": {
        "name": "AI Agents",
        "blurb": "Projects in this category build AI agents or tools and infrastructure for autonomous agents.",
        "rotation": True,
    },
    "memecoins": {
        "name": "Memecoins",
        "blurb": "This category contains tokens primarily organized around memes, internet culture, or viral communities.",
        "rotation": True,
    },
    "defi": {
        "name": "DeFi",
        "blurb": "This category contains decentralized exchanges, perpetuals, lending, and other onchain financial applications.",
        "rotation": True,
    },
    "liquid-staking": {
        "name": "Liquid Staking & Restaking",
        "blurb": "This category contains staking and restaking protocols and tokens representing staked assets.",
        "rotation": True,
    },
    "depin": {
        "name": "DePIN",
        "blurb": "This category contains decentralized networks that provide computing, connectivity, storage, or other real-world infrastructure.",
        "rotation": True,
    },
    "rwa-payments": {
        "name": "RWA & Tokenized Assets",
        "blurb": "This category contains tokenized real-world assets, including securities, commodities, and payment-focused projects.",
        "rotation": True,
    },
    "gaming": {
        "name": "Gaming",
        "blurb": "This category contains games, gaming ecosystems, and tokens chiefly associated with gaming.",
        "rotation": True,
    },
    "prediction": {
        "name": "Prediction Markets",
        "blurb": "This category contains markets or applications for wagering on and forecasting future outcomes.",
        "rotation": True,
    },
    "infra-oracles": {
        "name": "Infrastructure & Oracles",
        "blurb": "This category contains blockchain infrastructure, interoperability, and oracle services.",
        "rotation": True,
    },
    "launchpad-infra": {
        "name": "Launchpad Infrastructure",
        "blurb": "This category contains token launch platforms and infrastructure used to create or launch tokens.",
        "rotation": True,
    },
    "stablecoins": {
        "name": "Stablecoins",
        "blurb": "This category contains tokens designed to track the value of a fiat currency or other stable reference asset.",
        "rotation": False,
    },
    "base-assets": {
        "name": "Base & Wrapped Assets",
        "blurb": "This category contains native layer-one or layer-two assets and wrapped or bridged representations of them.",
        "rotation": False,
    },
    "unclassified": {
        "name": "Unclassified Long Tail",
        "blurb": "This category contains tokens that cannot be assigned confidently using the explicit rules in this module.",
        "rotation": True,
    },
}


# Explicit CoinGecko coin-id assignments. Omitted ids intentionally fall back
# to "unclassified" rather than being inferred from a ticker or name.
TOKEN_NARRATIVE: dict[str, str] = {
    "tether": "stablecoins",
    "atlantis-usd": "stablecoins",
    "agora-dollar": "stablecoins",
    "usd-coin": "stablecoins",
    "solana": "base-assets",
    "usd1-wlfi": "stablecoins",
    "coinbase-wrapped-btc": "base-assets",
    "usds": "stablecoins",
    "global-dollar": "stablecoins",
    "wrapped-solana": "base-assets",
    "chainlink": "infra-oracles",
    "starknet": "base-assets",
    "ethena": "defi",
    "wrapped-bitcoin": "base-assets",
    "paypal-usd": "stablecoins",
    "aave": "defi",
    "pax-gold": "rwa-payments",
    "injective-protocol": "base-assets",
    "official-trump": "memecoins",
    "apecoin": "gaming",
    "pump-fun": "launchpad-infra",
    "ethena-usde": "stablecoins",
    "euro-coin": "stablecoins",
    "pudgy-penguins": "memecoins",
    "jupiter-exchange-solana": "defi",
    "dogwifcoin": "memecoins",
    "jito-governance-token": "liquid-staking",
    "grass": "depin",
    "render-token": "depin",
    "bonk": "memecoins",
    "pyth-network": "infra-oracles",
    "raydium": "defi",
    "jito-staked-sol": "liquid-staking",
    "virtual-protocol": "ai-agents",
    "act-i-the-ai-prophecy": "ai-agents",
    "solayer": "liquid-staking",
    "gala": "gaming",
    "peanut-the-squirrel": "memecoins",
    "bybit-staked-sol": "liquid-staking",
    "fartcoin": "memecoins",
    "zebec-network": "rwa-payments",
    "orca": "defi",
    "wormhole": "infra-oracles",
    "jelly-my-jelly": "memecoins",
    "lombard-staked-btc": "liquid-staking",
    "bio-protocol": "launchpad-infra",
    "useless-3": "memecoins",
    "jupiter-perpetuals-liquidity-provider-token": "defi",
    "ethena-staked-usde": "stablecoins",
    "meteora": "defi",
    "zerebro": "ai-agents",
    "aethir": "depin",
    "nvidia-xstock": "rwa-payments",
    "tesla-xstock": "rwa-payments",
    "sp500-xstock": "rwa-payments",
    "spacex-xstocks": "rwa-payments",
    "coinbase-xstock": "rwa-payments",
    "alphabet-xstock": "rwa-payments",
    "robinhood-xstock": "rwa-payments",
    "circle-xstock": "rwa-payments",
    "ishares-china-large-cap-etf-ondo-tokenized": "rwa-payments",
    "alphabet-class-a-ondo-tokenized-stock": "rwa-payments",
    "spdr-s-p-500-etf-ondo-tokenized-etf": "rwa-payments",
    "micron-technology-backpack-securities": "rwa-payments",
    "spacex-backpack-securities": "rwa-payments",
    "portal-2": "gaming",
    "sushi": "defi",
    "woo-network": "defi",
    "coin98": "defi",
    "soon-2": "infra-oracles",
    "zama": "infra-oracles",
    "connect-token-wct": "infra-oracles",
    "rif-token": "infra-oracles",
    "bless-2": "depin",
    "fight-2": "memecoins",
    "punch-2": "memecoins",
}


TOKEN_NARRATIVE_EXTRA = {
    "sofiusd": "stablecoins",
    "societe-generale-forge-eurcv": "stablecoins",
    "re-protocol-reusd": "stablecoins",
    "usdgo": "stablecoins",
    "blockchain-usd": "stablecoins",
    "open-usd": "stablecoins",
    "straitsx-xusd": "stablecoins",
    "zar-universal": "stablecoins",
    "wrapped-btc-wormhole": "base-assets",
    "ethereum-wormhole": "base-assets",
    "wormhole-bridged-hype": "base-assets",
    "omnibridge-bridged-zcash-solana": "base-assets",
    "zetachain": "base-assets",
    "gatechain-token": "base-assets",
    "ordinals": "base-assets",
    "ondo-us-dollar-yield": "rwa-payments",
    "pancakeswap-token": "defi",
    "world-liberty-financial": "defi",
    "tensor": "defi",
    "chiliz": "gaming",
    "basic-attention-token": "infra-oracles",
    "bubblemaps": "infra-oracles",
    "io": "depin",
}

TOKEN_NARRATIVE.update(TOKEN_NARRATIVE_EXTRA)


def classify_cg_token(coin_id: str) -> str:
    """Return the explicit narrative assignment for a CoinGecko coin id."""
    return TOKEN_NARRATIVE.get(coin_id, "unclassified")


DEX_LAUNCHPAD: dict[str, dict[str, str]] = {
    "pump-fun": {"name": "Pump.fun", "kind": "memecoin-launchpad"},
    "pumpswap": {"name": "PumpSwap", "kind": "memecoin-launchpad"},
    "raydium": {"name": "Raydium", "kind": "amm"},
    "raydium-clmm": {"name": "Raydium CLMM", "kind": "amm"},
    "orca": {"name": "Orca", "kind": "amm"},
    "meteora": {"name": "Meteora", "kind": "amm"},
    "meteora-damm-v2": {"name": "Meteora DAMM v2", "kind": "amm"},
    "meteora-dbc": {"name": "Meteora DBC", "kind": "amm"},
}


# Checked in order. Tokens are matched as whole alphanumeric units rather
# than substrings, so, for example, "ai" does not match "chain".
KEYWORD_RULES: list[tuple[str, list[str]]] = [
    ("ai-agents", ["ai", "agent", "agents", "gpt", "neural", "robot"]),
    ("gaming", ["game", "games", "quest", "arena", "racing"]),
    ("prediction", ["bet", "bets", "betting", "predict", "prediction", "odds", "market"]),
]


def _word_tokens(value: str) -> set[str]:
    """Split text into lowercase alphanumeric tokens for conservative matching."""
    return set(re.findall(r"[a-z0-9]+", value.lower()))


def classify_gt_pool(pool: dict) -> str:
    """Classify a normalized GeckoTerminal pool using explicit rules."""
    dex_id = str(pool.get("dex_id") or "").lower()
    dex = DEX_LAUNCHPAD.get(dex_id)

    # Launchpad origin is the narrative signal: pools created on these
    # memecoin-focused launchpads are classified as memecoins regardless of name.
    if dex is not None and dex["kind"] == "memecoin-launchpad":
        return "memecoins"

    text = " ".join(
        str(pool.get(key) or "")
        for key in ("base_name", "base_symbol", "name")
    )
    tokens = _word_tokens(text)

    for narrative_id, keywords in KEYWORD_RULES:
        for keyword in keywords:
            if keyword not in tokens:
                continue
            # "market" by itself is too broad; it is meaningful here only
            # alongside explicit betting or prediction language.
            if keyword == "market" and not tokens.intersection(
                {"bet", "bets", "betting", "predict", "prediction"}
            ):
                continue
            return narrative_id

    return "unclassified"


def narrative_name(narrative_id: str) -> str:
    """Return the display name for a narrative, or the id if it is unknown."""
    narrative = NARRATIVES.get(narrative_id)
    return str(narrative["name"]) if narrative is not None else narrative_id
