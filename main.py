"""
Fantasy Baseball Draft Assistant — CLI entry point.

Usage:
  python main.py --league-id 12345 --my-team-key 411.l.12345.t.3
  python main.py --league-id 12345 --my-team-key 411.l.12345.t.3 --refresh-stats
  python main.py --rankings-only   # just compute/show rankings without drafting
"""

import argparse
import logging
import sys

from config import Config
from auth import ensure_authenticated
from draft_state import DraftState
import stats_fetcher
import player_scorer
import rankings as rankings_module
import ui


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fantasy Baseball Draft Assistant",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--league-id", type=str, default="", help="Yahoo Fantasy league ID (numeric)")
    parser.add_argument("--my-team-key", type=str, default="", help="Your team key, e.g. 411.l.12345.t.3")
    parser.add_argument("--model", type=str, default="claude-sonnet-4-6", help="Claude model ID")
    parser.add_argument("--poll-interval", type=int, default=10, help="Seconds between polls (default: 10)")
    parser.add_argument("--refresh-stats", action="store_true", help="Force re-fetch stats (ignore cache)")
    parser.add_argument("--rankings-only", action="store_true", help="Compute and print rankings, then exit")
    parser.add_argument("--top-n", type=int, default=30, help="Number of top players to show with --rankings-only")
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable debug logging")
    return parser.parse_args()


def build_config(args: argparse.Namespace) -> Config:
    cfg = Config()
    if args.league_id:
        cfg.league_id = args.league_id
    if args.my_team_key:
        cfg.my_team_key = args.my_team_key
    if args.model:
        cfg.model = args.model
    if args.poll_interval:
        cfg.poll_interval = args.poll_interval
    return cfg


def load_or_compute_rankings(config: Config, force_refresh: bool = False) -> bool:
    """
    Load rankings from cache if available, otherwise compute from stats.
    Returns True if rankings are loaded.
    """
    if not force_refresh and rankings_module.load_from_csv(config.rankings_cache_path):
        ui.success(f"Rankings loaded from cache ({config.rankings_cache_path})")
        return True

    ui.info("Computing player rankings from 2025 stats...")
    stats = stats_fetcher.fetch_2025_stats(
        cache_path=config.stats_cache_path,
        force_refresh=force_refresh,
    )

    scored = player_scorer.score_players(stats)
    if scored.empty:
        ui.error("No player data available — check pybaseball connectivity.")
        return False

    rankings_module.load(scored, cache_path=config.rankings_cache_path)
    ui.success(f"Rankings computed: {len(scored)} players ranked.")
    return True


def main() -> None:
    args = parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )

    config = build_config(args)

    # --- Rankings-only mode ---
    if args.rankings_only:
        ui.header("Fantasy Baseball Player Rankings (2025 Stats)")
        if not load_or_compute_rankings(config, force_refresh=args.refresh_stats):
            sys.exit(1)
        top = rankings_module.get_top_available(args.top_n, set())
        ui.top_available_table(top, n=args.top_n)
        return

    # --- Draft mode: require league_id and team_key ---
    if not config.league_id:
        config.league_id = input("Enter your Yahoo Fantasy league ID: ").strip()
    if not config.my_team_key:
        config.my_team_key = input("Enter your team key (e.g. 411.l.12345.t.3): ").strip()

    if not config.league_id or not config.my_team_key:
        ui.error("League ID and team key are required.")
        sys.exit(1)

    # --- Phase 1: Auth ---
    ui.info("Authenticating with Yahoo Fantasy...")
    try:
        oauth = ensure_authenticated(config.oauth_json_path)
    except Exception as e:
        ui.error(f"Authentication failed: {e}")
        sys.exit(1)

    # --- Phase 2: Stats + Rankings ---
    if not load_or_compute_rankings(config, force_refresh=args.refresh_stats):
        ui.warn("Proceeding without rankings — Claude will have limited context.")

    # --- Phase 3: Initialize DraftState ---
    state = DraftState(
        my_team_key=config.my_team_key,
        total_teams=config.total_teams,
        remaining_active_slots=dict(config.active_slots),
    )

    # --- Phase 4-6: Run draft loop ---
    try:
        from draft_loop import run_draft_loop
        run_draft_loop(oauth, state, config)
    except KeyboardInterrupt:
        ui.info("\nDraft assistant stopped by user.")


if __name__ == "__main__":
    main()
