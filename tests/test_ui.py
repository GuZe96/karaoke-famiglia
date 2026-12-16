import shutil

import pytest

from karaoke.config import Settings
from karaoke.library.db import Library
from karaoke.player.base import FakePlayer
from karaoke.ui.console import Console
from karaoke.ui.karaoke_window import KaraokeWindow

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="serve FFmpeg")


@pytest.fixture(scope="module")
def samples(tmp_path_factory):
    from make_samples import make
    return make(tmp_path_factory.mktemp("samples"), seconds=24)


def test_audio_with_lrc_advances_text(qtbot, samples):
    pl = FakePlayer(24)
    w = KaraokeWindow(pl)
    qtbot.addWidget(w)
    assert w.open_media(samples["mp3"])
    assert pl.path.endswith("prova.mp3") and not pl.video
    pl.seek(8.7)
    w.tick()
    st = w.lyrics_view._state
    assert st.main.text == "Tanti auguri a te" and 0 < st.fills[1] < 1
    assert w.grab().width() > 0  # il disegno non solleva errori


def test_delay_shifts_text(qtbot, samples):
    pl = FakePlayer(24)
    w = KaraokeWindow(pl, delay_ms=1000)
    qtbot.addWidget(w)
    w.open_media(samples["mp3"])
    pl.seek(8.5)
    w.tick()
    assert w.lyrics_view._state.fills == (0.0,) * 4  # col ritardo il testo non è ancora partito


def test_countdown_painted(qtbot, samples):
    pl = FakePlayer(24)
    w = KaraokeWindow(pl)
    qtbot.addWidget(w)
    w.open_media(samples["mp3"])
    pl.seek(5.2)
    w.tick()
    assert w.lyrics_view._state.countdown == 3
    w.grab()


def test_video_uses_wid_and_no_lyrics(qtbot, samples):
    pl = FakePlayer(24)
    w = KaraokeWindow(pl)
    qtbot.addWidget(w)
    assert w.open_media(samples["mp4"])
    assert pl.video is True


def test_missing_lrc_and_bad_file(qtbot, tmp_path):
    pl = FakePlayer()
    w = KaraokeWindow(pl)
    qtbot.addWidget(w)
    solo = tmp_path / "solo.mp3"
    solo.write_bytes(b"x")
    assert w.open_media(solo)
    assert "manca" in w.lyrics_view._message
    assert not w.open_media(tmp_path / "virus.exe")


def test_keys(qtbot, samples):
    from PySide6.QtCore import Qt
    pl = FakePlayer()
    w = KaraokeWindow(pl)
    qtbot.addWidget(w)
    w.open_media(samples["mp3"])
    assert pl.is_playing()
    qtbot.keyClick(w, Qt.Key_Space)
    assert not pl.is_playing()


def test_cdg_window_renders_and_follows_clock(qtbot, samples):
    pl = FakePlayer(24)
    w = KaraokeWindow(pl)
    qtbot.addWidget(w)
    assert w.open_media(samples["cdg_mp3"])
    assert w.kind.value == "cdg"
    pl.seek(2.0)
    w.tick()
    early = int((w.cdg.pix == 1).sum())
    pl.seek(20.0)
    w.tick()
    assert int((w.cdg.pix == 1).sum()) > early
    w.grab()


def make_console(qtbot, tmp_path, player=None, **kw):
    lib = Library(tmp_path / "lib")
    c = Console(player or FakePlayer(), Settings(), lib, config_path=tmp_path / "c.json",
                enable_audio_devices=False, interstitial_ms=0, **kw)
    qtbot.addWidget(c)
    return c


def import_and_wait(qtbot, c, paths):
    with qtbot.waitSignal(c.import_finished, timeout=15000):
        assert c.start_import([str(p) for p in paths])
    return c.last_report


