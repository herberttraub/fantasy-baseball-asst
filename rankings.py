"""Loads/caches pre-computed rankings; exposes get_top_available()."""

import os
import re
import logging
import unicodedata
import pandas as pd

logger = logging.getLogger(__name__)

_rankings: pd.DataFrame = pd.DataFrame()
_rankings_normalized: pd.Series = pd.Series(dtype=str)  # normalized name index


def _normalize(name: str) -> str:
    """Lowercase, strip accents, remove punctuation/suffixes for fuzzy matching."""
    # Decompose accented chars and drop combining marks
    name = unicodedata.normalize("NFD", name)
    name = "".join(c for c in name if unicodedata.category(c) != "Mn")
    name = name.lower()
    # Remove suffixes and punctuation
    name = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", name)
    name = re.sub(r"[^a-z\s]", "", name)
    return re.sub(r"\s+", " ", name).strip()


def _rebuild_normalized_index() -> None:
    global _rankings_normalized
    if not _rankings.empty:
        _rankings_normalized = _rankings["name"].apply(_normalize)


def load(scored_players: pd.DataFrame, cache_path: str = "player_rankings.csv") -> None:
    global _rankings
    _rankings = scored_players.copy()
    _rebuild_normalized_index()
    if not _rankings.empty:
        _rankings.to_csv(cache_path, index=False)
        logger.info(f"Rankings saved to {cache_path} ({len(_rankings)} players)")


def load_from_csv(cache_path: str = "player_rankings.csv") -> bool:
    global _rankings
    if not os.path.exists(cache_path):
        return False
    _rankings = pd.read_csv(cache_path)
    _rebuild_normalized_index()
    logger.info(f"Rankings loaded from CSV: {len(_rankings)} players")
    return True


def get_top_available(n: int, drafted_ids: set, drafted_names: set = None, position_filter: str = None) -> pd.DataFrame:
    """
    Return top N available players (not in drafted_ids or drafted_names).
    drafted_names should be a set of lowercase player names.
    """
    if _rankings.empty:
        return pd.DataFrame()

    available = _rankings[~_rankings["player_id"].isin(drafted_ids)]

    # Filter by normalized name (handles accents, Jr., etc.)
    if drafted_names:
        normalized_drafted = {_normalize(n) for n in drafted_names}
        mask = _rankings_normalized.reindex(available.index).isin(normalized_drafted)
        available = available[~mask]

    if position_filter:
        # Filter to players who can play the given position
        available = available[available["positions"].str.contains(position_filter, na=False)]

    return available.head(n).reset_index(drop=True)


def get_player_by_name(name: str) -> pd.Series | None:
    """Find a player by (fuzzy) name match."""
    if _rankings.empty:
        return None
    name_lower = name.lower()
    mask = _rankings["name"].str.lower().str.contains(name_lower, na=False)
    matches = _rankings[mask]
    if matches.empty:
        return None
    return matches.iloc[0]


def is_loaded() -> bool:
    return not _rankings.empty
