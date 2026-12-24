from soundweave.engine import FlowEngine
from soundweave.db import get_db


def _insert_track(db_path, uri="spotify:track:1", title="Song"):
    conn = get_db(db_path)
    conn.execute(
        "INSERT INTO tracks (uri, title, source, energy, valence, danceability, "
        "tempo, loudness, speechiness, acousticness, instrumentalness, liveness, "
        "popularity) VALUES (?, ?, 'liked', 0.8, 0.7, 0.6, 120, -5, 0.1, 0.2, "
        "0.0, 0.1, 50)",
        (uri, title),
    )
    conn.execute(
        "INSERT INTO user_tracks (user_id, track_uri, source) "
        "VALUES ('primary', ?, 'liked')",
        (uri,),
    )
    conn.commit()
    conn.close()


def test_engine_per_user_model(test_db):
    _insert_track(test_db)
    e1 = FlowEngine(test_db, user_id="primary")
    e2 = FlowEngine(test_db, user_id="kenya")
    assert e1.user_id != e2.user_id


def test_engine_records_user_id_on_event(test_db):
    _insert_track(test_db)
    e = FlowEngine(test_db, user_id="primary")
    e.record_event("spotify:track:1", "like")
    conn = get_db(test_db)
    row = conn.execute(
        "SELECT user_id FROM events ORDER BY id DESC LIMIT 1"
    ).fetchone()
    assert row["user_id"] == "primary"
    conn.close()


def test_featureless_tracks_excluded_from_scoring(test_db):
    conn = get_db(test_db)
    conn.execute(
        "INSERT INTO tracks (uri, title, source, energy, valence, danceability, "
        "tempo, loudness, speechiness, acousticness, instrumentalness, liveness, "
        "popularity) VALUES ('spotify:track:1', 'Featured', 'liked', 0.8, 0.7, "
        "0.6, 120, -5, 0.1, 0.2, 0.0, 0.1, 50)"
    )
    conn.execute(
        "INSERT INTO tracks (uri, title, source) "
        "VALUES ('spotify:track:2', 'Featureless', 'liked')"
    )
    conn.execute(
        "INSERT INTO user_tracks (user_id, track_uri, source) "
        "VALUES ('primary', 'spotify:track:1', 'liked')"
    )
    conn.execute(
        "INSERT INTO user_tracks (user_id, track_uri, source) "
        "VALUES ('primary', 'spotify:track:2', 'liked')"
    )
    conn.commit()
    conn.close()
    e = FlowEngine(test_db, user_id="primary")
    pick, explanation = e.pick_next()
    assert pick["uri"] == "spotify:track:1"
