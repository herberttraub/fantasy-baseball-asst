"""Check live draft status and alternative pick endpoints."""
import argparse
import json
from auth import ensure_authenticated
from yahoo_client import make_league_key, _api_get

parser = argparse.ArgumentParser(description="Debug live draft status")
parser.add_argument("--league-id", required=True, help="Yahoo Fantasy league ID (numeric)")
args = parser.parse_args()

oauth = ensure_authenticated()
league_key = make_league_key(oauth, args.league_id)

# Check raw league status
print("=== League status ===")
data = _api_get(oauth, f"https://fantasysports.yahooapis.com/fantasy/v2/league/{league_key}")
league = data["fantasy_content"]["league"][0]
print(f"  draft_status: {league.get('draft_status')}")
print(f"  current_week: {league.get('current_week')}")
print(f"  season: {league.get('season')}")
print(f"  num_teams: {league.get('num_teams')}")

# Check draftresults count and last 3 picks
print("\n=== Draft results (last 3 picks) ===")
data2 = _api_get(oauth, f"https://fantasysports.yahooapis.com/fantasy/v2/league/{league_key}/draftresults")
dr = data2["fantasy_content"]["league"][1].get("draft_results", {})
count = dr.get("count", 0)
print(f"  Total picks in draftresults: {count}")
for i in range(max(0, count-3), count):
    p = dr[str(i)]["draft_result"]
    print(f"  Pick {p['pick']}: team={p['team_key']} player={p.get('player_key','?')}")

# Check transactions for live picks
print("\n=== Recent transactions (live draft picks may appear here) ===")
try:
    data3 = _api_get(oauth, f"https://fantasysports.yahooapis.com/fantasy/v2/league/{league_key}/transactions;types=add;count=5")
    raw = data3["fantasy_content"]["league"][1].get("transactions", {})
    t_count = raw.get("count", 0)
    print(f"  Transaction count: {t_count}")
    for i in range(min(3, t_count)):
        t = raw[str(i)].get("transaction", [{}])
        print(f"  {json.dumps(t[0] if isinstance(t, list) else t, indent=2)[:200]}")
except Exception as e:
    print(f"  Error: {e}")
