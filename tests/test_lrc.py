import pytest

from karaoke.lyrics.lrc import LyricsCursor, parse_lrc

ENH = """[ti:x]
[00:10.00]<00:10.00>Ciao <00:11.00>mondo<00:12.00>
[00:13.00]Riga semplice qui
[00:20.00]Ultima
[00:22.00]
"""


def test_parse_enhanced_words():
    ly = parse_lrc(ENH)
    assert [l.text for l in ly.lines] == ["Ciao mondo", "Riga semplice qui", "Ultima"]
    w = ly.lines[0].words
    assert (w[0].start, w[0].end) == (10.0, 11.0)
    assert (w[1].start, w[1].end) == (11.0, 12.0)


def test_plain_line_words_cover_line():
    ly = parse_lrc(ENH)
    ws = ly.lines[1].words
    assert ws[0].start == 13.0
    assert ws[-1].end == pytest.approx(ly.lines[1].end)
    assert all(a.end == pytest.approx(b.start) for a, b in zip(ws, ws[1:]))


def test_empty_line_closes_previous():
    ly = parse_lrc(ENH)
    assert ly.lines[2].end == 22.0


def test_multiple_tags_and_sorting():
    ly = parse_lrc("[00:30.00][00:10.00]Ritornello\n[00:20.00]Strofa")
    assert [l.text for l in ly.lines] == ["Ritornello", "Strofa", "Ritornello"]
    assert ly.starts == sorted(ly.starts)


def test_offset_and_metadata_ignored():
    ly = parse_lrc("[offset:+500]\n[ar:Chi]\n[00:10.00]Testo")
    assert ly.lines[0].start == pytest.approx(9.5)


def test_garbage_input():
    assert not parse_lrc("")
    assert not parse_lrc("solo testo senza tempi")


def test_cursor_before_first_line_and_countdown():
    cur = LyricsCursor(parse_lrc(ENH))
    s = cur.state(2.0)
    assert s.main.text == "Ciao mondo" and s.countdown is None  # troppo presto
    s = cur.state(7.2)
    assert s.countdown == 3 and set(s.fills) == {0.0}


def test_cursor_word_fill():
    cur = LyricsCursor(parse_lrc(ENH))
    s = cur.state(11.5)
    assert s.main.text == "Ciao mondo"
    assert s.fills == (1.0, pytest.approx(0.5))
    assert s.upcoming.text == "Riga semplice qui"


def test_cursor_previews_next_after_pause():
    cur = LyricsCursor(parse_lrc("[00:10.00]Uno\n[00:30.00]Due\n[00:35.00]Tre"))
    s = cur.state(20.0)  # in pausa lunga
    assert s.main.text == "Due" and s.fills == (0.0,)
    s = cur.state(27.0)
    assert s.countdown == 3


def test_no_countdown_for_short_gap():
    cur = LyricsCursor(parse_lrc("[00:10.00]Uno\n[00:15.00]Due"))
    assert cur.state(13.9).countdown is None


def test_empty_lyrics_state():
    assert LyricsCursor(parse_lrc("")).state(5).main is None


def test_after_last_line():
    s = LyricsCursor(parse_lrc(ENH)).state(100.0)
    assert s.main.text == "Ultima" and s.fills == (1.0,)


def test_two_line_pages_change_together():
    lrc = "[00:10.00]Uno\n[00:12.00]Due\n[00:14.00]Tre\n[00:16.00]Quattro\n[00:18.00]Cinque\n"
    cur = LyricsCursor(parse_lrc(lrc))
    s = cur.state(10.5)
    assert (s.top.text, s.bottom.text) == ("Uno", "Due") and set(s.bottom_fills) == {0.0}
    s = cur.state(12.5)  # canta la seconda: restano a schermo entrambe, la prima è completa
    assert (s.top.text, s.bottom.text) == ("Uno", "Due") and set(s.top_fills) == {1.0} and s.bottom_fills[0] > 0
    s = cur.state(14.5)  # inizia la terza: pagina nuova
    assert (s.top.text, s.bottom.text) == ("Tre", "Quattro")
    s = cur.state(18.5)  # ultima riga sola
    assert s.top.text == "Cinque" and s.bottom is None
    s = cur.state(5.0)
    assert (s.top.text, s.bottom.text) == ("Uno", "Due")


def test_voice_prefixes_and_auto_duet_and_roundtrip():
    from karaoke.lyrics.editor_model import to_lrc
    from karaoke.lyrics.lrc import alternate_voices, parse_lrc
    ly = parse_lrc("[00:01.00]M: ciao a tutti\n[00:04.00]F: ciao a te\n[00:07.00]D: insieme\n[00:10.00]senza\n[00:13.00]")
    assert [ln.voice for ln in ly.lines] == [1, 2, 3, 0]
    assert ly.lines[0].text == "ciao a tutti"
    again = parse_lrc(to_lrc(ly.lines))
    assert [ln.voice for ln in again.lines] == [1, 2, 3, 0] and again.lines[1].text == "ciao a te"
    plain = parse_lrc("[00:01.00]uno\n[00:04.00]due\n[00:07.00]tre\n[00:10.00]")
    assert [ln.voice for ln in alternate_voices(plain).lines] == [1, 2, 1]
    assert alternate_voices(ly) is ly  # già con indicazioni: non si tocca


def test_syllables_and_pauses_survive_a_round_trip():
    """Il colore segue le sillabe e si ferma quando la voce si ferma, invece di strisciare fino alla parola dopo."""
    from karaoke.lyrics.editor_model import shift_all, to_lrc
    text = "[00:01.00]M: <00:01.00>al<00:02.00>tri<00:03.00> <00:08.00>due parole<00:09.00>\n"
    ln = parse_lrc(text).lines[0]
    assert ln.text == "altri due parole" and ln.voice == 1
    w = ln.words[0]
    assert (w.start, w.end) == (1.0, 3.0) and [round(w.fill(t), 2) for t in (0.5, 1.5, 2.0, 2.5, 3.0, 7.0)] == \
        [0.0, 0.2, 0.4, 0.7, 1.0, 1.0]
    again = parse_lrc(to_lrc([ln])).lines[0]
    assert again.words[0] == ln.words[0]
    assert [(x.text, x.start) for x in again.words] == [(x.text, pytest.approx(x.start, abs=0.01)) for x in ln.words]
    assert shift_all([ln], 2.0)[0].words[0].fill(4.0) == pytest.approx(0.4)
