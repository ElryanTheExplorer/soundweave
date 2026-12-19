import os
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import BaseModel
from typing import Optional

from .db import init_db, ingest_csv, ingest_skip_history, get_db, DB_PATH
from .engine import FlowEngine

app = FastAPI(title="SoundWeave")
engine: FlowEngine = None
current_track: dict = None


class EventRequest(BaseModel):
    track_uri: str
    event_type: str
    position_ms: Optional[int] = None
    duration_ms: Optional[int] = None


class EnergyRequest(BaseModel):
    slope: float


@app.on_event("startup")
def startup():
    global engine
    conn = init_db()
    conn.close()
    engine = FlowEngine()
    engine.model.compute_stats()
    engine.model.save_state()


@app.post("/api/ingest")
def ingest_data(liked_csv: str = "", saved_csv: str = "", skip_json: str = ""):
    conn = init_db()
    result = {}
    if liked_csv and os.path.exists(liked_csv):
        ins, skip = ingest_csv(conn, liked_csv, "liked")
        result["liked"] = {"inserted": ins, "skipped": skip}
    if saved_csv and os.path.exists(saved_csv):
        ins, skip = ingest_csv(conn, saved_csv, "saved_album")
        result["saved_albums"] = {"inserted": ins, "skipped": skip}
    if skip_json and os.path.exists(skip_json):
        imported = ingest_skip_history(conn, skip_json)
        result["skip_history"] = {"imported": imported}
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
    conn.close()
    return {
        "liked_tracks": liked,
        "saved_album_tracks": saved,
        "total_events": events,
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
        req.track_uri, req.event_type, req.position_ms, req.duration_ms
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


@app.get("/api/explain/{track_uri:path}")
def explain_track(track_uri: str):
    conn = get_db()
    track = conn.execute("SELECT * FROM tracks WHERE uri = ?", (track_uri,)).fetchone()
    conn.close()
    if not track:
        raise HTTPException(404, "Track not found")
    track = dict(track)
    score = engine.model.score_track(track)
    contributions = engine.model.explain_score(track)
    return {"track": track, "score": score, "contributions": contributions}


@app.get("/api/search")
def search_tracks(q: str, limit: int = 20):
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM tracks WHERE title LIKE ? OR artists LIKE ? LIMIT ?",
        (f"%{q}%", f"%{q}%", limit),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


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
