from pathlib import Path
from . import MusicAdapter
from ..db import get_db


class LocalAdapter(MusicAdapter):
    name = "local"

    def __init__(self, db_path: Path | str | None = None):
        self._db_path = db_path

    def _conn(self):
        return get_db(self._db_path)

    async def search(self, query: str, limit: int = 20) -> list[dict]:
        conn = self._conn()
        rows = conn.execute(
            "SELECT * FROM tracks WHERE title LIKE ? OR artists LIKE ? LIMIT ?",
            (f"%{query}%", f"%{query}%", limit),
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    async def get_features(self, track_id: str) -> dict | None:
        conn = self._conn()
        row = conn.execute(
            "SELECT energy, valence, tempo, camelot, effective_bpm, danceability, "
            "acousticness, instrumentalness, liveness, speechiness, loudness, "
            "key, mode, time_signature "
            "FROM tracks WHERE uri = ?",
            (track_id,),
        ).fetchone()
        conn.close()
        if not row:
            return None
        return dict(row)

    async def sync_library(self, user_id: str) -> dict:
        return {"status": "noop", "reason": "local files ingested via CSV"}

    def playback_info(self, track_id: str, client_type: str = "desktop") -> dict:
        return {
            "method": "audio_element",
            "url": f"/api/audio/{track_id}",
        }

    def can_play(self) -> bool:
        return True
