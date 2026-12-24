import os
import logging
from pathlib import Path
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import BaseModel
from typing import Optional

from .db import (
    init_db, ingest_csv, ingest_skip_history, ingest_streaming_history,
    get_db, get_play_counts, get_time_patterns, DB_PATH,
)
from .engine import FlowEngine

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

app = FastAPI(title="SoundWeave", version="2.0")
engine: FlowEngine = None
current_track: dict = None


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
    type: str  # 'liked', 'saved_albums', 'skip_history', 'streaming_history'


@app.on_event("startup")
def startup():
    global engine
    conn = init_db()
    conn.close()
    engine = FlowEngine()
    engine.model.compute_stats()
    engine.model.save_state()
    log.info("SoundWeave v2 started — Thompson sampling, session-aware")


@app.post("/api/ingest")
def ingest_data(req: IngestRequest):
    if not os.path.exists(req.path):
        raise HTTPException(404, f"File not found: {req.path}")

    conn = init_db()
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
    engine.model.compute_stats()
    engine.model.save_state()
    return result


@app.get("/api/stats")
def stats():
    conn = get_db()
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
def next_track():
    global current_track
    pick, explanation = engine.pick_next(current_track)
    current_track = pick
    return {"track": pick, "explanation": explanation}


@app.get("/api/queue")
def get_queue(n: int = 5):
    return engine.get_queue(current_track, n)


@app.post("/api/event")
def record_event(req: EventRequest):
    engine.record_event(
        req.track_uri, req.event_type,
        req.position_ms, req.duration_ms, req.context,
    )
    return {
        "recorded": req.event_type,
        "model_state": engine.get_model_state(),
    }


@app.post("/api/energy")
def set_energy(req: EnergyRequest):
    engine.set_energy_slope(req.slope)
    return {"energy_slope": req.slope}


@app.get("/api/model")
def model_state():
    return engine.get_model_state()


@app.get("/api/exploration")
def exploration_stats():
    return engine.model.get_exploration_stats()


@app.get("/api/explain/{track_uri:path}")
def explain_track(track_uri: str):
    conn = get_db()
    track = conn.execute("SELECT * FROM tracks WHERE uri = ?", (track_uri,)).fetchone()
    conn.close()
    if not track:
        raise HTTPException(404, "Track not found")
    track = dict(track)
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
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM tracks WHERE title LIKE ? OR artists LIKE ? LIMIT ?",
        (f"%{q}%", f"%{q}%", limit),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/api/play/{track_uri:path}")
def play_track(track_uri: str):
    """Set a specific track as current."""
    global current_track
    conn = get_db()
    track = conn.execute(
        "SELECT * FROM tracks WHERE uri = ?", (track_uri,)
    ).fetchone()
    conn.close()
    if not track:
        raise HTTPException(404, "Track not found")
    current_track = dict(track)
    engine.recently_played.append(current_track["uri"])
    return {"track": current_track}


@app.get("/api/history")
def event_history(limit: int = 50):
    conn = get_db()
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
    conn = get_db()
    counts = get_play_counts(conn)
    conn.close()
    return counts[:limit]


@app.get("/api/time-patterns")
def time_patterns():
    conn = get_db()
    patterns = get_time_patterns(conn)
    conn.close()
    return patterns


@app.get("/api/sessions")
def list_sessions(limit: int = 20):
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM sessions ORDER BY started_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/analyze")
def trigger_analysis(background_tasks: BackgroundTasks, limit: int = 10):
    """Trigger background audio analysis for tracks with local files."""
    from .analyze import analyze_library
    background_tasks.add_task(analyze_library, limit=limit)
    return {"status": "started", "limit": limit}


@app.post("/api/analyze/mert-backfill")
def trigger_mert_backfill(background_tasks: BackgroundTasks, limit: int = 50):
    """MERT-only backfill for tracks already analyzed but missing embeddings."""
    from .analyze import backfill_mert
    background_tasks.add_task(backfill_mert, limit=limit)
    return {"status": "started", "limit": limit}


@app.post("/api/musicbrainz/enrich")
def trigger_musicbrainz(background_tasks: BackgroundTasks, limit: int = 100):
    """Trigger background MusicBrainz ISRC lookup."""
    from .musicbrainz import enrich_library
    background_tasks.add_task(enrich_library, limit=limit)
    return {"status": "started", "limit": limit}


@app.get("/api/ledger")
def ledger_summary():
    """Artist payment ledger summary."""
    from .ledger import get_ledger_summary, compute_artist_debts
    compute_artist_debts()
    return get_ledger_summary()


@app.get("/api/ledger/unpaid")
def ledger_unpaid(limit: int = 50):
    """Artists sorted by outstanding balance."""
    from .ledger import get_unpaid_artists
    return get_unpaid_artists(limit=limit)


@app.post("/api/ledger/purchase")
def ledger_purchase(artist: str, amount: float, album: str = "",
                    purchase_type: str = "album", platform: str = "",
                    format: str = "flac"):
    """Record a purchase."""
    from .ledger import record_purchase
    record_purchase(artist=artist, album=album, amount=amount,
                    purchase_type=purchase_type, platform=platform,
                    format=format)
    return {"status": "recorded", "artist": artist, "amount": amount}


@app.get("/api/audio/{track_uri:path}")
def serve_audio(track_uri: str):
    conn = get_db()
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


@app.get("/", response_class=HTMLResponse)
def index():
    html_path = Path(__file__).parent / "static" / "index.html"
    return html_path.read_text()
