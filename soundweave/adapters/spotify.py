import json
import uuid
import urllib.parse
from datetime import datetime, timezone, timedelta
from . import MusicAdapter

SPOTIFY_AUTH_URL = "https://accounts.spotify.com/authorize"
SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_API_BASE = "https://api.spotify.com/v1"
SCOPES = "streaming user-read-playback-state user-library-read"


class SpotifyAdapter(MusicAdapter):
    name = "spotify"

    def __init__(self, config, db_path):
        self.config = config
        self.db_path = db_path
        self._pending_states: dict[str, str] = {}

    def playback_info(self, track_id: str, client_type: str = "desktop") -> dict:
        if client_type == "desktop":
            return {"method": "spotify_sdk", "uri": track_id}
        return {"method": "spotify_connect", "uri": track_id}

    def can_play(self) -> bool:
        return True

    async def search(self, query: str, limit: int = 20) -> list[dict]:
        return []

    async def get_features(self, track_id: str) -> dict | None:
        return None

    async def sync_library(self, user_id: str) -> dict:
        return {"status": "not_configured", "reason": "Spotify OAuth required"}

    def get_auth_url(self, state: str) -> str:
        if not self.config.spotify_client_id:
            return ""
        params = {
            "client_id": self.config.spotify_client_id,
            "response_type": "code",
            "redirect_uri": self.config.spotify_redirect_uri,
            "scope": SCOPES,
            "state": state,
        }
        return SPOTIFY_AUTH_URL + "?" + urllib.parse.urlencode(params)

    def generate_auth_state(self, user_id: str) -> str:
        state = str(uuid.uuid4())
        self._pending_states[state] = user_id
        return state

    def validate_state(self, state: str) -> str | None:
        return self._pending_states.pop(state, None)

    async def exchange_code(self, code: str, user_id: str) -> dict:
        import httpx
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                SPOTIFY_TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": self.config.spotify_redirect_uri,
                    "client_id": self.config.spotify_client_id,
                    "client_secret": self.config.spotify_client_secret,
                },
            )
            tokens = resp.json()

        if self.db_path:
            from ..db import get_db
            conn = get_db(self.db_path)
            now = datetime.now(timezone.utc).isoformat()
            adapter_config = json.dumps({
                "spotify": {
                    "access_token": tokens.get("access_token"),
                    "refresh_token": tokens.get("refresh_token"),
                    "expires_at": (datetime.now(timezone.utc) + timedelta(seconds=tokens.get("expires_in", 3600))).isoformat(),
                }
            })
            conn.execute(
                "UPDATE users SET adapter_config = ? WHERE id = ?",
                (adapter_config, user_id),
            )
            conn.commit()
            conn.close()

        return tokens
