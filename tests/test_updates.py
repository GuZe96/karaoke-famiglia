"""Aggiornamento automatico e programmi scaricati al primo avvio, senza toccare internet."""
import hashlib
import io
import json
import zipfile

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QDialog

from karaoke import deps, updates
from karaoke.player.base import FakePlayer
from test_ui import make_console


def zipped(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return buf.getvalue()


class Page(io.BytesIO):
    """Risposta finta: rispetta Range, e se `cut` è impostato la rete cade dopo tanti byte."""

    def __init__(self, data, start, cut):
        super().__init__(data[start:][:cut])
        self.status = 206 if start else 200
        self.headers = {"Content-Length": str(len(data) - start)}


@pytest.fixture
def web(monkeypatch):
    pages = {"asked": [], "cut": None}

    def urlopen(req, timeout=0):
        start = int((req.get_header("Range") or "bytes=0-")[6:-1])
        pages["asked"].append(start)
        return Page(pages[req.full_url], start, pages["cut"])
    monkeypatch.setattr(deps.urllib.request, "urlopen", urlopen)
    return pages


def release(tag, data=b"", **kw):
    return {"tag_name": tag, "assets": [{"name": updates.ASSET, "browser_download_url": "https://x/p.zip",
                                         "digest": "sha256:" + hashlib.sha256(data).hexdigest()}], **kw}


def test_only_newer_complete_releases_count():
    assert updates.find_update(release("v1.10.0"), "1.9.3")[0] == "1.10.0"
    for old in ("v1.9.3", "v1.9", "librerie-1", ""):
        assert updates.find_update(release(old), "1.9.3") is None
    assert updates.find_update(release("v2.0.0", prerelease=True), "1.0.0") is None
    no_hash = release("v2.0.0")
    no_hash["assets"][0]["digest"] = None
    assert updates.find_update(no_hash, "1.0.0") is None
    assert updates.find_update({"tag_name": "v2.0.0", "assets": []}, "1.0.0") is None


def test_download_refuses_wrong_file(web, tmp_path):
    web["https://x/a"] = b"altro"
    with pytest.raises(deps.DepsError):
        deps.download("https://x/a", tmp_path / "a", "0" * 64, lambda n: None, lambda: False)
    assert list(tmp_path.iterdir()) == []
    with pytest.raises(deps.DepsError):
        deps.download("http://x/a", tmp_path / "a", "", lambda n: None, lambda: False)


def test_update_is_prepared_then_replaces_files_but_not_data(web, tmp_path, monkeypatch):
    app = tmp_path / "Soprano"
    (app / "_internal").mkdir(parents=True)
    (app / "_internal" / "vecchio.dll").write_text("1")
    (app / updates.EXE).write_text("vecchio")
    (app / "dati").mkdir()
    (app / "dati" / "config.json").write_text("mio")
    data = zipped({f"Soprano/{updates.EXE}": "nuovo", "Soprano/_internal/nuovo.dll": "2"})
    web["https://x/p.zip"] = data
    updates.prepare(app, *updates.find_update(release("v99.0", data)))
    assert updates.ready_version(app) == "99.0" and (app / updates.EXE).read_text() == "vecchio"
    updates.replace_files(updates.staging(app) / "Soprano", app)
    assert (app / updates.EXE).read_text() == "nuovo" and (app / "dati" / "config.json").read_text() == "mio"
    assert [p.name for p in (app / "_internal").iterdir()] == ["nuovo.dll"]
    monkeypatch.setattr(updates, "__version__", "99.0")  # riaperto: ora è la versione nuova
    updates.cleanup(app)
    assert sorted(p.name for p in app.iterdir()) == [updates.EXE, "_internal", "dati"]


def test_failed_replacement_restores_old_version(tmp_path):
    app, new = tmp_path / "app", tmp_path / "new"
    (app / "_internal").mkdir(parents=True)
    (app / "_internal" / "v.dll").write_text("1")
    (app / updates.EXE).write_text("vecchio")
    (new / "_internal").mkdir(parents=True)  # manca l'exe: la copia fallisce a metà
    with pytest.raises(OSError):
        updates.replace_files(new, app, tries=1)
    assert (app / updates.EXE).read_text() == "vecchio" and (app / "_internal" / "v.dll").read_text() == "1"


def test_interrupted_preparation_is_not_ready(web, tmp_path):
    web["https://x/p.zip"] = data = zipped({"Soprano/leggimi.txt": "manca l'exe"})
    with pytest.raises(deps.DepsError):
        updates.prepare(tmp_path, *updates.find_update(release("v99.0", data)))
    assert updates.ready_version(tmp_path) == ""


class FakeUpdater(QObject):
    ready = Signal(str)
    progress = Signal(str, int)
    app = None

    def start(self): pass
    def stop(self): pass


def test_restart_is_asked_once_and_never_while_singing(qtbot, tmp_path, monkeypatch):
    player = FakePlayer(24)
    c = make_console(qtbot, tmp_path, player)
    asked = []
    monkeypatch.setattr(c, "ask_restart", lambda: asked.append(1))
    c.use_updater(FakeUpdater())
    c.karaoke.kind = "audio"
    player.load("x", False)
    player.play()
    c.updater.ready.emit("9.9.9")
    c._refresh_position()
    assert not asked and not c.update_btn.isHidden() and "9.9.9" in c.update_btn.text()
    player.pause()
    c._refresh_position()
    c._refresh_position()
    assert asked == [1]


def test_missing_programs_are_downloaded_at_first_start(qtbot, web, tmp_path, monkeypatch):
    from karaoke.ui.setup_dialog import SetupDialog
    data = zipped({"a.exe": "programma", "altro.exe": "non richiesto"})
    item = {"name": "a", "files": ["a.exe"], "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "url": "https://x/a.zip"}
    (tmp_path / "deps.json").write_text(json.dumps([item]))
    monkeypatch.setattr(deps, "MANIFEST", tmp_path / "deps.json")
    monkeypatch.setattr(deps, "bin_dir", lambda: tmp_path / "bin")
    monkeypatch.setattr(deps.sys, "frozen", True, raising=False)
    assert deps.missing() == [item]
    web["https://x/a.zip"] = b"rotto"
    d = SetupDialog(deps.missing())
    qtbot.addWidget(d)
    qtbot.waitUntil(lambda: not d.retry.isHidden(), timeout=5000)
    web["https://x/a.zip"] = data
    d.retry.click()
    qtbot.waitUntil(lambda: d.result() == QDialog.Accepted, timeout=5000)
    assert deps.missing() == [] and deps.tool("a") == str(tmp_path / "bin" / "a.exe")
    assert not (tmp_path / "bin" / "altro.exe").exists()


def test_real_manifest_is_complete():
    items = json.loads(deps.MANIFEST.read_text(encoding="utf-8"))
    assert {f for i in items for f in i["files"]} == {"libmpv-2.dll", "ffmpeg.exe", "ffprobe.exe", "deno.exe"}
    assert all(i["url"].startswith(f"https://github.com/{updates.REPO}/") and len(i["sha256"]) == 64 for i in items)


def test_installer_does_nothing_while_the_program_is_open(tmp_path, monkeypatch):
    import os
    monkeypatch.setattr(updates, "replace_files", lambda *a: pytest.fail("programma ancora aperto"))
    monkeypatch.setattr(updates, "_run", lambda *a: pytest.fail("si aprirebbe due volte"))
    real = updates._wait_exit
    monkeypatch.setattr(updates, "_wait_exit", lambda pid: real(pid, seconds=0))
    assert updates.apply([str(tmp_path), str(os.getpid())]) == 1


def test_ready_version_survives_a_failed_newer_download_and_failure_is_reported(web, tmp_path, monkeypatch):
    web["https://x/p.zip"] = good = zipped({f"Soprano/{updates.EXE}": "nuovo", "Soprano/_internal/a": "1"})
    updates.prepare(tmp_path, *updates.find_update(release("v98.0", good)))
    with pytest.raises(deps.DepsError):
        updates.prepare(tmp_path, "99.0", "https://x/p.zip", "0" * 64)
    assert updates.ready_version(tmp_path) == "98.0"
    updates.prepare(tmp_path, *updates.find_update(release("v99.0", good)))
    assert updates.ready_version(tmp_path) == "99.0"
    (updates.staging(tmp_path) / "pronto.txt").unlink()
    with pytest.raises(OSError):
        updates.start_install(tmp_path)
    opened = []
    monkeypatch.setattr(updates, "_run", lambda cmd, cwd: opened.append(cmd))
    monkeypatch.setattr(updates, "_wait_exit", lambda pid: True)

    def broken(new, app):
        raise OSError("file occupato")
    monkeypatch.setattr(updates, "replace_files", broken)
    updates.apply([str(tmp_path), "1"])
    assert opened and updates.take_failure(tmp_path) == "file occupato" and updates.take_failure(tmp_path) == ""


def test_interrupted_download_resumes_where_it_stopped(web, tmp_path):
    data = zipped({f"Soprano/{updates.EXE}": "nuovo", "Soprano/_internal/a": "1" * 5000})
    web["https://x/p.zip"], web["cut"] = data, 100
    found = updates.find_update(release("v99.0", data))
    with pytest.raises(deps.DepsError):
        updates.prepare(tmp_path, *found)
    updates.cleanup(tmp_path)  # chiudere e riaprire il programma non butta via il pezzo già scaricato
    web["cut"] = None
    updates.prepare(tmp_path, *found)
    assert web["asked"] == [0, 100] and updates.ready_version(tmp_path) == "99.0"
    assert [p.name for p in tmp_path.iterdir()] == ["_aggiornamento"]


def test_corrupted_partial_file_is_thrown_away(web, tmp_path):
    web["https://x/a"] = b"0123456789"
    good = hashlib.sha256(b"0123456789").hexdigest()
    (tmp_path / "a.part").write_bytes(b"XXX")
    with pytest.raises(deps.DepsError):
        deps.download("https://x/a", tmp_path / "a", good, lambda n: None, lambda: False)
    deps.download("https://x/a", tmp_path / "a", good, lambda n: None, lambda: False)
    assert (tmp_path / "a").read_bytes() == b"0123456789"


def test_download_progress_is_shown_and_cleared_if_it_stops(qtbot, web, tmp_path, monkeypatch):
    c = make_console(qtbot, tmp_path)
    usual = c.hint.text()
    web["https://x/p.zip"] = data = zipped({f"Soprano/{updates.EXE}": "x" * 400_000, "Soprano/_internal/a": "1"})
    latest = release("v99.0", data)
    latest["assets"][0]["size"] = len(data)
    monkeypatch.setattr(updates, "_latest", lambda: latest)
    u = updates.Updater(tmp_path / "app")
    (tmp_path / "app").mkdir()
    u.start = lambda: None
    c.use_updater(u)
    seen = []
    u.progress.connect(lambda v, p: seen.append((v, p, c.hint.text())))
    web["cut"] = 300_000  # la rete cade a metà
    u._work()
    assert 0 < seen[0][1] < 100 and "99.0" in seen[0][2] and seen[-1][1] == -1 and c.hint.text() == usual
    web["cut"] = None
    u._work()
    assert seen[-1][:2] == ("99.0", 100) and not c.update_btn.isHidden()
