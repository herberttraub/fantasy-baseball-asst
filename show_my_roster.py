"""Print all picks made by my team from draft results."""
import argparse
import json
from auth import ensure_authenticated
from yahoo_client import make_league_key, _api_get

parser = argparse.ArgumentParser(description="Show your team's draft picks")
parser.add_argument("--league-id", required=True, help="Yahoo Fantasy league ID (numeric)")
parser.add_argument("--my-team-key", required=True, help="Your team key, e.g. 411.l.12345.t.3")
args = parser.parse_args()

MY_TEAM_KEY = args.my_team_key

oauth = ensure_authenticated()
league_key = make_league_key(oauth, args.league_id)

data = _api_get(oauth, f"https://fantasysports.yahooapis.com/fantasy/v2/league/{league_key}/draftresults")
dr = data["fantasy_content"]["league"][1]["draft_results"]
count = dr.get("count", 0)

my_picks = []
for i in range(count):
    p = dr[str(i)]["draft_result"]
    if p["team_key"] == MY_TEAM_KEY:
        my_picks.append(p)

# Debug: show raw structure of pick that has no player_key
missing = [p for p in my_picks if "player_key" not in p]
if missing:
    print("Pick with no player_key:", json.dumps(missing[0], indent=2))
    print()


# Fetch player names in batches of 20
player_keys = [p["player_key"] for p in my_picks if "player_key" in p]
names = {}
for batch_start in range(0, len(player_keys), 20):
    batch = player_keys[batch_start:batch_start + 20]
    keys_str = ",".join(batch)
    pdata = _api_get(oauth, f"https://fantasysports.yahooapis.com/fantasy/v2/players;player_keys={keys_str}")
    raw = pdata["fantasy_content"]["players"]
    for i in range(raw.get("count", 0)):
        player_list = raw[str(i)]["player"][0]  # list of single-key dicts
        info = {}
        if isinstance(player_list, list):
            for item in player_list:
                if isinstance(item, dict):
                    info.update(item)
        pk = info.get("player_key", "")
        # Name is nested: {"name": {"full": "..."}}
        name_obj = info.get("name", {})
        name = name_obj.get("full", "") if isinstance(name_obj, dict) else ""
        pos = info.get("display_position", "")
        names[pk] = (name, pos)

print(f"Your picks ({len(my_picks)} total):\n")
print(f"  {'Pick':>4}  {'Rd':>3}  {'Player':<25}  Pos")
print(f"  {'─'*50}")
for p in my_picks:
    pk = p.get("player_key", "?")
    name, pos = names.get(pk, (pk, ""))
    print(f"  {p['pick']:>4}  R{p['round']:>2}  {name:<25}  {pos}")
