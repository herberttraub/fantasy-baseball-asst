"""DraftState dataclass and snake-order logic."""

import queue
from dataclasses import dataclass, field


@dataclass
class DraftState:
    # --- Static (set at init) ---
    my_team_key: str
    total_teams: int = 14

    # Round-1 team order; bootstrapped from first 14 picks
    draft_order: list[str] = field(default_factory=list)

    # --- Dynamic (mutated by update_state) ---
    status: str = "predraft"          # 'predraft' | 'drafting' | 'postdraft'
    all_picks: list[dict] = field(default_factory=list)
    drafted_player_ids: set = field(default_factory=set)
    drafted_player_names: set = field(default_factory=set)  # normalized lowercase names
    player_name_cache: dict = field(default_factory=dict)   # player_key -> name (persists across polls)
    my_picks: list[dict] = field(default_factory=list)
    current_pick_number: int = 1      # next pick number (len(all_picks) + 1)
    current_round: int = 1
    picks_until_my_turn: int = -1     # -1 = unknown

    # My remaining roster slots (copies of Config.active_slots, decremented as I pick)
    remaining_active_slots: dict = field(default_factory=dict)

    # Persistent preferences set by user during draft (prepended to every prompt)
    user_preferences: list = field(default_factory=list)

    # --- Pre-fetch control ---
    prefetch_triggered_for_pick: int = -1
    recommendation_ready: bool = False
    recommendation_text: str = ""
    rec_queue: queue.Queue = field(default_factory=queue.Queue)


def team_on_the_clock(pick_num: int, draft_order: list[str]) -> str:
    """
    Returns the team_key whose turn it is for pick_num in a snake draft.
    pick_num is 1-indexed.
    """
    n = len(draft_order)
    if n == 0:
        return ""
    round_idx = (pick_num - 1) // n   # 0-indexed round
    pos = (pick_num - 1) % n
    if round_idx % 2 == 0:
        return draft_order[pos]
    else:
        return draft_order[n - 1 - pos]


def my_next_pick_number(current_pick: int, my_team_key: str, draft_order: list[str], total_picks: int) -> int:
    """Find the next pick number belonging to my team."""
    for p in range(current_pick, total_picks + 1):
        if team_on_the_clock(p, draft_order) == my_team_key:
            return p
    return -1


def update_state(state: DraftState, new_picks: list[dict], status: str) -> list[dict]:
    """
    Update DraftState with new picks from the API.
    Returns only the newly added picks (delta) for display.
    """
    state.status = status

    # Bootstrap draft_order from first N picks (where N = total_teams)
    if len(state.draft_order) == 0 and len(new_picks) >= state.total_teams:
        state.draft_order = [p["team_key"] for p in new_picks[:state.total_teams]]

    # Find delta
    existing_pick_nums = {p["pick"] for p in state.all_picks}
    delta = [p for p in new_picks if p["pick"] not in existing_pick_nums]

    # Append new picks
    state.all_picks = new_picks
    state.drafted_player_ids = {p["player_id"] for p in new_picks if p["player_id"]}
    state.my_picks = [p for p in new_picks if p["team_key"] == state.my_team_key]

    # Next pick is the one after all completed picks
    state.current_pick_number = len(new_picks) + 1
    state.current_round = ((state.current_pick_number - 1) // state.total_teams) + 1

    # Compute picks_until_my_turn
    if state.draft_order:
        # Check if it's currently my turn
        if team_on_the_clock(state.current_pick_number, state.draft_order) == state.my_team_key:
            state.picks_until_my_turn = 0
        else:
            # Search forward for next pick
            total_picks = state.total_teams * 30  # 30 rounds covers any roster size
            count = 0
            for p in range(state.current_pick_number, total_picks + 1):
                if team_on_the_clock(p, state.draft_order) == state.my_team_key:
                    state.picks_until_my_turn = count
                    break
                count += 1
            else:
                state.picks_until_my_turn = -1
    else:
        state.picks_until_my_turn = -1

    return delta
