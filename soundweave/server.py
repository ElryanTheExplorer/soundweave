import os
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse, RedirectResponse
from pydantic import BaseModel
from typing import Optional

from .db import (
    init_db, ingest_csv, ingest_skip_history, ingest_streaming_history,
    get_db, get_play_counts, get_time_patterns, DB_PATH,
)
from .engine import FlowEngine
from .auth import get_current_user, create_new_user
from .adapters import AdapterRegistry
from .adapters.local import LocalAdapter
from .adapters.spotify import SpotifyAdapter
from .config import Config

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

engines: dict[str, FlowEngine] = {}
current_tracks: dict[str, dict] = {}
registry = AdapterRegistry()

_config_db_path = None
_spotify_adapter: SpotifyAdapter | None = None


def _db_path():
    return _config_db_path or DB_PATH


def _get_engine(user_id: str | None = None) -> FlowEngine:
    uid = user_id or "primary"
    if uid not in engines:
        db = _db_path()
        conn = init_db(db)
        conn.close()
        eng = FlowEngine(db, user_id=uid)
        eng.model.compute_stats()
        eng.model.save_state()
        engines[uid] = eng
    return engines[uid]


@asynccontextmanager
async def lifespan(app):
    global _spotify_adapter
    db = _db_path()
    conn = init_db(db)
    conn.close()
    registry.register("local", LocalAdapter(db))
    cfg = Config.load()
    if cfg.spotify_client_id:
        _spotify_adapter = SpotifyAdapter(cfg, db)
        registry.register("spotify", _spotify_adapter)
    _get_engine("primary")
    log.info("SoundWeave v3 started — adapters, multi-user, Thompson sampling")
    yield
    engines.clear()


app = FastAPI(title="SoundWeave", version="3.0", lifespan=lifespan)


class EventRequest(BaseModel):
    track_uri: str
    event_type: str
    position_ms: Optional[int] = None
    duration_ms: Optional[int] = None
    context: Optional[dict] = None


class EnergyRequest(BaseModel):
    slope: float


class IngestRequest(BaseModel):
    path: str
    type: str


class CreateUserRequest(BaseModel):
    name: str
    display_name: str


@app.get("/api/users")
def list_users():
    conn = get_db(_db_path())
    rows = conn.execute("SELECT * FROM users").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/users")
def create_user_endpoint(req: CreateUserRequest):
    return create_new_user(req.name, req.display_name, _db_path())


@app.get("/api/user/{user_id}")
def get_user_endpoint(user_id: str):
    user = get_current_user(user_id, _db_path())
    return user


@app.post("/api/ingest")
def ingest_data(req: IngestRequest, user: str | None = None):
    if not os.path.exists(req.path):
        raise HTTPException(404, f"File not found: {req.path}")

    db = _db_path()
    conn = init_db(db)
    result = {}

    if req.type == "liked":
        ins, skip = ingest_csv(conn, req.path, "liked")
        result = {"inserted": ins, "skipped": skip}
    elif req.type == "saved_albums":
        ins, skip = ingest_csv(conn, req.path, "saved_album")
        result = {"inserted": ins, "skipped": skip}
    elif req.type == "skip_history":
        imported = ingest_skip_history(conn, req.path)
        result = {"imported": imported}
    elif req.type == "streaming_history":
        imported, events = ingest_streaming_history(conn, req.path)
        result = {"imported": imported, "events_created": events}
    else:
        raise HTTPException(400, f"Unknown type: {req.type}")

    conn.close()
    engine = _get_engine(user)
    engine.model.compute_stats()
    engine.model.save_state()
    return result


