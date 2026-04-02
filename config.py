from dataclasses import dataclass, field


@dataclass
class Config:
    league_id: str = ""
    my_team_key: str = ""
    model: str = "claude-sonnet-4-6"
    poll_interval: int = 10          # seconds between polls during draft
    predraft_poll_interval: int = 30 # seconds between polls before draft starts
    prefetch_threshold: int = 2      # trigger prefetch when this many picks away
    stats_cache_path: str = "stats_cache.pkl"
    rankings_cache_path: str = "player_rankings.csv"
    oauth_json_path: str = "oauth2.json"
    total_teams: int = 14
    max_response_words: int = 180

    # Roster slot definitions
    active_slots: dict = field(default_factory=lambda: {
        "C": 1, "1B": 1, "2B": 1, "3B": 1, "SS": 1,
        "IF": 1, "OF": 4, "Util": 2, "SP": 3, "RP": 2, "P": 2,
    })
    reserve_slots: dict = field(default_factory=lambda: {
        "BN": 4, "IL": 3, "NA": 1,
    })

    # IF accepts any infielder; Util accepts any; P accepts SP or RP
    slot_eligibility: dict = field(default_factory=lambda: {
        "C": ["C"],
        "1B": ["1B"],
        "2B": ["2B"],
        "3B": ["3B"],
        "SS": ["SS"],
        "IF": ["C", "1B", "2B", "3B", "SS"],
        "OF": ["OF"],
        "Util": ["C", "1B", "2B", "3B", "SS", "OF", "SP", "RP"],
        "SP": ["SP"],
        "RP": ["RP"],
        "P": ["SP", "RP"],
        "BN": ["C", "1B", "2B", "3B", "SS", "OF", "SP", "RP"],
        "IL": ["C", "1B", "2B", "3B", "SS", "OF", "SP", "RP"],
        "NA": ["C", "1B", "2B", "3B", "SS", "OF", "SP", "RP"],
    })
