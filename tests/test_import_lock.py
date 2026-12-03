import json
import subprocess
import sys

import pytest

from riftlab import compare, ingest
from riftlab.import_lock import ImportBusy, holder, import_lock


def test_lock_is_exclusive_and_released(tmp_path):
    path = tmp_path / "import.lock"
    with import_lock("synchro", path):
        assert holder(path)["name"] == "synchro"
        with pytest.raises(ImportBusy, match="synchro"), import_lock("riftlab.compare", path):
            pass
    assert not path.exists()
    with import_lock("riftlab.compare", path):  # free again
        pass


def test_lock_released_after_an_error(tmp_path):
    path = tmp_path / "import.lock"
    with pytest.raises(RuntimeError), import_lock("synchro", path):
        raise RuntimeError
    assert holder(path) is None and not path.exists()


def test_lock_of_a_dead_process_is_taken_over(tmp_path):
    dead = subprocess.run([sys.executable, "-c", "import os; print(os.getpid())"],
                          capture_output=True, text=True, check=True)
    path = tmp_path / "import.lock"
    path.write_text(json.dumps({"pid": int(dead.stdout), "name": "riftlab.compare"}), encoding="utf-8")
    assert holder(path) is None
    with import_lock("synchro", path):
        assert holder(path)["name"] == "synchro"


@pytest.mark.parametrize("module", [ingest, compare])
def test_cli_refuses_while_another_import_runs(module, monkeypatch, capsys):
    monkeypatch.setenv("RIOT_API_KEY", "x")
    monkeypatch.setenv("RIOT_ID", "Player01#TEST")
    monkeypatch.setattr(module, "RiotClient", lambda *a, **k: pytest.fail("no API call while locked"))
    monkeypatch.setattr(module.db, "connect", lambda *a, **k: __import__("sqlite3").connect(":memory:"))
    with import_lock("synchro"):
        assert module.main([]) == 1
    assert "déjà en cours (synchro)" in capsys.readouterr().err
