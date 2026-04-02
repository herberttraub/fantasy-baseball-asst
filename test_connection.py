"""
Phase 1 throwaway: verify Yahoo API connectivity.
Run: python test_connection.py --league-id YOUR_LEAGUE_ID
"""

import argparse
import json
import sys
from auth import ensure_authenticated
from yahoo_client import fetch_draft_status, fetch_draft_results, fetch_teams


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--league-id", required=True)
    args = parser.parse_args()

    print(f"Connecting to Yahoo Fantasy API...")

    try:
        oauth = ensure_authenticated()
    except Exception as e:
        print(f"AUTH FAILED: {e}")
        sys.exit(1)

    from yahoo_client import make_league_key
    league_key = make_league_key(oauth, args.league_id)
    print(f"League key: {league_key}\n")

    print("--- Draft Status ---")
    try:
        status = fetch_draft_status(oauth, league_key)
        print(f"Status: {status}")
    except Exception as e:
        print(f"ERROR: {e}")

    print("\n--- Teams ---")
    try:
        teams = fetch_teams(oauth, league_key)
        for t in teams:
            print(f"  {t['team_key']:<30} {t['name']}")
    except Exception as e:
        print(f"ERROR: {e}")

    print("\n--- Draft Results (first 5 picks) ---")
    try:
        picks = fetch_draft_results(oauth, league_key)
        if picks:
            for p in picks[:5]:
                print(f"  Pick {p['pick']:>3} | {p['team_key']:<25} | {p['player_key']}")
        else:
            print("  (no picks yet — draft may not have started)")
    except Exception as e:
        print(f"ERROR: {e}")

    print("\nConnection test complete.")


if __name__ == "__main__":
    main()
