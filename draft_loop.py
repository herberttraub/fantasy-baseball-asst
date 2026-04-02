"""
Main poll loop, background pre-fetch thread, and interactive Q&A.
"""

import time
import queue
import logging
import threading

import rankings as rankings_module
import claude_client
import ui
from draft_state import DraftState, update_state, team_on_the_clock
from yahoo_client import fetch_draft_status, fetch_draft_results, fetch_player_names, make_league_key

logger = logging.getLogger(__name__)


def _prefetch_worker(
    state: DraftState,
    top_available,
    config,
    out_queue: queue.Queue,
    ready_event: threading.Event,
) -> None:
    """Background daemon thread: fetch Claude recommendation into out_queue."""
    try:
        claude_client.stream_recommendation(
            state=state,
            top_available=top_available,
            config=config,
            out_queue=out_queue,
        )
    except Exception as e:
        logger.error(f"Prefetch worker error: {e}")
        out_queue.put(f"\n[Claude unavailable: {e}]\n")
        out_queue.put(None)
    finally:
        state.recommendation_ready = True
        ready_event.set()


def run_interactive_qa(state: DraftState, top_available, config) -> None:
    """
    Interactive Q&A loop during the user's turn.
    User can ask follow-up questions or type 'done' to resume polling.
    """
    conversation_history = [
        {"role": "user", "content": "Who should I pick?"},
        {"role": "assistant", "content": state.recommendation_text},
    ]

    while True:
        user_input = ui.prompt_input("Your pick or question ('done' to continue): ")

        if not user_input:
            continue

        if user_input.lower() in ("done", "d", "next", "continue"):
            break

        # Stream follow-up
        ui.info(f"Asking Claude: {user_input}")
        ui.recommendation_header()

        fq = queue.Queue()
        t = threading.Thread(
            target=claude_client.stream_followup,
            args=(user_input, state, top_available, config, conversation_history, fq),
            daemon=True,
        )
        t.start()

        answer = claude_client.drain_queue_to_terminal(fq)
        conversation_history.append({"role": "user", "content": user_input})
        conversation_history.append({"role": "assistant", "content": answer})


def _input_listener(input_queue: queue.Queue) -> None:
    """Background thread: reads stdin and puts lines into input_queue."""
    while True:
        try:
            line = input()
            input_queue.put(line)
        except EOFError:
            break


def _handle_anytime_input(user_input: str, state: DraftState, top_available, config) -> None:
    """Handle a typed message received outside of the user's turn."""
    user_input = user_input.strip()
    if not user_input:
        return

    # Persistent preference (starts with !)
    if user_input.startswith("!"):
        pref = user_input[1:].strip()
        state.user_preferences.append(pref)
        print(f"\n  [Saved preference: {pref}]")
        return

    # Otherwise treat as an ad-hoc question to Claude
    print()
    ui.recommendation_header()
    fq = queue.Queue()
    t = threading.Thread(
        target=claude_client.stream_followup,
        args=(user_input, state, top_available, config, [], fq),
        daemon=True,
    )
    t.start()
    claude_client.drain_queue_to_terminal(fq)


