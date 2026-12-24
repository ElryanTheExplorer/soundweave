from .db import get_db, get_user, create_user, get_or_create_default_user


def get_current_user(user_id: str | None, db_path=None) -> dict:
    conn = get_db(db_path)
    if user_id is None:
        user = get_or_create_default_user(conn)
    else:
        user = get_user(conn, user_id)
        if not user:
            conn.close()
            raise ValueError(f"User '{user_id}' not found")
    conn.close()
    return user


def create_new_user(name: str, display_name: str, db_path=None) -> dict:
    conn = get_db(db_path)
    user = create_user(conn, name, name, display_name)
    conn.close()
    return user
