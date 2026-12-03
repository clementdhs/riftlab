"""Front-end build on launch: npm is never really run, a fake runner records the commands."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from riftlab import serve, webbuild


def touch(path: Path, mtime: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x", encoding="utf-8")
    os.utime(path, (mtime, mtime))


@pytest.fixture
def web(tmp_path: Path) -> Path:
    """A built, installed front: dist at t=200, sources at t=100, node_modules at t=150."""
    web = tmp_path / "web"
    for name in ("index.html", "package.json", "package-lock.json", "vite.config.ts", "tsconfig.json"):
        touch(web / name, 100)
    touch(web / "src" / "main.ts", 100)
    touch(web / "src" / "components" / "Card.vue", 100)
    touch(web / "node_modules" / ".package-lock.json", 150)
    touch(web / "dist" / "index.html", 200)
    return web


class FakeRunner:
    def __init__(self, web: Path, fail: str | None = None, wipe_dist: bool = False) -> None:
        self.web, self.fail, self.wipe_dist = web, fail, wipe_dist
        self.commands: list[list[str]] = []

    def __call__(self, command: list[str], cwd: Path) -> subprocess.CompletedProcess:
        assert cwd == self.web
        self.commands.append(command[1:])
        step = command[-1]
        if self.wipe_dist:
            (self.web / "dist" / "index.html").unlink(missing_ok=True)
        if step == self.fail:
            return subprocess.CompletedProcess(command, 1)
        if step == "build":
            touch(self.web / "dist" / "index.html", 300)
        return subprocess.CompletedProcess(command, 0)


@pytest.fixture
def npm(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(webbuild.shutil, "which", lambda name: f"C:/node/{name}")


def test_up_to_date_front_is_not_rebuilt(web: Path, npm: None) -> None:
    runner = FakeRunner(web)
    assert not webbuild.needs_build(web)
    assert webbuild.ensure_front(web, run=runner)
    assert runner.commands == []


@pytest.mark.parametrize("changed", ["src/components/Card.vue", "index.html", "package.json", "vite.config.ts"])
def test_newer_source_triggers_build(web: Path, npm: None, changed: str) -> None:
    os.utime(web / changed, (250, 250))
    runner = FakeRunner(web)
    assert webbuild.ensure_front(web, run=runner)
    assert runner.commands == [["run", "build"]]


def test_newer_test_file_does_not_trigger_build(web: Path) -> None:
    touch(web / "src" / "format.test.ts", 250)
    assert not webbuild.needs_build(web)


def test_missing_dist_triggers_build(web: Path, npm: None) -> None:
    (web / "dist" / "index.html").unlink()
    runner = FakeRunner(web)
    assert webbuild.ensure_front(web, run=runner)
    assert runner.commands == [["run", "build"]]
    assert (web / "dist" / "index.html").is_file()


def test_missing_node_modules_runs_npm_ci_first(web: Path, npm: None) -> None:
    (web / "node_modules" / ".package-lock.json").unlink()
    (web / "dist" / "index.html").unlink()
    runner = FakeRunner(web)
    assert webbuild.ensure_front(web, run=runner)
    assert runner.commands == [["ci"], ["run", "build"]]


def test_newer_lockfile_runs_npm_ci(web: Path, npm: None) -> None:
    os.utime(web / "package-lock.json", (250, 250))
    runner = FakeRunner(web)
    assert webbuild.ensure_front(web, run=runner)
    assert runner.commands == [["ci"], ["run", "build"]]


def test_npm_is_called_by_full_path_without_shell(web: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []
    monkeypatch.setattr(webbuild.shutil, "which", lambda name: asked.append(name) or f"C:/node/{name}")
    monkeypatch.setattr(webbuild.os, "name", "nt")
    calls: list[tuple] = []
    (web / "dist" / "index.html").unlink()

    def run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        calls.append((command, kwargs))
        touch(web / "dist" / "index.html", 300)
        return subprocess.CompletedProcess(command, 0)

    assert webbuild.ensure_front(web, run=run)
    assert asked == ["npm.cmd"]
    assert calls == [(["C:/node/npm.cmd", "run", "build"], {"cwd": web})]


def test_no_npm_with_old_dist_starts_anyway(web: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(webbuild.shutil, "which", lambda name: None)
    os.utime(web / "src" / "main.ts", (250, 250))
    assert webbuild.ensure_front(web, run=FakeRunner(web))
    err = capsys.readouterr().err
    assert "npm est introuvable" in err and "ancienne interface" in err


def test_no_npm_without_dist_stops(web: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(webbuild.shutil, "which", lambda name: None)
    (web / "dist" / "index.html").unlink()
    assert not webbuild.ensure_front(web, run=FakeRunner(web))
    assert "ne peut pas démarrer" in capsys.readouterr().err


def test_failed_build_keeps_old_dist(web: Path, npm: None, capsys) -> None:
    os.utime(web / "src" / "main.ts", (250, 250))
    runner = FakeRunner(web, fail="build")
    assert webbuild.ensure_front(web, run=runner)
    assert "Échec de « run build »" in capsys.readouterr().err


def test_failed_build_that_emptied_dist_stops(web: Path, npm: None) -> None:
    os.utime(web / "src" / "main.ts", (250, 250))
    assert not webbuild.ensure_front(web, run=FakeRunner(web, fail="build", wipe_dist=True))


def test_failed_npm_ci_stops_before_build(web: Path, npm: None) -> None:
    (web / "node_modules" / ".package-lock.json").unlink()
    (web / "dist" / "index.html").unlink()
    runner = FakeRunner(web, fail="ci")
    assert not webbuild.ensure_front(web, run=runner)
    assert runner.commands == [["ci"]]


def test_npm_that_cannot_start(web: Path, npm: None, capsys) -> None:
    os.utime(web / "src" / "main.ts", (250, 250))

    def run(command: list[str], cwd: Path) -> subprocess.CompletedProcess:
        raise OSError("accès refusé")

    assert webbuild.ensure_front(web, run=run)
    assert "Impossible de lancer npm" in capsys.readouterr().err


# --- serve --------------------------------------------------------------------------------


@pytest.fixture
def launched(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    started: list[str] = []
    monkeypatch.setattr(serve.uvicorn, "run", lambda app, **kw: started.append(app))
    return started


def test_serve_builds_then_starts(monkeypatch, launched: list[str]) -> None:
    called: list[bool] = []
    monkeypatch.setattr(serve, "ensure_front", lambda: called.append(True) or True)
    assert serve.main(["--no-browser"]) == 0
    assert called and launched == ["riftlab.api.main:app"]


def test_serve_stops_without_front(monkeypatch, launched: list[str]) -> None:
    monkeypatch.setattr(serve, "ensure_front", lambda: False)
    assert serve.main(["--no-browser"]) == 1
    assert launched == []


def test_serve_no_build_skips_the_check(monkeypatch, tmp_path: Path, launched: list[str]) -> None:
    monkeypatch.setattr(serve, "ensure_front", lambda: pytest.fail("build check should be skipped"))
    touch(tmp_path / "dist" / "index.html", 100)
    monkeypatch.setattr(serve, "WEB_DIST", tmp_path / "dist")
    assert serve.main(["--no-browser", "--no-build"]) == 0
    assert launched == ["riftlab.api.main:app"]


def test_serve_no_build_without_dist(monkeypatch, tmp_path: Path, launched: list[str], capsys) -> None:
    monkeypatch.setattr(serve, "WEB_DIST", tmp_path / "dist")
    assert serve.main(["--no-browser", "--no-build"]) == 1
    assert "--no-build" in capsys.readouterr().err
