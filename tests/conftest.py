import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class FakeTime:
    """Fake clock: sleep() advances time instantly and is recorded."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def fake_time() -> FakeTime:
    return FakeTime()


@pytest.fixture(autouse=True)
def isolated_import_lock(tmp_path, monkeypatch):
    """Never touch data/import.lock: a running server or import must not break the tests."""
    monkeypatch.setattr("riftlab.import_lock.LOCK_FILE", tmp_path / "import.lock")