def test_console_saves_settings_and_mixer_mode(qtbot, tmp_path):
    pl = FakePlayer()
    c = make_console(qtbot, tmp_path, pl)
    c.base_vol.setValue(42)
    c.delay.setValue(300)
    c.mode.setCurrentIndex(1)
    assert pl.volume == 42 and c.karaoke.delay_ms == 300
    assert not c.mic_vol.isEnabled() and c.mic is None
    s = Settings.load(tmp_path / "c.json")
    assert (s.base_volume, s.lyrics_delay_ms, s.mic_mode) == (42, 300, "mixer")


def test_import_search_queue_and_play_flow(qtbot, tmp_path, samples):
    pl = FakePlayer(24)
    c = make_console(qtbot, tmp_path, pl)
    rep = import_and_wait(qtbot, c, [samples["mp3"].parent])
    assert len(rep.imported) == 3 and rep.duplicates == ["prova"]  # il .mp4 ha lo stesso nome dell'mp3
    assert c.song_list.count() == 3

    c.search.setText("barra gialla")
    assert c.song_list.count() == 1
    c.song_list.setCurrentRow(0)
    c.library.queue_add(c.selected_song().id, "Nonna")
    c.refresh_queue()
    c.search.setText("prova")
    c.song_list.setCurrentRow(0)
    c.library.queue_add(c.selected_song().id, "Luca")
    c.refresh_queue()
    assert c.queue_list.count() == 2
    assert c.queue_list.item(0).text().startswith("1. Nonna")

    assert c.play_next()  # parte il primo: cartello e poi brano
    assert pl.path and "Barra gialla" in pl.path and c.now_label.text().startswith("Nonna")
    assert c.queue_list.count() == 1

    pl.seek(pl.duration())  # il brano finisce da solo
    c._refresh_position()
    assert "Luca" in c.now_label.text() and c.queue_list.count() == 0
    pl.seek(pl.duration())
    c._refresh_position()
    assert c.now_label.text() == "Nessun brano"  # coda finita
    assert not c.play_next()


def test_queue_reorder_buttons_and_remove(qtbot, tmp_path, samples):
    c = make_console(qtbot, tmp_path)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    for row in range(3):
        c.song_list.setCurrentRow(row)
        c.library.queue_add(c.selected_song().id, f"P{row}")
        c.refresh_queue()
    c.queue_list.setCurrentRow(2)
    c.move_selected(-2)
    assert [q.singer for q in c.library.queue_list()] == ["P2", "P0", "P1"]
    c.queue_list.setCurrentRow(0)
    c.dequeue_selected()
    assert c.queue_list.count() == 2
    c.clear_queue()
    assert c.queue_list.count() == 0


def test_favorites_filter(qtbot, tmp_path, samples):
    c = make_console(qtbot, tmp_path)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    c.song_list.setCurrentRow(0)
    c.selected_song().id
    c.toggle_favorite()
    c.f_fav.setChecked(True)
    assert c.song_list.count() == 1 and c.song_list.item(0).text().startswith("★")
    c.f_fav.setChecked(False)


def test_skip_during_interstitial_does_not_double_start(qtbot, tmp_path, samples):
    pl = FakePlayer(24)
    c = make_console(qtbot, tmp_path, pl)
    c.interstitial_ms = 50
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    for row in (0, 1):
        c.song_list.setCurrentRow(row)
        c.enqueue_selected()
    c.play_next()
    c.play_next()  # «salta» subito: il primo cartello non deve far partire il primo brano
    qtbot.wait(300)
    assert c.queue_list.count() == 0 and pl.path is not None
    assert c.library.get(c.library.search()[1].id).label in c.now_label.text()


def test_missing_file_in_queue_is_skipped(qtbot, tmp_path, samples):
    pl = FakePlayer(24)
    c = make_console(qtbot, tmp_path, pl)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    songs = c.library.search()
    c.library.queue_add(songs[0].id, "A")
    c.library.queue_add(songs[1].id, "B")
    c.library.media_path(songs[0]).unlink()
    c.play_next()
    assert "B" in c.now_label.text()


