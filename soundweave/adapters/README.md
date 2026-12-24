# SoundWeave Adapters

Source-agnostic music adapters. Each adapter implements `MusicAdapter` and handles search, feature extraction, library sync, and playback delegation for one music source.

## MusicAdapter ABC

```python
class MusicAdapter(ABC):
    name: str = ""

    async def search(self, query: str, limit: int = 20) -> list[dict]
    async def get_features(self, track_id: str) -> dict | None
    async def sync_library(self, user_id: str) -> dict
    def playback_info(self, track_id: str, client_type: str = "desktop") -> dict
    def can_play(self) -> bool
```

### Method contracts

| Method | Returns | Notes |
|--------|---------|-------|
| `search` | List of `{uri, title, artists, album}` dicts | Empty list if unavailable |
| `get_features` | `{energy, valence, danceability, tempo, ...}` or `None` | Feature keys match the `tracks` table columns |
| `sync_library` | `{synced: int, skipped: int}` or status dict | Writes to `tracks` + `user_tracks` |
| `playback_info` | `{method, url/uri}` | See playback methods below |
| `can_play` | `bool` | Whether this adapter can play audio |

### Playback methods

| Method | Returned by | Frontend behavior |
|--------|------------|-------------------|
| `audio_element` | LocalAdapter | `{method: "audio_element", url: "/api/audio/{uri}"}` — HTML5 audio |
| `spotify_sdk` | SpotifyAdapter (desktop) | `{method: "spotify_sdk", uri: "spotify:track:..."}` — Web Playback SDK |
| `spotify_connect` | SpotifyAdapter (mobile) | `{method: "spotify_connect", uri: "spotify:track:..."}` — opens Spotify app |

## Registration

Adapters register in `server.py` startup:

```python
registry.register("local", LocalAdapter(db_path))
registry.register("spotify", SpotifyAdapter(config, db_path))
```

The frontend queries `GET /api/adapters` to discover available sources and `GET /api/playback/{uri}?client_type=desktop` to negotiate playback.

## Writing a new adapter

1. Create `soundweave/adapters/yoursource.py`
2. Subclass `MusicAdapter`, set `name`, implement all abstract methods
3. Register in `server.py` startup
4. Add tests in `tests/test_yoursource_adapter.py`

Minimal skeleton:

```python
from . import MusicAdapter

class YourAdapter(MusicAdapter):
    name = "yoursource"

    def __init__(self, config, db_path):
        self.config = config
        self.db_path = db_path

    async def search(self, query, limit=20):
        return []

    async def get_features(self, track_id):
        return None

    async def sync_library(self, user_id):
        return {"status": "not_implemented"}

    def playback_info(self, track_id, client_type="desktop"):
        return {"method": "open_external", "uri": track_id}

    def can_play(self):
        return False
```

## Built-in adapters

- **LocalAdapter** — serves tracks from local audio files via the `/api/audio/` endpoint
- **SpotifyAdapter** — Spotify Web API + Playback SDK with OAuth token management
