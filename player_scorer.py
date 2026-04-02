"""
Computes per-category z-score composite rankings for batters and pitchers.
Scores against this league's exact categories + ABS adjustment + upside tags.
"""

import logging
import numpy as np
import pandas as pd
from scipy.stats import zscore
from abs_adjustment import compute_abs_adjustment, abs_flag

logger = logging.getLogger(__name__)

# --- Batting category config ---
# (column_name, direction: +1 normal, -1 negate, weight_multiplier)
BATTING_CATS = [
    ("R",    +1, 1.0),
    ("H",    +1, 1.0),
    ("HR",   +1, 1.0),
    ("RBI",  +1, 1.0),
    ("SB",   +1, 1.0),
    ("BB",   +1, 1.0),
    ("SO",   -1, 1.0),   # strikeouts penalized (FanGraphs column is SO or K)
    ("SLG",  +1, 1.0),
    # Rare events — 10x weight multiplier before z-scoring (proxies: no direct stat)
    # CYC (cycles) and SLAM (grand slams) are rare; use IBB as proxy for SLAM discipline
    # These will be near-zero for most players so 10x brings them into range
]

# Batting advanced signals (bonus z-scores, not direct categories)
BATTING_ADVANCED = [
    ("xwOBA", +1, 1.3),
    ("Barrel%", +1, 1.2),
]

# --- Pitching category config ---
PITCHING_CATS = [
    ("IP",   +1, 1.0),
    ("CG",   +1, 1.0),
    ("SV",   +1, 1.0),
    ("HLD",  +1, 1.0),
    ("ERA",  -1, 1.0),   # lower is better
    ("K/9",  +1, 1.0),
    ("H/9",  -1, 1.0),   # lower is better
    ("BB/9", -1, 1.0),   # lower is better
    ("QS",   +1, 1.0),
    # NH (no-hitters) — no reliable stat column; skip
]

# Pitching advanced signals
PITCHING_ADVANCED = [
    ("xFIP",  -1, 1.3),  # lower is better
    ("SIERA", -1, 1.2),  # lower is better
]

# Column name aliases (FanGraphs sometimes uses different names)
COL_ALIASES = {
    "SO": ["SO", "K", "Ks"],
    "K/9": ["K/9", "K_9"],
    "H/9": ["H/9", "H_9"],
    "BB/9": ["BB/9", "BB_9"],
    "xwOBA": ["xwOBA", "xwoba"],
    "Barrel%": ["Barrel%", "Barrels%", "Brl%"],
    "HLD": ["HLD", "Holds", "H"],  # "H" is also hits — check context
    "QS": ["QS", "Quality Starts"],
    "xFIP": ["xFIP"],
    "SIERA": ["SIERA"],
}


def _resolve_col(df: pd.DataFrame, col: str) -> str | None:
    """Return the actual column name in df matching col (with aliases)."""
    if col in df.columns:
        return col
    for alias in COL_ALIASES.get(col, []):
        if alias in df.columns:
            return alias
    return None


def _safe_zscore(series: pd.Series) -> pd.Series:
    """Z-score a series, returning zeros if std is zero."""
    if series.std() == 0:
        return pd.Series(np.zeros(len(series)), index=series.index)
    return pd.Series(zscore(series.fillna(series.median()), nan_policy="omit"), index=series.index)


def _age_adjustment(age) -> float:
    """Peak age curve: +0.1 for 24-27, -0.1 for 32+."""
    try:
        a = int(age)
        if 24 <= a <= 27:
            return 0.1
        if a >= 32:
            return -0.1
    except (TypeError, ValueError):
        pass
    return 0.0