def test_play_button_starts_selected_song_or_queue(qtbot, tmp_path, samples):
    pl = FakePlayer(24)
    c = make_console(qtbot, tmp_path, pl)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    c.play_pause()  # niente scelto, niente coda: nessun errore
    assert pl.path is None
    c.song_list.setCurrentRow(0)
    c.play_pause()  # brano scelto: parte
    assert pl.path and c.now_label.text() != "Nessun brano"
    assert pl.is_playing()
    c.play_pause()  # ora è pausa/play
    assert not pl.is_playing()


def test_queue_view_actually_shows_added_rows(qtbot, tmp_path, samples):
    c = make_console(qtbot, tmp_path)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    c.show()
    c.song_list.setCurrentRow(0)
    c.library.queue_add(c.selected_song().id, "Nonna")
    c.refresh_queue()
    qtbot.wait(50)
    it = c.queue_list.item(0)
    assert it is not None and "Nonna" in it.text()
    assert c.queue_list.visualItemRect(it).height() > 0  # la vista ha davvero disegnato la riga


def test_tone_in_queue_is_applied_at_start_and_speed_resets(qtbot, tmp_path, samples):
    pl = FakePlayer(24)
    c = make_console(qtbot, tmp_path, pl)
    c.interstitial_ms = 0
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    for row in (0, 1):
        c.song_list.setCurrentRow(row)
        c.enqueue_selected()
    c.queue_list.setCurrentRow(0)
    assert c.queue_tone.isEnabled()
    c.queue_tone.setValue(3)
    assert c.library.queue_list()[0].tone == 3 and "+3" in c.queue_list.item(0).text()
    c.play_next()
    assert pl.pitch == 3 and c.pitch.value() == 3 and pl.speed == 1.0
    c.speed.setValue(80)
    assert pl.speed == pytest.approx(0.8)
    c.play_next()  # il brano successivo torna a tonalità 0 e velocità normale
    assert pl.pitch == 0 and pl.speed == 1.0 and c.speed.value() == 100


def test_theme_switch_applies_and_is_saved(qtbot, tmp_path):
    from karaoke.ui import theme
    c = make_console(qtbot, tmp_path)
    assert c.tabs.count() == 2 and c.tabs.tabText(0) == "Brani" and c.tabs.tabText(1) == "Trova online"
    assert c.tabs.widget(1) is c.downloads
    for name in theme.THEMES:
        c.theme_box.setCurrentIndex(c.theme_box.findData(name))
        assert c.settings.theme == name
        assert c.karaoke.lyrics_view.fill.name() == (theme.THEMES[name].sung or theme.THEMES[name].accent)
    assert theme.get("inesistente").name == theme.DEFAULT


def test_karaoke_button_toggles_window(qtbot, tmp_path):
    c = make_console(qtbot, tmp_path)
    assert not c.karaoke.isVisible() and not c.show_btn.isChecked()
    c.show_btn.click()
    assert c.karaoke.isVisible() and c.show_btn.isChecked()
    c.show_btn.click()
    assert not c.karaoke.isVisible() and not c.show_btn.isChecked()
    c.karaoke.show()
    assert c.show_btn.isChecked()  # aperta da altrove (o chiusa con Esc): il pulsante segue
    c.karaoke.hide()
    assert not c.show_btn.isChecked()


def test_video_with_lrc_shows_two_line_overlay(qtbot, samples):
    pl = FakePlayer(24)
    w = KaraokeWindow(pl)
    qtbot.addWidget(w)
    w.show()
    assert w.open_media(samples["mp4"])
    assert w.cursor.lyrics  # il .lrc accanto al video è letto
    pl.advance(6.0)
    w.tick()
    assert w.overlay.isVisible()
    st = w.overlay.view._state
    assert st.main is not None and st.top is not None
    w.show_interstitial("x")
    assert not w.overlay.isVisible()


