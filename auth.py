"""Yahoo OAuth2 lifecycle management."""

import os
import logging
from yahoo_oauth import OAuth2

# Suppress yahoo_oauth's verbose debug output
logging.getLogger("yahoo_oauth").setLevel(logging.WARNING)


def ensure_authenticated(oauth_json_path: str = "oauth2.json") -> OAuth2:
    """
    Initialize OAuth2 and ensure we have valid credentials.
    On first run, opens browser for user authorization.
    Returns authenticated OAuth2 object.
    """
    if not os.path.exists(oauth_json_path):
        raise FileNotFoundError(
            f"OAuth credentials file not found: {oauth_json_path}\n"
            "Create oauth2.json with your consumer_key and consumer_secret."
        )

    print("Initializing Yahoo OAuth...")
    print()
    print("  If a browser opens, authorize the app on Yahoo.")
    print("  You will be redirected to https://localhost:8000/?code=XXXX&state=...")
    print("  The page will show an error (nothing is running on localhost) — that's OK.")
    print("  Copy the 'code' value from the URL bar and paste it when prompted.")
    print()
    oauth = OAuth2(None, None, from_file=oauth_json_path)

    print("Yahoo OAuth authenticated.")
    return oauth


def get_fresh_oauth(oauth: OAuth2) -> OAuth2:
    """Lazily refresh token if expired. Call at top of every yahoo_client function."""
    if not oauth.token_is_valid():
        oauth.refresh_access_token()
    return oauth
