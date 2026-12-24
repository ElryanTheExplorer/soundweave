import pytest
from pathlib import Path
from soundweave.db import init_db


@pytest.fixture
def test_db(tmp_path):
    db_path = tmp_path / "test.db"
    conn = init_db(db_path)
    conn.close()
    return db_path
