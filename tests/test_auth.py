from soundweave.auth import get_current_user, create_new_user


def test_get_current_user_default(test_db):
    user = get_current_user(None, test_db)
    assert user["id"] == "primary"


def test_create_and_get_user(test_db):
    user = create_new_user("kenya", "Kenya", test_db)
    assert user["id"] == "kenya"
    fetched = get_current_user("kenya", test_db)
    assert fetched["display_name"] == "Kenya"


def test_get_current_user_missing_raises(test_db):
    import pytest
    with pytest.raises(ValueError):
        get_current_user("nonexistent", test_db)
