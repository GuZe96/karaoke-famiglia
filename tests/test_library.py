import pytest

from karaoke.library.db import Library, make_key


@pytest.fixture
def lib(tmp_path):
    lb = Library(tmp_path / "lib")
    yield lb
    lb.close()


def add(lib, title, artist="", kind="audio", **kw):
    folder = lib.songs_dir / f"{artist}-{title}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "a.mp3").write_bytes(b"x")
    return lib.add_song(title, artist, kind, f"songs/{folder.name}", "a.mp3", **kw)


def test_make_key_normalizes():
    assert make_key("Mina", "Città Vuota!") == make_key("MINA ", "citta  vuota")
    assert make_key("A", "B") != make_key("B", "A")


def test_add_and_duplicate(lib):
    a = add(lib, "Volare", "Modugno")
    assert a and lib.get(a).label == "Modugno - Volare"
    assert lib.add_song("volare", "MODUGNO", "audio", "x", "y") is None
    assert lib.count() == 1


def test_search_and_filters(lib):
    add(lib, "Volare", "Modugno", genre="Pop", language="it")
    add(lib, "Yesterday", "Beatles", genre="Rock", language="en", favorite=True)
    add(lib, "Let it be", "Beatles", genre="Rock", language="en")
    assert [s.title for s in lib.search("beat")] == ["Let it be", "Yesterday"]
    assert [s.title for s in lib.search("let beatles")] == ["Let it be"]
    assert [s.title for s in lib.search(language="it")] == ["Volare"]
    assert [s.title for s in lib.search(favorites_only=True)] == ["Yesterday"]


def test_update_and_clash(lib):
    a, b = add(lib, "Uno", "X"), add(lib, "Due", "X")
    assert lib.update_song(a, "Uno bis", "X", "Pop", "it")
    assert lib.get(a).genre == "Pop"
    assert not lib.update_song(b, "Uno bis", "X", "", "")  # stesso brano di a


def test_favorite_toggle(lib):
    a = add(lib, "Uno")
    lib.set_favorite(a, True)
    assert lib.get(a).favorite
    lib.set_favorite(a, False)
    assert not lib.get(a).favorite


def test_remove_deletes_folder_only_inside_library(lib, tmp_path):
    a = add(lib, "Uno", "X")
    folder = lib.root / lib.get(a).folder
    lib.remove_song(a)
    assert lib.get(a) is None and not folder.exists()
    outside = tmp_path / "fuori"
    outside.mkdir()
    (outside / "keep.mp3").write_bytes(b"x")
    b = lib.add_song("Esterno", "", "audio", "../fuori", "keep.mp3")
    lib.remove_song(b)
    assert (outside / "keep.mp3").exists()  # mai fuori dalla libreria


def test_queue_order_and_pop(lib):
    ids = [add(lib, t) for t in ("A", "B", "C")]
    q = [lib.queue_add(i, singer) for i, singer in zip(ids, ("Anna", " Bruno ", ""))]
    assert [i.singer for i in lib.queue_list()] == ["Anna", "Bruno", ""]
    lib.queue_move(q[2], -2)
    assert [i.song.title for i in lib.queue_list()] == ["C", "A", "B"]
    lib.queue_move(q[2], -5)  # non esce dai limiti
    assert lib.queue_list()[0].song.title == "C"
    lib.queue_reorder([q[1], q[0]])  # id mancante in fondo
    assert [i.song.title for i in lib.queue_list()] == ["B", "A", "C"]
    assert lib.queue_pop().song.title == "B"
    assert len(lib.queue_list()) == 2
    lib.queue_clear()
    assert lib.queue_pop() is None


def test_same_song_twice_in_queue_and_removal_cascades(lib):
    a = add(lib, "A")
    lib.queue_add(a, "Anna")
    lib.queue_add(a, "Bruno")
    assert len(lib.queue_list()) == 2 and lib.queue_has_song(a)
    lib.remove_song(a)
    assert lib.queue_list() == []


def test_rescan_rebuilds_index_from_folders(lib, tmp_path):
    a = add(lib, "Volare", "Modugno", genre="Pop")
    lib.set_favorite(a, True)
    lib.close()
    (tmp_path / "lib" / "karaoke.db").unlink()  # come su un altro PC: niente indice
    fresh = Library(tmp_path / "lib")
    added, removed = fresh.rescan()
    s = fresh.search()[0]
    assert (added, removed) == (1, 0)
    assert (s.title, s.artist, s.genre, s.favorite) == ("Volare", "Modugno", "Pop", True)
    assert fresh.media_path(s).is_file()
    fresh.close()


def test_rescan_drops_missing_files(lib):
    a = add(lib, "Uno")
    lib.media_path(lib.get(a)).unlink()
    assert lib.rescan() == (0, 1) and lib.count() == 0