@app.get("/api/stats")
def stats(user: str | None = None):
    conn = get_db(_db_path())
    liked = conn.execute("SELECT COUNT(*) as n FROM tracks WHERE source = 'liked'").fetchone()["n"]
    saved = conn.execute("SELECT COUNT(*) as n FROM tracks WHERE source = 'saved_album'").fetchone()["n"]
    events = conn.execute("SELECT COUNT(*) as n FROM events").fetchone()["n"]
    analyzed = conn.execute("SELECT COUNT(*) as n FROM tracks WHERE analysis_status = 'analyzed'").fetchone()["n"]

    streaming = 0
    try:
        streaming = conn.execute("SELECT COUNT(*) as n FROM streaming_history").fetchone()["n"]
    except Exception:
        pass

    sessions = 0
    try:
        sessions = conn.execute("SELECT COUNT(*) as n FROM sessions").fetchone()["n"]
    except Exception:
        pass

    conn.close()
    engine = _get_engine(user)
    return {
        "liked_tracks": liked,
        "saved_album_tracks": saved,
        "total_events": events,
        "streaming_history": streaming,
        "analyzed_tracks": analyzed,
        "sessions": sessions,
        "model": engine.get_model_state(),
    }


@app.get("/api/next")
def next_track(user: str | None = None):
    engine = _get_engine(user)
    uid = user or "primary"
    pick, explanation = engine.pick_next(current_tracks.get(uid))
    current_tracks[uid] = pick
    return {"track": pick, "explanation": explanation}


@app.get("/api/queue")
def get_queue(n: int = 5, user: str | None = None):
    engine = _get_engine(user)
    uid = user or "primary"
    return engine.get_queue(current_tracks.get(uid), n)


@app.post("/api/event")
def record_event(req: EventRequest, user: str | None = None):
    engine = _get_engine(user)
    engine.record_event(
        req.track_uri, req.event_type,
        req.position_ms, req.duration_ms, req.context,
    )
    return {
        "recorded": req.event_type,
        "model_state": engine.get_model_state(),
    }


@app.post("/api/energy")
def set_energy(req: EnergyRequest, user: str | None = None):
    engine = _get_engine(user)
    engine.set_energy_slope(req.slope)
    return {"energy_slope": req.slope}


@app.get("/api/model")
def model_state(user: str | None = None):
    engine = _get_engine(user)
    return engine.get_model_state()


@app.get("/api/exploration")
def exploration_stats(user: str | None = None):
    engine = _get_engine(user)
    return engine.model.get_exploration_stats()


@app.get("/api/explain/{track_uri:path}")
def explain_track(track_uri: str, user: str | None = None):
    conn = get_db(_db_path())
    track = conn.execute("SELECT * FROM tracks WHERE uri = ?", (track_uri,)).fetchone()
    conn.close()
    if not track:
        raise HTTPException(404, "Track not found")
    track = dict(track)
    engine = _get_engine(user)
    score = engine.model.score_track(track)
    sampled = engine.model.sample_score(track)
    contributions = engine.model.explain_score(track)
    return {
        "track": track,
        "score_exploit": score,
        "score_sampled": sampled,
        "contributions": contributions,
    }


