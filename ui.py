"""ANSI terminal output helpers."""

import sys

# ANSI color codes
RESET  = "\033[0m"
BOLD   = "\033[1m"
DIM    = "\033[2m"
GREEN  = "\033[32m"
YELLOW = "\033[33m"
CYAN   = "\033[36m"
RED    = "\033[31m"
BLUE   = "\033[34m"
MAGENTA = "\033[35m"
WHITE  = "\033[37m"
BG_BLUE = "\033[44m"


def header(text: str) -> None:
    print(f"\n{BOLD}{BG_BLUE} {text} {RESET}\n")


def info(text: str) -> None:
    print(f"{CYAN}[INFO]{RESET} {text}")


def success(text: str) -> None:
    print(f"{GREEN}[OK]{RESET} {text}")


def warn(text: str) -> None:
    print(f"{YELLOW}[WARN]{RESET} {text}", file=sys.stderr)


def error(text: str) -> None:
    print(f"{RED}[ERROR]{RESET} {text}", file=sys.stderr)


def pick_line(pick_num: int, round_num: int, team: str, player: str, pos: str, is_mine: bool = False) -> None:
    color = GREEN if is_mine else WHITE
    marker = " ◄ YOU" if is_mine else ""
    print(f"  {DIM}Pick {pick_num:>3} (R{round_num}){RESET}  {color}{team:<30}{RESET}  "
          f"{BOLD}{player:<25}{RESET}  {DIM}{pos}{RESET}{marker}")


def status_line(round_num: int, pick_num: int, picks_until: int | str) -> None:
    if picks_until == 0:
        turn_str = f"{GREEN}{BOLD}YOUR TURN{RESET}"
    elif picks_until == -1 or picks_until == "unknown":
        turn_str = f"{DIM}(draft order unknown){RESET}"
    else:
        turn_str = f"{YELLOW}{picks_until} pick(s) until your turn{RESET}"
    print(f"\n{BOLD}Round {round_num}, Pick {pick_num}{RESET} — {turn_str}")


def recommendation_header() -> None:
    print(f"\n{BOLD}{GREEN}{'─' * 60}{RESET}")
    print(f"{BOLD}{GREEN}  CLAUDE'S RECOMMENDATION{RESET}")
    print(f"{BOLD}{GREEN}{'─' * 60}{RESET}\n")


def stream_chunk(text: str) -> None:
    """Print a streamed chunk without newline."""
    print(text, end="", flush=True)


def prompt_input(msg: str) -> str:
    return input(f"\n{BOLD}{CYAN}{msg}{RESET} ").strip()


def roster_table(my_picks: list[dict]) -> None:
    """Print current roster."""
    if not my_picks:
        print(f"  {DIM}(no picks yet){RESET}")
        return
    print(f"\n{BOLD}My Roster ({len(my_picks)} players):{RESET}")
    for p in my_picks:
        print(f"  {p.get('player_name', p.get('player_key', '?')):<25}  "
              f"{DIM}{p.get('positions', '')}{RESET}")


def top_available_table(players, n: int = 15) -> None:
    """Print top available players table."""
    if players is None or len(players) == 0:
        print(f"  {DIM}(no rankings loaded){RESET}")
        return
    print(f"\n{BOLD}Top {min(n, len(players))} Available:{RESET}")
    print(f"  {'#':<4} {'Name':<25} {'Pos':<8} {'Team':<6} {'Score':>7}  {'ABS':<5} {'Tag'}")
    print(f"  {DIM}{'─'*70}{RESET}")
    for i, row in players.head(n).iterrows():
        print(f"  {row.get('rank', i+1):<4} {str(row.get('name','')):<25} "
              f"{str(row.get('positions','')):<8} {str(row.get('team','')):<6} "
              f"{row.get('composite_score', 0):>7.2f}  "
              f"{str(row.get('abs_flag','')):<5} {row.get('upside_flag','')}")


def waiting_for_draft() -> None:
    print(f"{DIM}Waiting for draft to start...{RESET}", end="\r")


def draft_complete(my_picks: list[dict]) -> None:
    header("DRAFT COMPLETE")
    roster_table(my_picks)