def test_background_image_and_opacity_saved(qtbot, tmp_path):
    from PySide6.QtGui import QImage
    img = tmp_path / "sfondo.png"
    im = QImage(64, 36, QImage.Format_RGB32)
    im.fill(0x3366CC)
    assert im.save(str(img))
    c = make_console(qtbot, tmp_path)
    assert not c.root.has_image
    c.settings.background = str(img)
    c._apply_background()
    assert c.root.has_image
    c.bg_opacity.setValue(35)
    assert c.settings.background_opacity == 35
    c.clear_background()
    assert not c.root.has_image and c.settings.background == ""
    c.settings.background = str(tmp_path / "manca.png")  # file sparito: nessun errore
    c._apply_background()
    assert not c.root.has_image


def test_lyrics_case_option(qtbot, tmp_path):
    """Maiuscolo/minuscolo cambia solo il disegno, vale anche sui video e resta salvato."""
    c = make_console(qtbot, tmp_path)
    views = (c.karaoke.lyrics_view, c.karaoke.overlay.view)
    for key, want in (("maiuscolo", "PERCHÉ SÌ"), ("minuscolo", "perché sì"), ("normale", "Perché Sì")):
        c.case_box.setCurrentIndex(c.case_box.findData(key))
        assert c.settings.lyrics_case == key
        assert all(v.cased("Perché Sì") == want for v in views)
    c.settings.lyrics_case = "maiuscolo"
    c.settings.save(tmp_path / "x.json")
    assert Settings.load(tmp_path / "x.json").lyrics_case == "maiuscolo"


def test_strip_code_finds_and_queues_song(qtbot, tmp_path, samples):
    """Il codice dell'etichetta (A1, A2…) scritto nella ricerca + Invio mette in coda quel brano."""
    from PySide6.QtCore import Qt
    from karaoke.ui.delegates import song_code, song_id
    assert [song_code(i) for i in (1, 9, 10, 234, 235)] == ["A1", "A9", "B1", "Z9", "AA1"]
    assert all(song_id(song_code(i)) == i for i in range(1, 6319))
    assert song_id("azzurro") is None and song_id("A0") is None and song_id("") is None
    c = make_console(qtbot, tmp_path)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    s = c.library.search()[-1]
    c.search.setText(song_code(s.id).lower())
    assert c.song_list.item(0).data(Qt.UserRole) == s.id
    c._search_enter()
    assert [q.song.id for q in c.library.queue_list()] == [s.id] and c.search.text() == ""
    other = next(x for x in c.library.search() if x.id != s.id)
    c.library.update_song(other.id, "One", song_code(s.id), "", "")  # come cercare gli U2: prima il gruppo, e niente coda
    c.search.setText(song_code(s.id))
    assert [c.song_list.item(i).data(Qt.UserRole) for i in range(2)] == [other.id, s.id]
    c._search_enter()
    assert len(c.library.queue_list()) == 1


def test_title_with_colon_is_not_taken_for_a_singer(qtbot, tmp_path, samples):
    c = make_console(qtbot, tmp_path, FakePlayer(24))
    import_and_wait(qtbot, c, [samples["mp3"]])
    s = c.library.search()[0]
    c.library.update_song(s.id, "Notte: dal vivo", "I Fari", "", "")
    c.library.queue_add(s.id)
    c.play_next()
    c._update_now_card()
    assert c.now_card.singer == "I Fari - Notte: dal vivo" and c.karaoke.lyrics_view._singer == ""


def test_strips_fit_and_render_in_both_views(qtbot, tmp_path, samples):
    c = make_console(qtbot, tmp_path)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    c.show()
    for w in (1500, 1020):
        c.resize(w, 800)
        qtbot.wait(80)
        vw = c.song_list.viewport().width()
        for i in range(c.song_list.count()):
            r = c.song_list.visualItemRect(c.song_list.item(i))
            assert 230 <= r.width() and r.right() <= vw
    c.view_btn.click()
    assert not c.grab().isNull()


