"""Pulls 2025 MLB batting/pitching + Statcast data via pybaseball. Caches to pkl."""

import os
import pickle
import logging
import pandas as pd
import pybaseball

logger = logging.getLogger(__name__)

SEASON = 2025
STATCAST_START = "2025-03-28"
STATCAST_END = "2025-10-01"


def fetch_2025_stats(cache_path: str = "stats_cache.pkl", force_refresh: bool = False) -> dict:
    """
    Fetch all 2025 stats. Returns dict with keys:
      'batting', 'pitching', 'statcast_batter', 'statcast_pitcher'
    Uses cached pkl if available (and force_refresh is False).
    """
    if not force_refresh and os.path.exists(cache_path):
        logger.info(f"Loading stats from cache: {cache_path}")
        with open(cache_path, "rb") as f:
            return pickle.load(f)

    logger.info("Fetching 2025 stats from pybaseball (this may take a few minutes)...")
    pybaseball.cache.enable()

    stats = {}

    print("  Fetching 2025 batting stats (FanGraphs)...")
    try:
        batting = pybaseball.batting_stats(SEASON, qual=50)
        stats["batting"] = batting
        print(f"  -> {len(batting)} batters loaded")
    except Exception as e:
        logger.error(f"Failed to fetch batting stats: {e}")
        stats["batting"] = pd.DataFrame()

    print("  Fetching 2025 pitching stats (FanGraphs)...")
    try:
        pitching = pybaseball.pitching_stats(SEASON, qual=20)
        stats["pitching"] = pitching
        print(f"  -> {len(pitching)} pitchers loaded")
    except Exception as e:
        logger.error(f"Failed to fetch pitching stats: {e}")
        stats["pitching"] = pd.DataFrame()

    print("  Fetching 2025 Statcast batter data (may be large)...")
    try:
        sc_bat = pybaseball.statcast_batter_exitvelo_barrels(SEASON)
        stats["statcast_batter"] = sc_bat
        print(f"  -> {len(sc_bat)} Statcast batter rows loaded")
    except Exception as e:
        logger.warning(f"Statcast batter fetch failed: {e}. Using empty DataFrame.")
        stats["statcast_batter"] = pd.DataFrame()

    print("  Fetching 2025 Statcast pitcher data...")
    try:
        sc_pit = pybaseball.statcast_pitcher_exitvelo_barrels(SEASON)
        stats["statcast_pitcher"] = sc_pit
        print(f"  -> {len(sc_pit)} Statcast pitcher rows loaded")
    except Exception as e:
        logger.warning(f"Statcast pitcher fetch failed: {e}. Using empty DataFrame.")
        stats["statcast_pitcher"] = pd.DataFrame()

    # Cache to disk
    with open(cache_path, "wb") as f:
        pickle.dump(stats, f)
    logger.info(f"Stats cached to {cache_path}")

    return stats


def get_batting_df(stats: dict) -> pd.DataFrame:
    return stats.get("batting", pd.DataFrame())


def get_pitching_df(stats: dict) -> pd.DataFrame:
    return stats.get("pitching", pd.DataFrame())


def get_statcast_batter_df(stats: dict) -> pd.DataFrame:
    return stats.get("statcast_batter", pd.DataFrame())


def get_statcast_pitcher_df(stats: dict) -> pd.DataFrame:
    return stats.get("statcast_pitcher", pd.DataFrame())