def score_batters(batting_df: pd.DataFrame, statcast_df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute composite z-score for each batter. Returns DataFrame with:
    player_id, name, team, positions, composite_score, abs_adj, abs_flag, upside_flag
    + per-category z-scores
    """
    if batting_df.empty:
        return pd.DataFrame()

    df = batting_df.copy()

    # Merge Statcast if both DataFrames share a player_id column
    if not statcast_df.empty and "player_id" in statcast_df.columns and "player_id" in df.columns:
        sc_cols = ["player_id"] + [c for c in ["xwOBA", "Barrel%", "O-Swing%", "BB%"] if c in statcast_df.columns]
        df = df.merge(statcast_df[sc_cols].drop_duplicates("player_id"),
                      on="player_id", how="left", suffixes=("", "_sc"))

    z_cols = {}

    # Core batting categories
    for col, direction, weight in BATTING_CATS:
        actual = _resolve_col(df, col)
        if actual is None:
            logger.debug(f"Batting column '{col}' not found, skipping.")
            z_cols[f"z_{col}"] = pd.Series(np.zeros(len(df)), index=df.index)
            continue
        z = _safe_zscore(df[actual]) * direction * weight
        z_cols[f"z_{col}"] = z

    # Advanced signals
    for col, direction, weight in BATTING_ADVANCED:
        actual = _resolve_col(df, col)
        if actual is None:
            z_cols[f"z_{col}"] = pd.Series(np.zeros(len(df)), index=df.index)
            continue
        z = _safe_zscore(df[actual]) * direction * weight
        z_cols[f"z_{col}"] = z

    z_df = pd.DataFrame(z_cols, index=df.index)
    composite = z_df.sum(axis=1)

    # ABS adjustment
    abs_adjs = []
    abs_flags = []
    for _, row in df.iterrows():
        row_dict = row.to_dict()
        adj = compute_abs_adjustment(row_dict, "batter")
        abs_adjs.append(adj)
        abs_flags.append(abs_flag(adj))

    composite = composite + pd.Series(abs_adjs, index=df.index)

    # Age adjustment
    age_adjs = []
    for _, row in df.iterrows():
        age_adjs.append(_age_adjustment(row.get("Age", 0)))
    composite = composite + pd.Series(age_adjs, index=df.index)

    # Upside flag
    upside_flags = []
    for i, (_, row) in enumerate(df.iterrows()):
        flag = age_adjs[i] > 0
        upside_flags.append("UPSIDE" if flag else "")

    # Resolve name columns
    name_col = next((c for c in ["Name", "name", "PlayerName", "player_name"] if c in df.columns), None)
    team_col = next((c for c in ["Team", "team", "Tm"] if c in df.columns), None)
    id_col = next((c for c in ["IDfg", "player_id", "playerid"] if c in df.columns), None)

    result = pd.DataFrame({
        "player_id": df[id_col].values if id_col else range(len(df)),
        "name": df[name_col].values if name_col else [""] * len(df),
        "team": df[team_col].values if team_col else [""] * len(df),
        "positions": [""] * len(df),   # enriched later from Yahoo API
        "player_type": "batter",
        "composite_score": composite.values,
        "abs_adj": abs_adjs,
        "abs_flag": abs_flags,
        "upside_flag": upside_flags,
    })

    # Append per-cat z-scores
    for col in z_df.columns:
        result[col] = z_df[col].values

    return result.sort_values("composite_score", ascending=False).reset_index(drop=True)


def score_pitchers(pitching_df: pd.DataFrame, statcast_df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute composite z-score for each pitcher. Returns same schema as score_batters.
    """
    if pitching_df.empty:
        return pd.DataFrame()

    df = pitching_df.copy()

    # Merge Statcast if both DataFrames share a player_id column
    if not statcast_df.empty and "player_id" in statcast_df.columns and "player_id" in df.columns:
        sc_cols = ["player_id"] + [c for c in ["SwStr%", "Shadow%", "xFIP", "SIERA"] if c in statcast_df.columns]
        df = df.merge(statcast_df[sc_cols].drop_duplicates("player_id"),
                      on="player_id", how="left", suffixes=("", "_sc"))

    z_cols = {}

    for col, direction, weight in PITCHING_CATS:
        actual = _resolve_col(df, col)
        if actual is None:
            z_cols[f"z_{col}"] = pd.Series(np.zeros(len(df)), index=df.index)
            continue
        z = _safe_zscore(df[actual]) * direction * weight
        z_cols[f"z_{col}"] = z

    for col, direction, weight in PITCHING_ADVANCED:
        actual = _resolve_col(df, col)
        if actual is None:
            z_cols[f"z_{col}"] = pd.Series(np.zeros(len(df)), index=df.index)
            continue
        z = _safe_zscore(df[actual]) * direction * weight
        z_cols[f"z_{col}"] = z

    z_df = pd.DataFrame(z_cols, index=df.index)
    composite = z_df.sum(axis=1)

    abs_adjs = []
    abs_flags = []
    for _, row in df.iterrows():
        adj = compute_abs_adjustment(row.to_dict(), "pitcher")
        abs_adjs.append(adj)
        abs_flags.append(abs_flag(adj))

    composite = composite + pd.Series(abs_adjs, index=df.index)

    age_adjs = []
    for _, row in df.iterrows():
        age_adjs.append(_age_adjustment(row.get("Age", 0)))
    composite = composite + pd.Series(age_adjs, index=df.index)

    upside_flags = [("UPSIDE" if a > 0 else "") for a in age_adjs]

    name_col = next((c for c in ["Name", "name", "PlayerName"] if c in df.columns), None)
    team_col = next((c for c in ["Team", "team", "Tm"] if c in df.columns), None)
    id_col = next((c for c in ["IDfg", "player_id", "playerid"] if c in df.columns), None)

    result = pd.DataFrame({
        "player_id": df[id_col].values if id_col else range(len(df)),
        "name": df[name_col].values if name_col else [""] * len(df),
        "team": df[team_col].values if team_col else [""] * len(df),
        "positions": [""] * len(df),
        "player_type": "pitcher",
        "composite_score": composite.values,
        "abs_adj": abs_adjs,
        "abs_flag": abs_flags,
        "upside_flag": upside_flags,
    })

    for col in z_df.columns:
        result[col] = z_df[col].values

    return result.sort_values("composite_score", ascending=False).reset_index(drop=True)


def score_players(stats: dict) -> pd.DataFrame:
    """
    Main entry point: score all batters and pitchers, combine, rank.
    Returns combined DataFrame sorted by composite_score desc.
    """
    from stats_fetcher import get_batting_df, get_pitching_df, get_statcast_batter_df, get_statcast_pitcher_df

    batters = score_batters(get_batting_df(stats), get_statcast_batter_df(stats))
    pitchers = score_pitchers(get_pitching_df(stats), get_statcast_pitcher_df(stats))

    if batters.empty and pitchers.empty:
        return pd.DataFrame()

    combined = pd.concat([batters, pitchers], ignore_index=True, sort=False)
    combined = combined.fillna(0)
    combined = combined.sort_values("composite_score", ascending=False).reset_index(drop=True)
    combined.index = combined.index + 1   # 1-based rank
    combined.insert(0, "rank", combined.index)
    return combined