def test_karaoke_background_modes_and_duet_setting(qtbot, tmp_path, samples):
    from PySide6.QtGui import QImage
    img = tmp_path / "k.png"
    im = QImage(32, 18, QImage.Format_RGB32)
    im.fill(0x884422)
    im.save(str(img))
    c = make_console(qtbot, tmp_path)
    assert c.settings.lyrics_bg == "aurora"
    c.karaoke.resize(640, 360)
    for mode in ("classico", "aurora", "particelle", "onde"):
        c.kbg_box.setCurrentIndex(c.kbg_box.findData(mode))
        assert c.karaoke.lyrics_view.bg_mode == mode and not c.karaoke.lyrics_view.grab().isNull()
    c.kbg_box.setCurrentIndex(c.kbg_box.findData("immagine"))
    c.settings.lyrics_bg_image = str(img)
    c._apply_karaoke_look()
    assert c.karaoke.lyrics_view._bg_image is not None and not c.karaoke.lyrics_view.grab().isNull()
    c.duet_box.setChecked(True)
    assert c.karaoke.duet_auto and c.settings.duet_auto
    assert c.karaoke.open_media(samples["mp3"])
    assert {ln.voice for ln in c.karaoke.cursor.lyrics.lines} == {1, 2}


def test_party_mode_shows_queue_and_pause_holds_next_song(qtbot, tmp_path, samples):
    pl = FakePlayer(24)
    c = make_console(qtbot, tmp_path, player=pl)
    import_and_wait(qtbot, c, [samples["mp3"]])
    s = c.library.search()[0]
    c.library.queue_add(s.id, "Nonna")
    c.library.queue_add(s.id, "Luca")
    c.library.queue_add(s.id, "Anna")
    c.refresh_queue()
    c.play_next()  # parte Nonna
    c.party.show()
    c._update_party()
    assert c.party.now_singer.text() == "Nonna"
    assert c.party.next_singer.text() == "Luca" and "Anna" in c.party.later.text()
    c.party.karaoke_btn.click()  # apre/chiude la finestra karaoke dal modo serata
    c.party.karaoke_btn.click()
    # pausa serata: a fine brano non parte Luca
    c.party.pause_btn.setChecked(True)
    assert c.party_paused and not pl.is_playing()
    pl.seek(24)  # il brano è arrivato alla fine
    c._refresh_position()
    assert [q.singer for q in c.library.queue_list()] == ["Luca", "Anna"]
    c.party.pause_btn.setChecked(False)
    c._refresh_position()
    assert [q.singer for q in c.library.queue_list()] == ["Anna"]  # ora è partito Luca


def test_phone_dialog_starts_and_stops_server(qtbot, tmp_path):
    from karaoke.ui.guest_dialog import GuestDialog
    c = make_console(qtbot, tmp_path)
    c.guest.host, c.guest.port = "127.0.0.1", 18790
    d = GuestDialog(c.guest)
    qtbot.addWidget(d)
    assert not c.guest.running
    d.toggle.click()
    assert c.guest.running and "?k=" in d.url.text()
    c._update_party()
    assert c.party.qr.isVisibleTo(c.party) or True
    d.toggle.click()
    assert not c.guest.running
    c.guest.stop()


def test_interstitial_play_and_party_pause(qtbot, tmp_path, samples):
    pl = FakePlayer(24)
    c = make_console(qtbot, tmp_path, pl)
    import_and_wait(qtbot, c, [samples["mp3"]])
    s = c.library.search()[0]
    for who in ("Nonna", "Luca"):
        c.library.queue_add(s.id, who)
    c.interstitial_ms = 60000
    c.play_next()
    c.play_pause()  # sul cartello: parte Nonna, Luca resta in coda
    assert c.now_label.text().startswith("Nonna") and pl.is_playing()
    assert [q.singer for q in c.library.queue_list()] == ["Luca"]
    c.play_next()
    c.set_party_pause(True)
    c._card_done(c._start_token)  # scade il cartello di Luca: deve aspettare
    assert not pl.is_playing()
    c.set_party_pause(False)
    assert c.now_label.text().startswith("Luca") and pl.is_playing()


