# Fantasy Baseball Draft Assistant

An AI-powered terminal assistant for Yahoo Fantasy Baseball snake drafts. It tracks the live draft in real time, maintains z-score rankings adjusted for your league's scoring categories, and streams pick recommendations via Claude (Anthropic).

## Features

- **Real-time draft tracking** — polls Yahoo Fantasy API every 10 seconds and updates draft state instantly
- **Z-score rankings** — composite player rankings built from pybaseball stats, weighted per your league's categories
- **ABS rule adjustment** — scoring adjustments for the Automated Ball-Strike system's impact on player values
- **AI recommendations** — streams pick suggestions with reasoning using Claude, triggered automatically 2 picks before your turn
- **Interactive Q&A** — ask questions about any player mid-draft; Claude responds with full context
- **Snake order awareness** — tracks your position through all rounds and flags your upcoming picks

## Prerequisites

- Python 3.10+
- A [Yahoo Fantasy Sports Developer App](https://developer.yahoo.com/apps/) with Fantasy Sports read access
- An [Anthropic API key](https://console.anthropic.com/)

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Yahoo OAuth

Create `oauth2.json` in the project root with your Yahoo app credentials:

```json
{
  "consumer_key": "YOUR_CONSUMER_KEY",
  "consumer_secret": "YOUR_CONSUMER_SECRET"
}
```

On first run the assistant will open a browser window to complete the OAuth flow. Subsequent runs reuse the stored token automatically.

### 3. Set your Anthropic API key

```bash
export ANTHROPIC_API_KEY=your_key_here
```

### 4. Configure your league

Edit `config.py` to match your league's scoring categories, roster slots, and number of teams. The defaults reflect a 14-team snake draft with standard Roto-plus categories — adjust as needed.

## Usage

### Live draft mode

```bash
python3.10 main.py --league-id YOUR_LEAGUE_ID --my-team-key YOUR_TEAM_KEY
```

Example team key format: `411.l.12345.t.3`

### View rankings only (no draft required)

```bash
python3.10 main.py --rankings-only --top-n 50
```

### Additional options

| Flag | Default | Description |
|------|---------|-------------|
| `--model` | `claude-sonnet-4-6` | Claude model ID |
| `--poll-interval` | `10` | Seconds between API polls |
| `--refresh-stats` | off | Force re-fetch stats from pybaseball (ignores cache) |
| `--top-n` | `30` | Number of players shown with `--rankings-only` |
| `--verbose` | off | Enable debug logging |

### Connectivity tests

```bash
# Test Yahoo API
python3.10 test_connection.py --league-id YOUR_LEAGUE_ID

# Test Claude API
python3.10 test_claude.py
```

## File Overview

| File | Purpose |
|------|---------|
| `main.py` | CLI entry point, wires all phases |
| `draft_loop.py` | Poll loop, prefetch thread, Q&A handler |
| `draft_state.py` | DraftState, snake order logic |
| `player_scorer.py` | Z-score ranking computation |
| `claude_client.py` | Prompt assembly and streaming |
| `yahoo_client.py` | Yahoo Fantasy API wrapper |
| `stats_fetcher.py` | pybaseball fetch and pickle cache |
| `abs_adjustment.py` | ABS rule impact scoring |
| `rankings.py` | Rankings cache and availability filter |
| `auth.py` | Yahoo OAuth lifecycle |
| `config.py` | All tunable parameters |
| `ui.py` | ANSI terminal output helpers |

## Cached Files (gitignored)

- `oauth2.json` — Yahoo OAuth tokens (contains secrets, never commit)
- `stats_cache.pkl` — Cached pybaseball stats (~3 MB)
- `player_rankings.csv` — Pre-computed rankings

## License

MIT
