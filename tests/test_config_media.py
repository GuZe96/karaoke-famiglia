from karaoke.config import Settings
from karaoke.lyrics.media import MediaKind, classify, find_lrc, read_text_guess


def test_settings_roundtrip(tmp_path):
    p = tmp_path / "c.json"
    Settings(lyrics_delay_ms=-150, mic_mode="mixer", reverb=40).save(p)
    s = Settings.load(p)
    assert (s.lyrics_delay_ms, s.mic_mode, s.reverb) == (-150, "mixer", 40)


def test_settings_missing_corrupt_and_unknown(tmp_path):
    assert Settings.load(tmp_path / "no.json") == Settings()
    bad = tmp_path / "b.json"
    bad.write_text("{non json")
    assert Settings.load(bad) == Settings()
    bad.write_text('{"reverb": 7, "campo_futuro": 1, "mic_mode": "boh"}')
    s = Settings.load(bad)
    assert s.reverb == 7 and s.mic_mode == "usb"


def test_classify():
    assert classify("a.MP4") is MediaKind.VIDEO and classify("a.mkv") is MediaKind.VIDEO
    assert classify("a.flac") is MediaKind.AUDIO and classify("a.m4a") is MediaKind.AUDIO
    assert classify("a.exe") is None and classify("a.zip") is None


def test_find_lrc_and_encoding(tmp_path):
    song = tmp_path / "x.mp3"
    song.write_bytes(b"")
    assert find_lrc(song) is None
    lrc = tmp_path / "x.lrc"
    lrc.write_bytes("[00:01.00]perché".encode("cp1252"))
    assert find_lrc(song) == lrc
    assert "perché" in read_text_guess(lrc)
