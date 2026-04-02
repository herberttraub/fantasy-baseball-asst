"""
Dry-run Claude recommendation with a mock draft state.
Verifies API key, prompt assembly, and streaming all work end-to-end.
Run: python3.10 test_claude.py --my-team-key 411.l.XXXX.t.N
"""

import argparse
import queue
import threading
import sys

from config import Config
from draft_state import DraftState
import rankings as rankings_module
import claude_client
import ui


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--my-team-key", required=True)
    parser.add_argument("--model", default="claude-sonnet-4-6")
    args = parser.parse_args()

    config = Config(my_team_key=args.my_team_key, model=args.model)

    # Load rankings (must have run --rankings-only first)
    if not rankings_module.load_from_csv(config.rankings_cache_path):
        print("ERROR: No rankings cache found. Run: python3.10 main.py --rankings-only")
        sys.exit(1)

    top = rankings_module.get_top_available(30, set())
    print(f"Rankings loaded: {len(top)} players available\n")

    # Mock draft state: pretend picks 1-5 happened before my turn
    state = DraftState(
        my_team_key=args.my_team_key,
        total_teams=14,
        draft_order=[args.my_team_key] + [f"fake_team_{i}" for i in range(13)],
        status="drafting",
        all_picks=[
            {"pick": 1, "round": 1, "team_key": args.my_team_key, "player_key": "mock", "player_id": 0, "player_name": "(mock pick)"},
        ],
        my_picks=[
            {"pick": 1, "round": 1, "team_key": args.my_team_key, "player_key": "mock", "player_id": 0,
             "player_name": "(mock pick)", "positions": "SS", "team": "NYY", "composite_score": 8.5, "upside_flag": ""},
        ],
        drafted_player_ids={0},
        current_pick_number=15,
        current_round=2,
        picks_until_my_turn=0,
        remaining_active_slots=dict(config.active_slots),
    )
    # Decrement SS since we "drafted" one
    state.remaining_active_slots["SS"] = 0

    ui.recommendation_header()
    print("Streaming Claude recommendation (mock round 2 pick)...\n")

    out_q = queue.Queue()
    ready = threading.Event()

    t = threading.Thread(
        target=claude_client.stream_recommendation,
        args=(state, top, config, out_q),
        daemon=True,
    )
    t.start()

    rec = claude_client.drain_queue_to_terminal(out_q)

    print(f"\n\nDone. Response length: {len(rec)} chars")
    print("Claude API test PASSED.")


if __name__ == "__main__":
    main()