@app.get("/api/search")
def search_tracks(q: str, limit: int = 20):
    conn = get_db(_db_path())
    rows = conn.execute(
        "SELECT * FROM tracks WHERE title LIKE ? OR artists LIKE ? LIMIT ?",
        (f"%{q}%", f"%{q}%", limit),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/api/play/{track_uri:path}")
def play_track(track_uri: str, user: str | None = None):
    engine = _get_engine(user)
    uid = user or "primary"
    conn = get_db(_db_path())
    track = conn.execute(
        "SELECT * FROM tracks WHERE uri = ?", (track_uri,)
    ).fetchone()
    conn.close()
    if not track:
        raise HTTPException(404, "Track not found")
    current_tracks[uid] = dict(track)
    engine.recently_played.append(current_tracks[uid]["uri"])
    return {"track": current_tracks[uid]}


@app.get("/api/history")
def event_history(limit: int = 50, user: str | None = None):
    conn = get_db(_db_path())
    if user:
        rows = conn.execute(
            """SELECT e.*, t.title, t.artists
            FROM events e LEFT JOIN tracks t ON e.track_uri = t.uri
            WHERE e.user_id = ?
            ORDER BY e.timestamp DESC LIMIT ?""",
            (user, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            """SELECT e.*, t.title, t.artists
            FROM events e LEFT JOIN tracks t ON e.track_uri = t.uri
            ORDER BY e.timestamp DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/api/play-counts")
def play_counts(limit: int = 50):
    conn = get_db(_db_path())
    counts = get_play_counts(conn)
    conn.close()
    return counts[:limit]


@app.get("/api/time-patterns")
def time_patterns():
    conn = get_db(_db_path())
    patterns = get_time_patterns(conn)
    conn.close()
    return patterns


@app.get("/api/sessions")
def list_sessions(limit: int = 20, user: str | None = None):
    conn = get_db(_db_path())
    if user:
        rows = conn.execute(
            "SELECT * FROM sessions WHERE user_id = ? ORDER BY started_at DESC LIMIT ?",
            (user, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM sessions ORDER BY started_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/analyze")
def trigger_analysis(background_tasks: BackgroundTasks, limit: int = 10):
    from .analyze import analyze_library
    background_tasks.add_task(analyze_library, limit=limit)
    return {"status": "started", "limit": limit}


@app.post("/api/analyze/mert-backfill")
def trigger_mert_backfill(background_tasks: BackgroundTasks, limit: int = 50):
    from .analyze import backfill_mert
    background_tasks.add_task(backfill_mert, limit=limit)
    return {"status": "started", "limit": limit}


@app.post("/api/musicbrainz/enrich")
def trigger_musicbrainz(background_tasks: BackgroundTasks, limit: int = 100):
    from .musicbrainz import enrich_library
    background_tasks.add_task(enrich_library, limit=limit)
    return {"status": "started", "limit": limit}


@app.get("/api/ledger")
def ledger_summary():
    from .ledger import get_ledger_summary, compute_artist_debts
    compute_artist_debts()
    return get_ledger_summary()


@app.get("/api/ledger/unpaid")
def ledger_unpaid(limit: int = 50):
    from .ledger import get_unpaid_artists
    return get_unpaid_artists(limit=limit)


@app.post("/api/ledger/purchase")
def ledger_purchase(artist: str, amount: float, album: str = "",
                    purchase_type: str = "album", platform: str = "",
                    format: str = "flac"):
    from .ledger import record_purchase
    record_purchase(artist=artist, album=album, amount=amount,
                    purchase_type=purchase_type, platform=platform,
                    format=format)
    return {"status": "recorded", "artist": artist, "amount": amount}


@app.get("/api/audio/{track_uri:path}")
def serve_audio(track_uri: str):
    conn = get_db(_db_path())
    track = conn.execute(
        "SELECT local_path FROM tracks WHERE uri = ?", (track_uri,)
    ).fetchone()
    conn.close()
    if not track or not track["local_path"]:
        raise HTTPException(404, "No local file for this track")
    path = track["local_path"]
    if not os.path.exists(path):
        raise HTTPException(404, "File not found on disk")
    return FileResponse(path)


@app.get("/api/playback/{track_uri:path}")
def playback_info(track_uri: str, user: str | None = None, client_type: str = "desktop"):
    conn = get_db(_db_path())
    track = conn.execute("SELECT source FROM tracks WHERE uri = ?", (track_uri,)).fetchone()
    conn.close()
    if not track:
        raise HTTPException(404, "Track not found")
    source = track["source"]
    if source in ("liked", "saved_album", "local") or not source.startswith("spotify"):
        adapter = registry.get("local")
    else:
        adapter = registry.get("spotify") or registry.get("local")
    if not adapter:
        raise HTTPException(404, "No adapter available")
    return adapter.playback_info(track_uri, client_type)


@app.get("/api/adapters")
def list_adapters():
    return {"adapters": registry.list()}


@app.get("/auth/spotify")
def auth_spotify(user: str = "primary"):
    if not _spotify_adapter:
        raise HTTPException(404, "Spotify adapter not configured")
    state = _spotify_adapter.generate_auth_state(user)
    url = _spotify_adapter.get_auth_url(state)
    return RedirectResponse(url)


@app.get("/callback")
async def spotify_callback(code: str, state: str):
    if not _spotify_adapter:
        raise HTTPException(404, "Spotify adapter not configured")
    user_id = _spotify_adapter.validate_state(state)
    if not user_id:
        raise HTTPException(400, "Invalid or expired OAuth state")
    await _spotify_adapter.exchange_code(code, user_id)
    return RedirectResponse("/")


app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")


@app.get("/", response_class=HTMLResponse)
def index():
    html_path = Path(__file__).parent / "static" / "index.html"
    return html_path.read_text()