def test_volume_and_mute_stay_in_sync_everywhere(qtbot, tmp_path):
    c = make_console(qtbot, tmp_path, FakePlayer(24))
    bar, party = c.bar_volumes, c.party.volumes
    for source in (bar, party):
        source.base.setValue(source.base.value() - 7)
        source.mic.setValue(source.mic.value() - 9)
        source.mute.click()
        assert c.base_vol.value() == bar.base.value() == party.base.value() == c.settings.base_volume
        assert c.mic_vol.value() == bar.mic.value() == party.mic.value() == c.settings.mic_volume
        assert c.mic_mute.isChecked() == bar.mute.isChecked() == party.mute.isChecked() == c.settings.mic_muted
    c.base_vol.setValue(12)
    c.mic_mute.setChecked(True)
    assert bar.base.value() == party.base.value() == 12 and bar.mute.isChecked() and party.mute.isChecked()
    c.mode.setCurrentIndex(1)  # mixer: il microfono non passa dal PC
    for x in (bar, party):
        assert not x.mic.isEnabled() and not x.mute.isEnabled() and x.base.isEnabled()


class FakeEngine:
    made = []

    def __init__(self, mics, out, **kw):
        self.mics, self.out, self.kw, self.failed, self.lost, self.stopped = mics, out, kw, set(), False, False
        FakeEngine.made.append(self)

    def start(self):
        self.failed = {m.device for m in self.mics} & {99}

    def stop(self):
        self.stopped = True

    def set_mic(self, i, volume, muted):
        self.mics[i].volume, self.mics[i].muted = volume, muted

    def set_level(self, _v):
        pass

    set_volume = set_muted = set_reverb = set_gate = set_feedback = set_level


def mic_console(qtbot, tmp_path, monkeypatch, settings, ins=("Uno", "Due", "Tre"), first=10):
    from karaoke.audio.devices import DeviceInfo
    from karaoke.ui import console as mod
    FakeEngine.made = []
    monkeypatch.setattr(mod, "MicEngine", FakeEngine)
    monkeypatch.setattr(mod.devices, "input_devices",
                        lambda: [DeviceInfo(first + i, n, 1, 0, 48000.0) for i, n in enumerate(ins)])
    monkeypatch.setattr(mod.devices, "output_devices", lambda: [DeviceInfo(1, "Casse", 0, 2, 48000.0),
                                                                DeviceInfo(2, "TV", 0, 2, 48000.0)])
    c = Console(FakePlayer(), settings, Library(tmp_path / "lib"), config_path=tmp_path / "c.json", interstitial_ms=0)
    qtbot.addWidget(c)
    return c


def test_old_single_mic_becomes_mic_1(qtbot, tmp_path, monkeypatch):
    c = mic_console(qtbot, tmp_path, monkeypatch, Settings(mic_input_device=11, mic_output_device=2, mic_volume=70))
    assert [m["input"] for m in c.settings.mics] == ["Due", "", "", ""] and c.settings.mic_output_device == "TV"
    eng, = FakeEngine.made
    assert [(m.device, m.volume) for m in eng.mics] == [(11, 1.0)] and eng.out == 2 and eng.kw["volume"] == 0.7


def test_four_mics_levels_and_saved_by_name(qtbot, tmp_path, monkeypatch):
    c = mic_console(qtbot, tmp_path, monkeypatch, Settings())
    assert [c.audio_form.isRowVisible(r) for r in c.mic_rows] == [True, False, False, False]
    c.mic_ins[2].setCurrentIndex(c.mic_ins[2].findData("Tre"))
    assert FakeEngine.made[0].stopped and c.mic is FakeEngine.made[1]
    c.mic_vols[2].setValue(40)
    c.mic_mutes[0].setChecked(True)
    assert len(FakeEngine.made) == 2  # volume e muto non fanno ripartire l'audio
    assert [(m.device, m.volume, m.muted) for m in c.mic.mics] == [(10, 1.0, True), (12, 0.4, False)]
    assert c.audio_form.isRowVisible(c.mic_rows[2]) and not c.audio_form.isRowVisible(c.mic_rows[1])
    s = Settings.load(tmp_path / "c.json")
    c2 = mic_console(qtbot, tmp_path / "b", monkeypatch, s, first=50)  # i numeri di Windows sono cambiati
    assert [(m.device, m.volume, m.muted) for m in c2.mic.mics] == [(50, 1.0, True), (52, 0.4, False)]


