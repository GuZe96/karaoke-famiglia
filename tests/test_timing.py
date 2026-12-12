import pytest
from PySide6.QtWidgets import QMessageBox

from karaoke.lyrics import editor_model as em
from karaoke.lyrics.lrc import parse_lrc
from karaoke.player.base import FakePlayer
from karaoke.ui.timing_editor import TimingEditor

LRC = "[00:10.00]<00:10.00>Uno <00:11.00>due<00:12.00>\n[00:14.00]Tre quattro\n[00:20.00]Cinque\n"


def test_model_shift_set_text_roundtrip():
    lines = em.load_lines(LRC)
    s = em.shift_all(lines, 1.5)
    assert s[0].start == pytest.approx(11.5) and s[0].words[1].start == pytest.approx(12.5)
    s = em.shift_from(lines, 1, -2.0)
    assert s[0].start == 10.0 and s[1].start == pytest.approx(12.0) and s[2].start == pytest.approx(18.0)
    s = em.set_start(lines, 2, 21.0)
    assert s[2].start == 21.0 and s[2].words[0].start == 21.0
    s = em.set_text(lines, 1, "Tre quattro cinque")
    assert s[1].text == "Tre quattro cinque" and s[1].start == 14.0
    back = parse_lrc(em.to_lrc(em.delete_line(lines, 1)))
    assert [ln.text for ln in back.lines] == ["Uno due", "Cinque"]
    assert back.lines[0].words[1].start == pytest.approx(11.0)


def test_editor_marks_saves_and_keeps_backup(qtbot, tmp_path):
    f = tmp_path / "a.lrc"
    f.write_text(LRC, encoding="utf-8")
    pl = FakePlayer(60)
    dlg = TimingEditor(pl, tmp_path / "a.mp3", f)
    qtbot.addWidget(dlg)
    dlg.table.selectRow(1)
    pl.seek(15.25)
    dlg.mark_now()
    assert dlg.lines[1].start == pytest.approx(15.25) and dlg.table.currentRow() == 2 and dlg.dirty
    dlg.table.item(2, 1).setText("Sei")
    dlg.save()
    assert (tmp_path / "a.lrc.bak").read_text(encoding="utf-8") == LRC
    again = parse_lrc(f.read_text(encoding="utf-8"))
    assert again.lines[1].start == pytest.approx(15.25) and again.lines[2].text == "Sei"
    dlg.delta.setValue(-1.0)
    dlg.shift_all_btn.click()
    dlg.save()
    assert (tmp_path / "a.lrc.bak").read_text(encoding="utf-8") == LRC  # la copia resta quella originale
    assert parse_lrc(f.read_text(encoding="utf-8")).lines[0].start == pytest.approx(9.0)


def test_editor_keeps_accents_and_asks_before_discarding(qtbot, tmp_path, monkeypatch):
    f = tmp_path / "a.lrc"
    f.write_bytes("[00:01.00]Perché è così\n".encode("cp1252"))
    dlg = TimingEditor(FakePlayer(60), tmp_path / "a.mp3", f)
    qtbot.addWidget(dlg)
    assert dlg.lines[0].text == "Perché è così"
    answers = [QMessageBox.Cancel, QMessageBox.Save]
    monkeypatch.setattr(QMessageBox, "question", lambda *a: answers.pop(0))
    dlg.show()
    dlg.dirty = True
    dlg.close()
    assert dlg.isVisible()
    dlg.close()
    assert not dlg.isVisible() and "Perché" in f.read_text(encoding="utf-8")
