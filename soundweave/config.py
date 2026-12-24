import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

DEFAULT_USER = "primary"

_DEFAULT_DB = Path(__file__).parent.parent / "soundweave.db"


@dataclass
class Config:
    db_path: Path = field(default_factory=lambda: _DEFAULT_DB)
    music_dir: Path = field(default_factory=lambda: Path("/mnt/secondary/music-pull/library"))
    port: int = 8400
    host: str = "0.0.0.0"
    spotify_client_id: Optional[str] = None
    spotify_client_secret: Optional[str] = None
    spotify_redirect_uri: str = "http://localhost:8400/callback"
    default_user: str = DEFAULT_USER

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "Config":
        if path and path.exists():
            with open(path) as f:
                data = json.load(f)
            return cls(
                db_path=Path(data["db_path"]) if "db_path" in data else _DEFAULT_DB,
                music_dir=Path(data["music_dir"]) if "music_dir" in data else Path("/mnt/secondary/music-pull/library"),
                port=data.get("port", 8400),
                host=data.get("host", "0.0.0.0"),
                spotify_client_id=data.get("spotify_client_id"),
                spotify_client_secret=data.get("spotify_client_secret"),
                spotify_redirect_uri=data.get("spotify_redirect_uri", "http://localhost:8400/callback"),
                default_user=data.get("default_user", DEFAULT_USER),
            )
        return cls()