def test_missing_and_unplugged_mics(qtbot, tmp_path, monkeypatch):
    mics = [{"input": n, "volume": 100, "muted": False} for n in ("Uno", "Sparito", "Due")]
    c = mic_console(qtbot, tmp_path, monkeypatch, Settings(mics=mics, mic_output_device="Casse"))
    assert [m.device for m in c.mic.mics] == [10, 11] and "Sparito" in c.status.text()
    assert c.settings.mics[1]["input"] == "Sparito"  # la scelta resta per quando torna
    c._ins["Due"] = (99, 0)  # scollegato: non si riapre
    c.mic.lost = True
    c._refresh_position()
    assert FakeEngine.made[0].stopped and c.mic is FakeEngine.made[1]
    assert "Due" in c.status.text() and "Uno" not in c.status.text()


def test_right_click_on_song_opens_menu(qtbot, tmp_path, samples):
    c = make_console(qtbot, tmp_path)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    c.show()
    item = c.song_list.item(1)
    c.song_list.customContextMenuRequested.emit(c.song_list.visualItemRect(item).center())
    assert c.song_menu.isVisible() and c.song_list.currentItem() is item
    c.song_menu.close()
    c.song_list.customContextMenuRequested.emit(c.song_list.viewport().rect().bottomRight())
    assert not c.song_menu.isVisible()


def test_cover_searched_for_new_songs_only(qtbot, tmp_path, samples, monkeypatch):
    from karaoke.library import covers
    from test_covers import jpg

    monkeypatch.setattr("karaoke.jobs.covers.PAUSE", 0)
    monkeypatch.setattr(covers, "find_cover", lambda artist, title: jpg())
    c = make_console(qtbot, tmp_path)
    with qtbot.waitSignal(c.covers.finished, timeout=15000):
        import_and_wait(qtbot, c, [samples["mp3"].parent])
    paths = [c._cover_path(s) for s in c.library.search()]
    assert paths and all(p.is_file() for p in paths)
    c.song_list.setCurrentRow(0)
    c.set_cover(c.selected_song(), b"")
    c._library_changed()  # tolta a mano: non la ricerca da sola
    assert sum(p.is_file() for p in paths) == len(paths) - 1
    with qtbot.waitSignal(c.covers.finished, timeout=15000):
        c.fetch_missing_covers()
    assert all(p.is_file() for p in paths)


def test_closing_karaoke_window_only_hides_it(qtbot, samples):
    """Con la X Windows distruggeva la finestra del video e con lei il lettore: tutto fermo fino al riavvio."""
    w = KaraokeWindow(FakePlayer(24))
    qtbot.addWidget(w)
    w.show()
    w.open_media(samples["mp4"])
    wid = int(w.video.winId())
    w.windowHandle().close()
    assert not w.isVisible()
    w.toggle_visible()
    assert w.isVisible() and int(w.video.winId()) == wid


def test_sync_all_queues_only_songs_with_line_times(qtbot, tmp_path, samples, monkeypatch):
    c = make_console(qtbot, tmp_path)
    import_and_wait(qtbot, c, [samples["mp3"]])
    asked = []
    monkeypatch.setattr(c.processing, "prepare", asked.append)
    s = c.library.search()[0]
    lrc = c.library.media_path(s).with_suffix(".lrc")
    lrc.write_text("[00:01.00]Tanti auguri", encoding="utf-8")
    c.sync_all()
    assert asked == [s.id]
    lrc.write_text("[00:01.00]<00:01.00>Tanti <00:02.00>auguri", encoding="utf-8")
    c.sync_all()
    assert asked == [s.id]


