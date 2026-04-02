"""
Prompt assembly, streaming recommendation via queue.Queue, and follow-up support.
Uses the Anthropic SDK with streaming.
"""

import queue
import logging
import threading
import anthropic
import pandas as pd

logger = logging.getLogger(__name__)


def _build_system_prompt(state, top_available: pd.DataFrame, config) -> str:
    """Assemble the full system prompt with current draft context."""

    # Roster summary
    my_roster_lines = []
    for p in state.my_picks:
        name = p.get("player_name", p.get("player_key", "?"))
        pos = p.get("positions", "")
        team = p.get("team", "")
        score = p.get("composite_score", "")
        upside = p.get("upside_flag", "")
        my_roster_lines.append(f"  {name:<25} | {pos:<8} | {team:<6} | {score}")

    roster_table = "\n".join(my_roster_lines) if my_roster_lines else "  (no picks yet)"

    # Remaining active slots
    remaining = state.remaining_active_slots
    unfilled = [f"{slot}×{count}" for slot, count in remaining.items() if count > 0]
    unfilled_str = ", ".join(unfilled) if unfilled else "(all filled)"

    # Top available players table
    avail_lines = []
    for i, row in top_available.iterrows():
        rank = row.get("rank", i + 1)
        name = str(row.get("name", ""))
        pos = str(row.get("positions", ""))
        team = str(row.get("team", ""))
        score = f"{row.get('composite_score', 0):.2f}"
        abs_f = str(row.get("abs_flag", ""))
        upside = str(row.get("upside_flag", ""))
        # Key strengths: top 2 z-score categories
        z_cols = [c for c in row.index if c.startswith("z_")]
        if z_cols:
            sorted_cats = sorted(z_cols, key=lambda c: abs(row.get(c, 0)), reverse=True)[:2]
            strengths = ", ".join(c.replace("z_", "") for c in sorted_cats)
        else:
            strengths = ""
        avail_lines.append(f"  {rank:<4} {name:<25} {pos:<8} {team:<6} {score:>7}  {abs_f:<5} {upside:<7} {strengths}")

    avail_table = "\n".join(avail_lines) if avail_lines else "  (no data)"

    # Recent picks (last 10)
    recent = state.all_picks[-10:] if len(state.all_picks) >= 10 else state.all_picks
    recent_lines = []
    for p in recent:
        is_mine = " ◄ ME" if p.get("team_key") == state.my_team_key else ""
        recent_lines.append(
            f"  Pick {p['pick']:>3} | {p.get('team_key',''):<20} | "
            f"{p.get('player_name', p.get('player_key','?'))}{is_mine}"
        )
    recent_str = "\n".join(recent_lines) if recent_lines else "  (draft not started)"

    my_next_pick = state.current_pick_number + state.picks_until_my_turn \
        if state.picks_until_my_turn >= 0 else "?"
    total_picks = state.total_teams * 30

    system = f"""You are a fantasy baseball draft advisor for a live 14-team snake draft (2026 season).
Be direct — the user has 45 seconds per pick.

IMPORTANT CONTEXT: The 2026 MLB season uses Automated Ball-Strike (ABS/robot umpires).
Players marked ABS+ are projected to benefit (elite stuff, disciplined plate approach).
Players marked ABS- are projected to lose value (framing-dependent pitchers, high chase rate hitters).
Weight ABS impact in your recommendations — it's a meaningful edge for 2026.

LEAGUE SCORING CATEGORIES:
Batting: R, H, HR, RBI, SB, BB, K (strikeouts PENALIZED — lower is better), SLG,
         CYC (cycles, rare but high-value), SLAM (grand slams, rare but high-value)
Pitching: IP, CG, SV, HLD, ERA (lower=better), K/9 (higher=better),
          H/9 (lower=better), BB/9 (lower=better), NH (no-hitters, rare), QS

ROSTER SLOTS TO FILL:
Active: C, 1B, 2B, 3B, SS, IF (any infielder), OF×4, Util×2, SP×3, RP×2, P×2
Reserve: BN×4, IL×3, NA

MY CURRENT ROSTER ({len(state.my_picks)} players drafted):
  {'Name':<25} | {'Pos':<8} | {'Team':<6} | Score
  {'─'*60}
{roster_table}

UNFILLED ACTIVE SLOTS: {unfilled_str}

TOP 30 AVAILABLE PLAYERS (scored on this league's exact categories, 2025 stats + ABS adj):
  {'#':<4} {'Name':<25} {'Pos':<8} {'Team':<6} {'Score':>7}  {'ABS':<5} {'Tag':<7} Key Strengths
  {'─'*80}
{avail_table}

RECENT PICKS (last 10):
{recent_str}

DRAFT STATUS: Round {state.current_round}, Pick {state.current_pick_number}/{total_picks}. My next pick is #{my_next_pick}.
{f"MY PREFERENCES (follow strictly):{chr(10)}" + chr(10).join(f"- {p}" for p in state.user_preferences) if state.user_preferences else ""}

Reply with:
1. TOP 3 PICKS: name, position, one-sentence reason tied to category fit
2. ROSTER NOTE: what positional/category need this addresses
3. VALUE ALERT (if any): player available significantly below their composite rank
Keep response under {config.max_response_words} words."""

    return system


