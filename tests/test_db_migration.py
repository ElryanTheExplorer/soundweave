from soundweave.db import init_db, get_db


def test_new_db_has_users_table(test_db):
    conn = get_db(test_db)
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()]
    assert "users" in tables
    assert "user_tracks" in tables
    conn.close()


def test_new_db_has_user_id_columns(test_db):
    conn = get_db(test_db)
    event_cols = [r[1] for r in conn.execute("PRAGMA table_info(events)").fetchall()]
    assert "user_id" in event_cols
    session_cols = [r[1] for r in conn.execute("PRAGMA table_info(sessions)").fetchall()]
    assert "user_id" in session_cols
    conn.close()


def test_migration_preserves_existing_events(test_db):
    conn = get_db(test_db)
    conn.execute("INSERT INTO tracks (uri, title, source) VALUES ('spotify:track:abc', 'Test', 'liked')")
    conn.execute("INSERT INTO events (timestamp, track_uri, event_type) VALUES ('2026-01-01', 'spotify:track:abc', 'like')")
    conn.commit()
    conn.close()
    conn = init_db(test_db)
    row = conn.execute("SELECT user_id FROM events WHERE track_uri = 'spotify:track:abc'").fetchone()
    assert row["user_id"] == "primary"
    conn.close()


def test_migration_creates_default_user(test_db):
    from soundweave.db import get_user
    conn = init_db(test_db)
    user = get_user(conn, "primary")
    assert user is not None
    assert user["name"] == "primary"
    conn.close()
