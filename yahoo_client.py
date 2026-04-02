"""Thin wrapper around Yahoo Fantasy API for draft data."""

import time
import logging
from yahoo_oauth import OAuth2
from auth import get_fresh_oauth

logger = logging.getLogger(__name__)

_consecutive_errors = 0
_game_code_cache: str = ""


def get_mlb_game_code(oauth: OAuth2) -> str:
    """Fetch the current MLB Fantasy game code from Yahoo (e.g. '422')."""
    global _game_code_cache
    if _game_code_cache:
        return _game_code_cache
    data = _api_get(oauth, "https://fantasysports.yahooapis.com/fantasy/v2/game/mlb")
    try:
        game = data["fantasy_content"]["game"][0]
        _game_code_cache = str(game["game_id"])
        logger.info(f"MLB game code: {_game_code_cache}")
        return _game_code_cache
    except (KeyError, IndexError, TypeError) as e:
        raise RuntimeError(f"Could not determine MLB game code: {e}")


def make_league_key(oauth: OAuth2, league_id: str) -> str:
    """Return the full league key, e.g. '422.l.111250'."""
    code = get_mlb_game_code(oauth)
    return f"{code}.l.{league_id}"


def _api_get(oauth: OAuth2, url: str) -> dict:
    """Make an authenticated GET request with retries for 401 and 429."""
    global _consecutive_errors
    oauth = get_fresh_oauth(oauth)
    params = {"format": "json"}
    headers = {"Cache-Control": "no-cache"}
    response = oauth.session.get(url, params=params, headers=headers)

    if response.status_code == 401:
        # Token expired — force refresh and rebuild session
        logger.warning("Token expired (401), refreshing...")
        oauth.refresh_access_token()
        oauth.session = oauth.oauth.get_session(token=oauth.access_token)
        response = oauth.session.get(url, params=params, headers=headers)

    if response.status_code == 429:
        _consecutive_errors += 1
        sleep_extra = min(_consecutive_errors * 5, 30)
        logger.warning(f"Rate limited (429). Sleeping {sleep_extra}s before retry.")
        time.sleep(sleep_extra)
        response = oauth.session.get(url, params=params, headers=headers)

    if response.status_code != 200:
        raise RuntimeError(f"Yahoo API error {response.status_code}: {response.text[:200]}")

    _consecutive_errors = 0
    return response.json()


def fetch_draft_status(oauth: OAuth2, league_key: str) -> str:
    """
    Returns draft status: 'predraft' | 'drafting' | 'postdraft'
    league_key format: '411.l.{league_id}'
    """
    url = f"https://fantasysports.yahooapis.com/fantasy/v2/league/{league_key}"
    data = _api_get(oauth, url)
    league_data = data.get("fantasy_content", {}).get("league", [{}])
    # league_data is a list: [dict_of_meta, dict_of_extra]
    meta = league_data[0] if isinstance(league_data, list) else league_data
    raw = meta.get("draft_status", "predraft")
    # Normalize Yahoo's values to our expected set
    if raw == "draft":
        return "drafting"
    if raw == "postdraft":
        return "postdraft"
    return "predraft"


def fetch_draft_results(oauth: OAuth2, league_key: str) -> list[dict]:
    """
    Returns list of picks in draft order, each pick is a dict:
    {
        'pick': int,
        'round': int,
        'team_key': str,
        'player_key': str,
        'player_id': int,
        'player_name': str,
    }
    """
    url = f"https://fantasysports.yahooapis.com/fantasy/v2/league/{league_key}/draftresults"
    data = _api_get(oauth, url)

    try:
        raw_picks = (
            data["fantasy_content"]["league"][1]["draft_results"]
        )
    except (KeyError, IndexError, TypeError):
        return []

    picks = []
    count = raw_picks.get("count", 0)
    for i in range(count):
        pick_data = raw_picks.get(str(i), {}).get("draft_result", {})
        if not pick_data:
            continue
        # Skip pre-allocated slots that haven't been picked yet
        if not pick_data.get("player_key"):
            continue
        picks.append({
            "pick": int(pick_data.get("pick", 0)),
            "round": int(pick_data.get("round", 0)),
            "team_key": pick_data.get("team_key", ""),
            "player_key": pick_data.get("player_key", ""),
            "player_id": int(pick_data.get("player_key", "0").split(".")[-1]),
            "player_name": "",
        })
    return sorted(picks, key=lambda p: p["pick"])