def run_draft_loop(oauth, state: DraftState, config) -> None:
    """
    Main draft polling loop.
    - Polls Yahoo every poll_interval seconds
    - Triggers background prefetch when picks_until_my_turn <= prefetch_threshold
    - Streams recommendation when it's the user's turn
    - Runs Q&A during the user's turn
    - Exits cleanly on postdraft

    Anytime input (type at any point):
      Any text   — ask Claude a question immediately
      !<pref>    — save a persistent preference (e.g. !avoid injured players)
    """
    prefetch_event = threading.Event()
    ready_event = threading.Event()
    prefetch_thread = None

    # Background input listener
    input_queue: queue.Queue = queue.Queue()
    input_thread = threading.Thread(target=_input_listener, args=(input_queue,), daemon=True)
    input_thread.start()

    league_key = make_league_key(oauth, config.league_id)

    ui.header(f"Draft Assistant — League {config.league_id} | Team: {config.my_team_key}")
    print(f"  Type any question at any time. Prefix with ! to save a persistent preference.\n")

    consecutive_errors = 0

    while True:
        try:
            # --- Poll Yahoo ---
            status = fetch_draft_status(oauth, league_key)
            all_picks = fetch_draft_results(oauth, league_key)
            consecutive_errors = 0
            print(f"  [poll] {len(all_picks)} picks, status={status}", end="\r")

        except Exception as e:
            consecutive_errors += 1
            sleep_extra = min(consecutive_errors * 5, 30)
            ui.warn(f"Yahoo API error ({e}). Waiting {sleep_extra}s...")
            time.sleep(sleep_extra)
            continue

        # --- Update state ---
        delta = update_state(state, all_picks, status)

        # Fetch names for any player_keys not yet in the persistent cache
        all_keys = [p["player_key"] for p in state.all_picks if p.get("player_key")]
        missing_keys = [k for k in all_keys if k not in state.player_name_cache]
        if missing_keys:
            new_names = fetch_player_names(oauth, missing_keys)
            state.player_name_cache.update(new_names)
            # Rebuild full drafted names set from cache
            state.drafted_player_names = set(state.player_name_cache.values())
            print(f"  [names: {len(state.player_name_cache)}/{len(all_keys)} resolved]", end="\r")

        # Apply cached names to all current picks (re-applied every poll since dicts are replaced)
        for p in state.all_picks:
            pk = p.get("player_key", "")
            if pk in state.player_name_cache:
                p["player_name"] = state.player_name_cache[pk]
        for p in state.my_picks:
            pk = p.get("player_key", "")
            if pk in state.player_name_cache:
                p["player_name"] = state.player_name_cache[pk]

        # Print new picks
        for p in delta:
            is_mine = p.get("team_key") == state.my_team_key
            ui.pick_line(
                p["pick"], p["round"],
                p.get("team_key", ""),
                p.get("player_name", p.get("player_key", "?")),
                p.get("positions", ""),
                is_mine=is_mine,
            )

        # Handle draft status
        if status == "postdraft":
            ui.draft_complete(state.my_picks)
            return

        if status == "predraft":
            ui.waiting_for_draft()
            time.sleep(config.predraft_poll_interval)
            continue

        # --- Status line ---
        ui.status_line(state.current_round, state.current_pick_number, state.picks_until_my_turn)

        # --- Pre-fetch trigger ---
        picks_away = state.picks_until_my_turn
        should_prefetch = (
            0 <= picks_away <= config.prefetch_threshold
            and state.prefetch_triggered_for_pick != state.current_pick_number + picks_away
            and (prefetch_thread is None or not prefetch_thread.is_alive())
        )

        if should_prefetch and picks_away > 0:
            top_available = rankings_module.get_top_available(30, state.drafted_player_ids, state.drafted_player_names)
            state.rec_queue = queue.Queue()
            state.recommendation_ready = False
            ready_event.clear()
            state.prefetch_triggered_for_pick = state.current_pick_number + picks_away

            ui.info(f"Pre-fetching recommendation ({picks_away} pick(s) away)...")
            prefetch_thread = threading.Thread(
                target=_prefetch_worker,
                args=(state, top_available, config, state.rec_queue, ready_event),
                daemon=True,
            )
            prefetch_thread.start()

        # --- It's my turn ---
        if picks_away == 0:
            ui.recommendation_header()

            top_available = rankings_module.get_top_available(30, state.drafted_player_ids, state.drafted_player_names)

            # If prefetch already running/done, drain its queue
            if state.prefetch_triggered_for_pick >= 0 and not state.rec_queue.empty() or state.recommendation_ready:
                rec_text = claude_client.drain_queue_to_terminal(state.rec_queue)
            else:
                # Not pre-fetched — stream now
                state.rec_queue = queue.Queue()
                t = threading.Thread(
                    target=_prefetch_worker,
                    args=(state, top_available, config, state.rec_queue, ready_event),
                    daemon=True,
                )
                t.start()
                rec_text = claude_client.drain_queue_to_terminal(state.rec_queue)

            state.recommendation_text = rec_text

            # Interactive Q&A
            run_interactive_qa(state, top_available, config)

            # After user is done, reset prefetch state
            state.recommendation_ready = False
            state.prefetch_triggered_for_pick = -1
            ready_event.clear()

        # --- Check for anytime user input ---
        top_available_for_input = rankings_module.get_top_available(30, state.drafted_player_ids, state.drafted_player_names)
        while not input_queue.empty():
            user_input = input_queue.get_nowait()
            _handle_anytime_input(user_input, state, top_available_for_input, config)

        # --- Sleep until next poll ---
        time.sleep(config.poll_interval)
