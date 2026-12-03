"""Flex games (queue 440) next to solo/duo: import preference and queue filters (issue #8)."""

from riftlab import settings_store
from tests.test_api import _copy_match, client, db_path  # noqa: F401 (pytest fixtures)


def test_sync_imports_solo_and_flex_by_default(tmp_path):
    assert settings_store.load_prefs(tmp_path / "missing.json")["queues"] == [420, 440]
