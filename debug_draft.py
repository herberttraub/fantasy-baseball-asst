"""Quick diagnostic: print raw draft results API response."""
import argparse
import json
from auth import ensure_authenticated
from yahoo_client import make_league_key, _api_get

parser = argparse.ArgumentParser(description="Debug draft results")
parser.add_argument("--league-id", required=True, help="Yahoo Fantasy league ID (numeric)")
args = parser.parse_args()

oauth = ensure_authenticated()
league_key = make_league_key(oauth, args.league_id)
print(f"League key: {league_key}\n")

data = _api_get(oauth, f"https://fantasysports.yahooapis.com/fantasy/v2/league/{league_key}/draftresults")

# Print just the structure, not every pick
fc = data.get("fantasy_content", {})
league = fc.get("league", [])
if len(league) > 1:
    dr = league[1].get("draft_results", {})
    count = dr.get("count", 0)
    print(f"Pick count: {count}")
    if count > 0:
        # Show first 3 picks raw
        for i in range(min(3, count)):
            print(f"\nPick {i} raw:")
            print(json.dumps(dr.get(str(i), {}), indent=2))
else:
    print("Unexpected structure:")
    print(json.dumps(data, indent=2)[:2000])