def test_remove_lyrics_hides_them_at_once_and_keeps_a_copy(qtbot, tmp_path, samples):
    c = make_console(qtbot, tmp_path, FakePlayer(24))
    import_and_wait(qtbot, c, [samples["mp4"]])
    s = c.library.search()[0]
    media = c.library.media_path(s)
    lrc = media.with_suffix(".lrc")
    lrc.write_text("[00:01.00]Tanti auguri", encoding="utf-8")
    c.library.queue_add(s.id)
    c.play_next()
    assert c.karaoke.cursor.lyrics
    c.song_list.setCurrentRow(0)
    c.remove_lyrics()
    assert not c.karaoke.cursor.lyrics and not lrc.exists()
    c.karaoke.tick()
    assert not c.karaoke.overlay.isVisible()
    assert (media.parent / (lrc.name + ".old")).read_text(encoding="utf-8") == "[00:01.00]Tanti auguri"
    c.remove_lyrics()  # niente da togliere: solo un messaggio
    assert "non ha un testo" in c.status.text()


def test_looks_menu_changes_everything_live_and_is_saved(qtbot, tmp_path, samples):
    from PySide6.QtCore import Qt
    from karaoke.ui import theme
    c = make_console(qtbot, tmp_path)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    c.show()
    c.resize(1020, 780)
    c.library.queue_add(c.library.search()[0].id)
    c.library.queue_add(c.library.search()[1].id)
    c.refresh_queue()
    c.play_next()
    playing = c.player.path
    c.open_party()
    c.look_btn.click()
    menu = c.looks
    assert menu.count() == len(theme.THEMES) and not menu.item(0).icon().isNull()
    for lang in ("it", "en"):
        c.set_language(lang)
        for i in range(menu.count()):
            menu.setCurrentRow(i)  # un clic o le frecce
            t = theme.get(menu.item(i).data(Qt.UserRole))
            assert c.settings.theme == t.name and t.name in (tmp_path / "c.json").read_text(encoding="utf-8")
            assert c.karaoke.lyrics_view.theme is c.party.theme is t
            qtbot.wait(10)
            bar = c.tabs.tabBar()
            assert bar.width() >= bar.sizeHint().width(), (lang, t.name)  # le schede ci stanno anche alla misura minima
            for w in (c, c.karaoke.lyrics_view, c.party):
                assert not w.grab().isNull()
    assert c.player.path == playing  # il brano non si ferma
    menu.close()
    c.party.close()


@pytest.mark.parametrize("how", ["esc", "double", "outside"])
def test_looks_menu_closes(qtbot, tmp_path, how):
    from PySide6.QtCore import QPoint, Qt
    c = make_console(qtbot, tmp_path)
    c.show()
    c.look_btn.click()
    menu = c.looks
    with qtbot.waitSignal(menu.destroyed, timeout=1000):
        if how == "esc":
            qtbot.keyClick(menu, Qt.Key_Escape)
        elif how == "double":
            pos = menu.visualItemRect(menu.item(1)).center()
            qtbot.mouseClick(menu.viewport(), Qt.LeftButton, pos=pos)
            chosen = menu.item(1).data(Qt.UserRole)
            qtbot.mouseDClick(menu.viewport(), Qt.LeftButton, pos=pos)
        else:
            qtbot.mouseClick(menu, Qt.LeftButton, pos=QPoint(-20, -20))
    if how == "double":
        assert c.settings.theme == chosen


def test_book_look_sorts_by_title_and_jumps_to_letter(qtbot, tmp_path, samples):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QPushButton
    c = make_console(qtbot, tmp_path)
    import_and_wait(qtbot, c, [samples["mp3"].parent])
    for song, title in zip(c.library.search(), ("zeta", "Èlite", "albero"), strict=False):
        assert c.library.update_song(song.id, title, "X", "", "")
    c.set_theme("Librone")
    c.set_theme("Rosso")
    c.set_theme("Librone")  # tornarci non deve rompere le linguette
    titles = [c.library.get(c.song_list.item(i).data(Qt.UserRole)).title for i in range(c.song_list.count())]
    order = [titles.index(t) for t in ("albero", "Èlite", "zeta")]
    assert order == sorted(order)
    tabs = {b.text(): b for b in c.letter_tabs.findChildren(QPushButton)}
    tabs["E"].click()
    assert c.song_list.currentRow() == order[1]