def stream_recommendation(
    state,
    top_available: pd.DataFrame,
    config,
    out_queue: queue.Queue,
    conversation_history: list = None,
) -> None:
    """
    Stream a draft recommendation into out_queue.
    Each queue item is a string chunk. Final item is sentinel None.
    Designed to run in a background thread.
    """
    client = anthropic.Anthropic()

    system_prompt = _build_system_prompt(state, top_available, config)

    messages = conversation_history or []
    if not messages:
        messages = [{"role": "user", "content": "Who should I pick?"}]

    full_text = []
    try:
        with client.messages.stream(
            model=config.model,
            max_tokens=512,
            system=system_prompt,
            messages=messages,
        ) as stream:
            for chunk in stream.text_stream:
                out_queue.put(chunk)
                full_text.append(chunk)
    except Exception as e:
        logger.error(f"Claude API error: {e}")
        out_queue.put(f"\n[Claude unavailable: {e}]\n")
    finally:
        out_queue.put(None)   # sentinel

    return "".join(full_text)


def stream_followup(
    question: str,
    state,
    top_available: pd.DataFrame,
    config,
    conversation_history: list,
    out_queue: queue.Queue,
) -> None:
    """
    Stream a follow-up answer into out_queue.
    Sends full system prompt + conversation history + new question.
    """
    client = anthropic.Anthropic()
    system_prompt = _build_system_prompt(state, top_available, config)

    messages = list(conversation_history) + [{"role": "user", "content": question}]

    full_text = []
    try:
        with client.messages.stream(
            model=config.model,
            max_tokens=512,
            system=system_prompt,
            messages=messages,
        ) as stream:
            for chunk in stream.text_stream:
                out_queue.put(chunk)
                full_text.append(chunk)
    except Exception as e:
        logger.error(f"Claude API error during follow-up: {e}")
        out_queue.put(f"\n[Claude unavailable: {e}]\n")
    finally:
        out_queue.put(None)

    return "".join(full_text)


def drain_queue_to_terminal(out_queue: queue.Queue, timeout: float = 120.0) -> str:
    """
    Drain the queue to terminal, streaming output in real-time.
    Returns accumulated full text. Stops at sentinel None.
    """
    from ui import stream_chunk
    full_text = []
    elapsed = 0.0
    poll_interval = 0.05

    while elapsed < timeout:
        try:
            chunk = out_queue.get(timeout=poll_interval)
            if chunk is None:
                break
            stream_chunk(chunk)
            full_text.append(chunk)
        except queue.Empty:
            elapsed += poll_interval

    print()  # newline after streaming
    return "".join(full_text)