def fetch_player_names(oauth: OAuth2, player_keys: list[str]) -> dict[str, str]:
    """Batch fetch player names. Returns dict of {player_key: name}."""
    result = {}
    for i in range(0, len(player_keys), 20):
        batch = player_keys[i:i + 20]
        keys_str = ",".join(batch)
        try:
            data = _api_get(oauth, f"https://fantasysports.yahooapis.com/fantasy/v2/players;player_keys={keys_str}")
            raw = data["fantasy_content"]["players"]
            for j in range(raw.get("count", 0)):
                pl = raw[str(j)]["player"][0]
                info = {}
                if isinstance(pl, list):
                    for item in pl:
                        if isinstance(item, dict):
                            info.update(item)
                pk = info.get("player_key", "")
                name_obj = info.get("name", {})
                name = name_obj.get("full", "") if isinstance(name_obj, dict) else ""
                if pk and name:
                    result[pk] = name
        except Exception as e:
            logger.warning(f"Name fetch failed for batch: {e}")
    return result


def fetch_teams(oauth: OAuth2, league_key: str) -> list[dict]:
    """
    Returns list of teams in the league.
    Each team: {'team_key': str, 'team_id': int, 'name': str, 'manager': str}
    """
    url = f"https://fantasysports.yahooapis.com/fantasy/v2/league/{league_key}/teams"
    data = _api_get(oauth, url)

    try:
        raw_teams = data["fantasy_content"]["league"][1]["teams"]
    except (KeyError, IndexError, TypeError):
        return []

    teams = []
    count = raw_teams.get("count", 0)
    for i in range(count):
        team_data = raw_teams.get(str(i), {}).get("team", [{}])
        meta = team_data[0] if isinstance(team_data, list) else team_data
        # meta is a list of dicts for Yahoo's unusual structure
        info = {}
        if isinstance(meta, list):
            for item in meta:
                if isinstance(item, dict):
                    info.update(item)
        else:
            info = meta

        teams.append({
            "team_key": info.get("team_key", ""),
            "team_id": int(info.get("team_id", 0)),
            "name": info.get("name", ""),
            "manager": "",
        })
    return teams


def fetch_player_details(oauth: OAuth2, player_keys: list[str]) -> dict[str, dict]:
    """
    Batch fetch player metadata (name, positions) for a list of player_keys.
    Returns dict keyed by player_key.
    """
    if not player_keys:
        return {}

    # Yahoo allows comma-separated player keys, max ~25 at a time
    results = {}
    batch_size = 25
    for i in range(0, len(player_keys), batch_size):
        batch = player_keys[i:i + batch_size]
        keys_str = ",".join(batch)
        url = f"https://fantasysports.yahooapis.com/fantasy/v2/players;player_keys={keys_str}"
        data = _api_get(oauth, url)
        try:
            raw = data["fantasy_content"]["players"]
            count = raw.get("count", 0)
            for j in range(count):
                pdata = raw.get(str(j), {}).get("player", [{}])
                meta = pdata[0] if isinstance(pdata, list) else pdata
                info = {}
                if isinstance(meta, list):
                    for item in meta:
                        if isinstance(item, dict):
                            info.update(item)
                positions = []
                if "eligible_positions" in info:
                    ep = info["eligible_positions"]
                    if isinstance(ep, list):
                        positions = [p.get("position", "") for p in ep if isinstance(p, dict)]
                pk = info.get("player_key", "")
                results[pk] = {
                    "player_key": pk,
                    "player_id": int(info.get("player_id", 0)),
                    "name": info.get("full_name", info.get("name", {}).get("full", "")),
                    "positions": positions,
                    "team": info.get("editorial_team_abbr", ""),
                }
        except (KeyError, IndexError, TypeError):
            pass

    return results
