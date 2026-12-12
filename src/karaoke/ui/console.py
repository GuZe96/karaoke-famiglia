"""Console: cerca nella libreria, coda dei cantanti, riproduzione, microfono, importazione."""
from __future__ import annotations

import sqlite3

from pathlib import Path

from PySide6.QtCore import QSize, QThread, Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMessageBox, QProgressBar, QPushButton, QSlider, QSpinBox,
                               QSplitter, QTabWidget, QToolButton, QVBoxLayout, QWidget, QFrame, QMenu,
                               QApplication, QListView)

from karaoke.ui import theme as themes

from karaoke.audio import devices
from karaoke.audio.mic_engine import MicEngine
from karaoke.config import Settings
from karaoke.importer.importer import ImportReport, import_paths
from karaoke.jobs.covers import CoverFetcher
from karaoke.library import covers
from karaoke.library.db import Library, QueueItem, Song
from karaoke.downloads.ytdlp_backend import Downloader, YtDlpDownloader, is_youtube_url
from karaoke.jobs.download_manager import DownloadManager
from karaoke.player.base import Player
from karaoke.jobs.processing import ProcessingManager
from karaoke.ui.background import BackgroundRoot
from karaoke.ui.cover_dialog import CoverDialog
from karaoke.ui.delegates import COVER_ROLE, QueueDelegate, SongDelegate, TileDelegate
from karaoke.ui.downloads_tab import DownloadsTab
from karaoke.ui.guest_dialog import GuestDialog
from karaoke.ui.now_card import NowCard
from karaoke.ui.branding import LogoWidget
from karaoke.ui.icons import icon
from karaoke.ui.karaoke_window import KaraokeWindow
from karaoke.ui.party_window import PartyWindow
from karaoke.ui.volume_controls import VolumeControls
from karaoke.web.guest_server import GuestServer
from karaoke.ui.lyrics_bg import MODES as KARAOKE_BG

FILTER = ("Brani karaoke (*.mp4 *.mkv *.webm *.mp3 *.m4a *.flac *.wav);;Tutti i file (*)")
IMPORT_FILTER = "Brani e archivi (*.mp4 *.mkv *.webm *.mp3 *.m4a *.flac *.wav *.lrc *.cdg *.zip)"
KIND_TAG = {"cdg": "CDG", "video": "video", "audio": "LRC"}


def _slider(value: int) -> QSlider:
    s = QSlider(Qt.Horizontal)
    s.setRange(0, 100)
    s.setValue(value)
    return s


class ImportWorker(QThread):
    progress = Signal(int, int, str)
    done = Signal(object)

    def __init__(self, library: Library, paths: list[str]):
        super().__init__()
        self.library, self.paths, self._cancel = library, paths, False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        try:
            rep = import_paths(self.library, self.paths, self.progress.emit, lambda: self._cancel)
        except Exception as e:
            rep = ImportReport(errors=[str(e)])
        self.done.emit(rep)


class EditSongDialog(QDialog):
    def __init__(self, song: Song, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Modifica brano")
        form = QFormLayout(self)
        self.title = QLineEdit(song.title)
        self.artist = QLineEdit(song.artist)
        self.genre = QLineEdit(song.genre)
        self.language = QLineEdit(song.language)
        for label, w in (("Titolo", self.title), ("Artista", self.artist), ("Genere", self.genre),
                         ("Lingua", self.language)):
            form.addRow(label, w)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    def values(self) -> tuple[str, str, str, str]:
        return (self.title.text().strip(), self.artist.text().strip(), self.genre.text().strip(),
                self.language.text().strip())


def _mmss(sec: float) -> str:
    sec = int(max(sec, 0))
    return f"{sec // 60}:{sec % 60:02d}"


class Console(QMainWindow):
    import_finished = Signal(object)

    def __init__(self, player: Player, settings: Settings, library: Library,
                 window: KaraokeWindow | None = None, config_path=None,
                 enable_audio_devices: bool = True, interstitial_ms: int = 3000,
                 downloader: Downloader | None = None, recognizer=None):
        super().__init__()
        self.setWindowTitle("Karaoke in famiglia")
        self.resize(1180, 820)
        self.setMinimumSize(1020, 780)
        self.setAcceptDrops(True)
        self.player, self.settings, self.library = player, settings, library
        self._config_path = config_path
        self.interstitial_ms = interstitial_ms
        self.karaoke = window or KaraokeWindow(player, settings.lyrics_delay_ms)
        self.mic: MicEngine | None = None
        self._queue_mode = False  # sta suonando un brano preso dalla coda
        self._start_token = 0
        self._pending: tuple[QueueItem, int] | None = None  # brano annunciato dal cartello, non ancora partito
        self._worker: ImportWorker | None = None
        self._refreshing_queue = False

        self.downloader = downloader or YtDlpDownloader()
        self.manager = DownloadManager(library, self.downloader)
        library.wish_reset_interrupted()
        self._real_ai = recognizer is None
        if recognizer is None:
            from karaoke.lyrics.whisper_backend import WhisperXBackend
            recognizer = WhisperXBackend()
        self.processing = ProcessingManager(library, recognizer)
        self.processing.event.connect(self.say)
        self.processing.step.connect(lambda _i, t: self.say(t))
        self.processing.finished.connect(lambda _i, ok, m: self.say(m if ok else "Errore: " + m))
        self.processing.changed.connect(self._library_changed)
        self._known_ids = {s.id for s in library.search()}  # la copertina si cerca da sola solo per i brani nuovi
        self.covers = CoverFetcher(library, self)
        self.covers.changed.connect(self.refresh_library)
        self.covers.finished.connect(lambda m: self.say(m))

        self.guest = GuestServer(library)
        self.guest.queue_changed.connect(self._guest_added)
        self.party = PartyWindow()
        self.party_paused = False
        self._pause_shown = False
        self.queue_delegate = QueueDelegate(self)
        root = BackgroundRoot()
        self.root = root
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.settings_tabs = self._build_tabs()  # audio, dispositivi, attività (+ crea la scheda dei download)
        self.settings_dialog = QDialog(self)
        self.settings_dialog.setWindowTitle("Impostazioni")
        self.settings_dialog.resize(560, 520)
        QVBoxLayout(self.settings_dialog).addWidget(self.settings_tabs)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        sing = QWidget()
        sing.setObjectName("page")
        sl = QVBoxLayout(sing)
        sl.setContentsMargins(18, 14, 18, 14)
        split = QSplitter(Qt.Horizontal)
        split.addWidget(self._build_library_panel())
        split.addWidget(self._build_queue_panel())
        split.setSizes([640, 440])
        split.setHandleWidth(14)
        sl.addWidget(split, 1)
        self.tabs.addTab(sing, "Brani")
        self.downloads.layout().setContentsMargins(18, 14, 18, 14)
        self.downloads.setObjectName("page")
        self.tabs.addTab(self.downloads, "Download")
        corner = QWidget()
        cl = QHBoxLayout(corner)
        cl.setContentsMargins(0, 0, 12, 0)
        self.theme_box = QComboBox()
        for name in themes.THEMES:
            self.theme_box.addItem(name)
        self.theme_box.setCurrentText(themes.get(settings.theme).name)
        self.theme_box.setToolTip("Tema")
        self.settings_btn = QPushButton("Impostazioni")
        cl.addWidget(QLabel("Tema"))
        cl.addWidget(self.theme_box)
        cl.addWidget(self.settings_btn)
        self.tabs.setCornerWidget(corner, Qt.TopRightCorner)
        self.logo = LogoWidget()
        holder = QWidget()
        hl = QHBoxLayout(holder)
        hl.setContentsMargins(20, 0, 24, 0)
        hl.addWidget(self.logo)
        self.tabs.setCornerWidget(holder, Qt.TopLeftCorner)
        lay.addWidget(self.tabs, 1)

        # barra di riproduzione, sempre visibile
        bar = QFrame()
        bar.setObjectName("bar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(20, 12, 20, 12)
        bl.setSpacing(14)
        self.play_btn = QPushButton()  # grande e rotondo, con l'icona disegnata
        self.play_btn.setObjectName("roundplay")
        self.play_btn.setToolTip("Play / Pausa")
        self.play_btn.setFixedSize(52, 52)
        self.skip_btn = QPushButton("Avanti")
        self.skip_btn.setToolTip("Salta / Avanti")
        mid = QVBoxLayout()
        mid.setSpacing(4)
        self.now_label = QLabel("Nessun brano")
        self.now_label.setObjectName("now")
        self.now_label.setMinimumWidth(1)  # un titolo lungo si taglia, non spinge via i comandi
        self.pos_slider = QSlider(Qt.Horizontal)
        self.pos_slider.setRange(0, 1000)
        self.time_label = QLabel("0:00 / 0:00")
        self.time_label.setObjectName("muted")
        srow = QHBoxLayout()
        self.pos_slider.setMaximumWidth(360)
        srow.addWidget(self.pos_slider, 1)
        srow.addWidget(self.time_label)
        srow.addStretch()
        mid.addWidget(self.now_label)
        mid.addLayout(srow)
        self.show_btn = QPushButton("Finestra karaoke")
        self.open_btn = QPushButton("Apri brano…")
        self.party_btn = QPushButton("Serata")
        self.party_btn.setToolTip("Schermo intero con chi canta, il prossimo e la coda")
        bl.addWidget(self.play_btn)
        bl.addWidget(self.skip_btn)
        bl.addLayout(mid, 1)
        self.bar_volumes = VolumeControls(self.base_vol, self.mic_vol, self.mic_mute)
        bl.addWidget(self.bar_volumes)
        self.party.add_volume_controls(VolumeControls(self.base_vol, self.mic_vol, self.mic_mute))
        bl.addWidget(self.party_btn)
        bl.addWidget(self.show_btn)
        bl.addWidget(self.open_btn)
        lay.addWidget(bar)

        self._fill_devices(enable_audio_devices)
        self.set_theme(self.settings.theme)
        self._apply_background()
        self._apply_karaoke_look()
        self._wire()
        self._apply_all()
        self.refresh_library()
        self.refresh_queue()

        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._refresh_position)
        self._timer.start()

    # ------------------------------------------------------------------ costruzione
    def _build_library_panel(self) -> QWidget:
        w = QWidget()
        w.setObjectName("plain")
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setObjectName("bigsearch")
        self.search.setPlaceholderText("Cerca un brano o un artista…")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumHeight(48)
        top.addWidget(self.search, 1)
        self.view_btn = QToolButton()
        self.view_btn.setObjectName("viewbtn")
        self.view_btn.setCheckable(True)
        self.view_btn.setChecked(True)
        self.view_btn.setText("Elenco")
        self.view_btn.setToolTip("Passa da copertine a elenco")
        self.view_btn.setMinimumSize(88, 48)
        top.addWidget(self.view_btn)
        v.addLayout(top)
        self.f_fav = QCheckBox("Preferiti")
        v.addWidget(self.f_fav)
        self.song_list = QListWidget()
        self.song_list.setObjectName("tiles")
        self.song_delegate = SongDelegate(self)
        self.tile_delegate = TileDelegate(self)
        self.song_list.setItemDelegate(self.tile_delegate)
        self.song_list.setViewMode(QListView.IconMode)
        self.song_list.setResizeMode(QListView.Adjust)
        self.song_list.setMovement(QListView.Static)
        self.song_list.setUniformItemSizes(True)
        self.song_list.setSpacing(2)
        self.song_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.song_list.setMouseTracking(True)
        v.addWidget(self.song_list, 1)
        b = QHBoxLayout()
        self.import_menu = QMenu(self)
        self.import_files_btn = self.import_menu.addAction("Importa file…")
        self.import_dir_btn = self.import_menu.addAction("Importa cartella…")
        self.import_menu.addSeparator()
        self.covers_btn = self.import_menu.addAction("Cerca copertine mancanti")
        self.song_menu = QMenu(self)
        self.fav_btn = self.song_menu.addAction("Preferito sì/no")
        self.edit_btn = self.song_menu.addAction("Modifica dati…")
        self.song_menu.addSeparator()
        self.lyrics_btn = self.song_menu.addAction("Cerca testo…")
        self.prep_btn = self.song_menu.addAction("Sincronizza testo…")
        self.timing_btn = self.song_menu.addAction("Editor tempi…")
        self.song_menu.addSeparator()
        self.cover_btn = self.song_menu.addAction("Cambia copertina…")
        self.song_menu.addSeparator()
        self.del_btn = self.song_menu.addAction("Rimuovi dalla libreria")
        t = QToolButton()
        t.setText("Importa")
        t.setMenu(self.import_menu)
        t.setPopupMode(QToolButton.InstantPopup)
        b.addWidget(t)
        hint = QLabel("Doppio clic = in coda  ·  clic destro = altre azioni  ·  trascina qui i file per importarli")
        hint.setObjectName("muted")
        b.addWidget(hint, 1, Qt.AlignRight)
        v.addLayout(b)
        return w

    def _show_song_menu(self, pos) -> None:
        item = self.song_list.itemAt(pos)
        if item:  # sullo spazio vuoto niente menu
            self.song_list.setCurrentItem(item)
            self.song_menu.popup(self.song_list.viewport().mapToGlobal(pos))

    def _set_library_view(self, grid: bool) -> None:
        self.song_list.setItemDelegate(self.tile_delegate if grid else self.song_delegate)
        self.song_list.setViewMode(QListView.IconMode if grid else QListView.ListMode)
        if grid:
            self.song_list.setResizeMode(QListView.Adjust)
            self.song_list.setMovement(QListView.Static)
        self.song_list.setUniformItemSizes(True)
        self.view_btn.setText("Elenco" if grid else "Copertine")
        self.song_list.scheduleDelayedItemsLayout()
        self.song_list.viewport().update()

    def _build_queue_panel(self) -> QWidget:
        w = QWidget()
        w.setObjectName("plain")
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        self.now_card = NowCard()
        self.now_card.setMinimumHeight(176)
        v.addWidget(self.now_card)
        card = QWidget()
        card.setObjectName("card")
        card.setAttribute(Qt.WA_StyledBackground, True)
        cv = QVBoxLayout(card)
        cv.setContentsMargins(14, 12, 14, 12)
        cv.setSpacing(10)
        head = QHBoxLayout()
        h = QLabel("In coda")
        h.setObjectName("heading")
        head.addWidget(h)
        head.addStretch(1)
        self.phone_btn = QPushButton("Dal cellulare")
        self.phone_btn.setToolTip("Gli ospiti scelgono i brani dal telefono (QR)")
        head.addWidget(self.phone_btn)
        cv.addLayout(head)
        self.queue_list = QListWidget()
        self.queue_list.setDragDropMode(QListWidget.InternalMove)
        self.queue_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.queue_list.setTextElideMode(Qt.ElideRight)
        self.queue_list.setItemDelegate(self.queue_delegate)
        self.queue_list.setMouseTracking(True)
        cv.addWidget(self.queue_list, 1)
        b = QHBoxLayout()
        b.setSpacing(6)
        self.up_btn, self.down_btn = QPushButton(), QPushButton()
        self.rm_btn, self.clear_btn = QPushButton("Togli"), QPushButton("Svuota")
        self.up_btn.setToolTip("Sposta su")
        self.down_btn.setToolTip("Sposta giù")
        for x in (self.up_btn, self.down_btn, self.rm_btn, self.clear_btn):
            b.addWidget(x)
        b.addStretch(1)
        lab = QLabel("Tonalità")
        lab.setObjectName("muted")
        self.queue_tone = QSpinBox()
        self.queue_tone.setRange(-12, 12)
        self.queue_tone.setToolTip("Tonalità del brano selezionato in coda (semitoni)")
        self.queue_tone.setEnabled(False)
        b.addWidget(lab)
        b.addWidget(self.queue_tone)
        cv.addLayout(b)
        v.addWidget(card, 1)
        return w

    def _build_tabs(self) -> QTabWidget:
        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        # audio
        box = QWidget()
        form = QFormLayout(box)
        s = self.settings
        self.base_vol, self.mic_vol, self.reverb = _slider(s.base_volume), _slider(s.mic_volume), _slider(s.reverb)
        self.mic_gate = _slider(s.mic_gate)
        self.mic_fb = QCheckBox("Anti-ritorno (fischi e eco dalle casse)")
        self.mic_fb.setChecked(s.mic_feedback)
        self.mic_mute = QCheckBox("Muto microfoni")
        self.mic_mute.setChecked(s.mic_muted)
        self.delay = QSpinBox()
        self.delay.setRange(-2000, 2000)
        self.delay.setSingleStep(50)
        self.delay.setSuffix(" ms")
        self.delay.setValue(s.lyrics_delay_ms)
        form.addRow("Volume base", self.base_vol)
        form.addRow("Volume microfono", self.mic_vol)
        form.addRow("Riverbero", self.reverb)
        form.addRow("Noise gate (0 = spento)", self.mic_gate)
        form.addRow("", self.mic_fb)
        form.addRow("", self.mic_mute)
        form.addRow("Ritardo testo (+ = più tardi)", self.delay)
        self.pitch = QSpinBox()
        self.pitch.setRange(-12, 12)
        self.pitch.setSuffix(" semitoni")
        self.speed = QSpinBox()
        self.speed.setRange(50, 150)
        self.speed.setSingleStep(5)
        self.speed.setSuffix(" %")
        self.speed.setValue(100)
        form.addRow("Tonalità (brano in corso)", self.pitch)
        form.addRow("Velocità (brano in corso)", self.speed)
        tabs.addTab(box, "Audio")
        # aspetto: sfondo con trasparenza
        look = QWidget()
        lf = QFormLayout(look)
        self.bg_btn = QPushButton("Scegli immagine…")
        self.bg_clear_btn = QPushButton("Togli sfondo")
        self.bg_opacity = _slider(s.background_opacity)
        self.bg_opacity.setToolTip("Trasparenza: a sinistra l'immagine quasi non si vede, a destra si vede tutta")
        self.bg_label = QLabel(Path(s.background).name if s.background else "Nessuno sfondo")
        self.bg_label.setObjectName("muted")
        brow = QHBoxLayout()
        brow.addWidget(self.bg_btn)
        brow.addWidget(self.bg_clear_btn)
        lf.addRow("Sfondo del programma", brow)
        lf.addRow("", self.bg_label)
        lf.addRow("Visibilità dello sfondo", self.bg_opacity)
        # finestra karaoke: sfondo animato e duetti
        self.kbg_box = QComboBox()
        for key, label in KARAOKE_BG.items():
            self.kbg_box.addItem(label, key)
        self.kbg_box.setCurrentIndex(max(self.kbg_box.findData(s.lyrics_bg), 0))
        self.kbg_img_btn = QPushButton("Scegli immagine…")
        self.kbg_img_label = QLabel(Path(s.lyrics_bg_image).name if s.lyrics_bg_image else "")
        self.kbg_img_label.setObjectName("muted")
        self.duet_box = QCheckBox("Duetto: alterna due colori riga per riga (se il testo non ha M:/F:/D:)")
        self.duet_box.setChecked(s.duet_auto)
        krow = QHBoxLayout()
        krow.addWidget(self.kbg_box, 1)
        krow.addWidget(self.kbg_img_btn)
        lf.addRow("Sfondo finestra karaoke", krow)
        lf.addRow("", self.kbg_img_label)
        lf.addRow("", self.duet_box)
        tabs.addTab(look, "Aspetto")
        # dispositivi
        dbox = QWidget()
        dform = QFormLayout(dbox)
        self.mode = QComboBox()
        self.mode.addItem("Microfono USB nel PC", "usb")
        self.mode.addItem("Mixer (al PC va solo la musica)", "mixer")
        self.mode.setCurrentIndex(0 if s.mic_mode == "usb" else 1)
        self.music_out, self.mic_in, self.mic_out = QComboBox(), QComboBox(), QComboBox()
        self.test_btn = QPushButton("Prova audio")
        dform.addRow("Modo", self.mode)
        dform.addRow("Uscita musica", self.music_out)
        dform.addRow("Ingresso microfono", self.mic_in)
        dform.addRow("Uscita microfono", self.mic_out)
        dform.addRow("", self.test_btn)
        tabs.addTab(dbox, "Dispositivi")
        # attività
        act = QWidget()
        av = QVBoxLayout(act)
        self.status = QLabel("")
        self.import_label = QLabel("Nessuna importazione in corso")
        self.import_bar = QProgressBar()
        self.import_bar.setVisible(False)
        self.import_cancel = QPushButton("Annulla importazione")
        self.import_cancel.setVisible(False)
        for x in (self.status, self.import_label, self.import_bar, self.import_cancel):
            av.addWidget(x)
        av.addStretch(1)
        tabs.addTab(act, "Attività")
        self.downloads = DownloadsTab(self.library, self.downloader, self.manager, self.settings, self._config_path)
        self.downloads.log.connect(self.say)
        self.downloads.library_changed.connect(self._library_changed)
        return tabs

    # ------------------------------------------------------------------ dispositivi
    def _fill_devices(self, enable: bool) -> None:
        self.music_out.addItem("Predefinito", "auto")
        for name, desc in self.player.audio_devices():
            if name != "auto":
                self.music_out.addItem(desc, name)
        i = self.music_out.findData(self.settings.music_output_device)
        self.music_out.setCurrentIndex(max(i, 0))
        if not enable:
            return
        try:
            ins, outs = devices.input_devices(), devices.output_devices()
        except Exception as e:  # PortAudio non disponibile
            self.status.setText(f"Audio microfono non disponibile: {e}")
            return
        for d in ins:
            self.mic_in.addItem(d.name, d.index)
        for d in outs:
            self.mic_out.addItem(d.name, d.index)
        for combo, saved in ((self.mic_in, self.settings.mic_input_device),
                             (self.mic_out, self.settings.mic_output_device)):
            i = combo.findData(saved)
            if i >= 0:
                combo.setCurrentIndex(i)

    # ------------------------------------------------------------------ collegamenti
    def _wire(self) -> None:
        self.settings_btn.clicked.connect(self.settings_dialog.show)
        self.tabs.tabBar().setDrawBase(False)
        self.theme_box.currentTextChanged.connect(self.set_theme)
        self.phone_btn.clicked.connect(self.show_guest_dialog)
        self.view_btn.toggled.connect(self._set_library_view)
        self.party_btn.clicked.connect(self.open_party)
        self.party.play_clicked.connect(self.play_pause)
        self.party.karaoke_clicked.connect(self._party_karaoke)
        self.karaoke.visibility_changed.connect(self.party.karaoke_btn.setChecked)
        self.party.skip_clicked.connect(self.play_next)
        self.party.pause_toggled.connect(self.set_party_pause)
        self.party.phone_clicked.connect(self.show_guest_dialog)
        self.kbg_box.currentIndexChanged.connect(self._karaoke_look_changed)
        self.duet_box.toggled.connect(self._karaoke_look_changed)
        self.kbg_img_btn.clicked.connect(self.choose_karaoke_image)
        self.bg_btn.clicked.connect(self.choose_background)
        self.bg_clear_btn.clicked.connect(self.clear_background)
        self.bg_opacity.valueChanged.connect(self._background_opacity_changed)
        self.bg_opacity.sliderReleased.connect(self._save_settings)
        self.open_btn.clicked.connect(self.choose_file)
        self.play_btn.clicked.connect(self.play_pause)
        self.skip_btn.clicked.connect(self.play_next)
        self.show_btn.setCheckable(True)  # acceso (colore del tema) = finestra aperta
        self.show_btn.clicked.connect(self.karaoke.toggle_visible)
        self.karaoke.visibility_changed.connect(self.show_btn.setChecked)
        for s in (self.base_vol, self.mic_vol, self.reverb, self.mic_gate):
            s.valueChanged.connect(self._changed)
        self.mic_mute.toggled.connect(self._changed)
        self.mic_fb.toggled.connect(self._changed)
        self.delay.valueChanged.connect(self._changed)
        self.pitch.valueChanged.connect(self._tempo_changed)
        self.speed.valueChanged.connect(self._tempo_changed)
        self.queue_tone.valueChanged.connect(self._queue_tone_changed)
        self.queue_list.itemSelectionChanged.connect(self._queue_selection_changed)
        for c in (self.mode, self.music_out, self.mic_in, self.mic_out):
            c.currentIndexChanged.connect(self._changed)
        self.test_btn.clicked.connect(self.test_audio)
        self.pos_slider.sliderReleased.connect(self._seek)
        # libreria
        self.search.textChanged.connect(self.refresh_library)
        self.search.returnPressed.connect(self._search_enter)
        self.f_fav.toggled.connect(self.refresh_library)
        self.song_list.itemActivated.connect(lambda _i: self.enqueue_selected())
        self.covers_btn.triggered.connect(self.fetch_missing_covers)
        self.cover_btn.triggered.connect(self.choose_cover)
        self.song_list.setContextMenuPolicy(Qt.CustomContextMenu)  # anche da tastiera (tasto Menu)
        self.song_list.customContextMenuRequested.connect(self._show_song_menu)
        self.import_files_btn.triggered.connect(self.choose_import_files)
        self.import_dir_btn.triggered.connect(self.choose_import_dir)
        self.fav_btn.triggered.connect(self.toggle_favorite)
        self.edit_btn.triggered.connect(self.edit_selected)
        self.lyrics_btn.triggered.connect(self.search_lyrics)
        self.prep_btn.triggered.connect(self.prepare_karaoke)
        self.timing_btn.triggered.connect(self.edit_timing)
        self.del_btn.triggered.connect(self.remove_selected)
        self.import_cancel.clicked.connect(lambda: self._worker and self._worker.cancel())
        # coda
        self.up_btn.clicked.connect(lambda: self.move_selected(-1))
        self.down_btn.clicked.connect(lambda: self.move_selected(1))
        self.rm_btn.clicked.connect(self.dequeue_selected)
        self.clear_btn.clicked.connect(self.clear_queue)
        self.queue_list.model().rowsMoved.connect(self._queue_dragged)

    def _apply_background(self) -> None:
        s = self.settings
        ok = self.root.set_image(s.background, s.background_opacity)
        if s.background and not ok:
            self.bg_label.setText("Immagine non trovata: " + Path(s.background).name)
        self._restyle()

    def _restyle(self) -> None:
        t = themes.get(self.settings.theme)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(themes.stylesheet(t, translucent=self.root.has_image))
        self.root.set_theme(t)

    # ------------------------------------------------------------------ cellulare e serata
    def show_guest_dialog(self) -> None:
        dlg = GuestDialog(self.guest, self)
        dlg.exec()
        self._update_party()

    def _guest_added(self, text: str) -> None:
        self.say(text)
        self.refresh_queue()

    def open_party(self) -> None:
        self.party.set_theme(themes.get(self.settings.theme))
        self.party.karaoke_btn.setChecked(self.karaoke.isVisible())
        self._update_party()
        screens = QApplication.screens()
        self.party.show()
        if screens:
            self.party.windowHandle().setScreen(screens[0])
        self.party.showFullScreen()
        self.party.raise_()

    def _party_karaoke(self) -> None:
        self.karaoke.toggle_visible()
        if self.karaoke.isVisible():
            self.karaoke.raise_()

    def _set_icons(self, t) -> None:
        self._icon_theme = t
        self._play_icon_state = None
        self.skip_btn.setIcon(icon("next", t.text))
        for c in (self.bar_volumes, self.party.volumes):
            c.set_icon_color(t.text)
        self.up_btn.setIcon(icon("up", t.text))
        self.down_btn.setIcon(icon("down", t.text))
        self._sync_play_icon()

    def _sync_play_icon(self) -> None:
        playing = bool(self.karaoke.kind is not None and self.player.is_playing())
        if playing != getattr(self, "_play_icon_state", None):
            self._play_icon_state = playing
            t = self._icon_theme
            self.play_btn.setIcon(icon("pause" if playing else "play", t.accent_text, 30))
            self.play_btn.setIconSize(QSize(30, 30))

    def _update_now_card(self) -> None:
        now = self.now_label.text() if self.now_label.text() != "Nessun brano" else ""
        who, _, title = now.partition(": ")
        if not title:
            who, title = ("", now)
        try:
            queue = self.library.queue_list()
        except sqlite3.ProgrammingError:  # libreria già chiusa (chiusura dell'app)
            return
        nxt = ": ".join(x for x in (queue[0].singer, queue[0].song.label) if x) if queue else ""
        if now:
            playing = self.karaoke.kind is not None
            self.now_card.set_content("ORA CANTA" if playing else "IN PAUSA", who or "Che si canti!", title, nxt)
        elif queue:
            who, label = queue[0].singer, queue[0].song.label  # senza nome il titolo va in grande
            self.now_card.set_content("PROSSIMO", who or label, label if who else "", "")
        else:
            self.now_card.set_content("IN ATTESA", "Nessun brano", "Scegli una canzone e mettila in coda", "")

    def _update_party(self) -> None:
        self._update_now_card()
        self._sync_play_icon()
        self.logo.set_active(bool(self.karaoke.kind is not None and self.player.is_playing()))
        self.guest.now_text = self.now_label.text() if self.now_label.text() != "Nessun brano" else ""
        self.party.set_phone_url(self.guest.url() if self.guest.running else "")
        if self.party.isVisible():
            q = [(it.singer, it.song.label) for it in self.library.queue_list()]
            self.party.update_view(self.guest.now_text, q)

    def set_party_pause(self, on: bool) -> None:
        """«Pausa serata»: ferma il brano e non parte il successivo finché non si riprende."""
        self.party_paused = on
        self._pause_shown = False
        if self.party.pause_btn.isChecked() != on:
            self.party.pause_btn.setChecked(on)
        if on:
            if self.karaoke.kind is not None and self.player.is_playing():
                self.player.pause()
        elif self._start_pending():
            return
        elif self.karaoke.kind is not None and not self.player.finished() and not self.player.is_playing():
            self.player.play()

    def _apply_karaoke_look(self) -> None:
        s = self.settings
        self.karaoke.set_background(s.lyrics_bg, s.lyrics_bg_image)
        self.karaoke.duet_auto = s.duet_auto
        self.kbg_img_btn.setEnabled(s.lyrics_bg == "immagine")

    def _karaoke_look_changed(self, *_) -> None:
        s = self.settings
        s.lyrics_bg = self.kbg_box.currentData()
        s.duet_auto = self.duet_box.isChecked()
        self._apply_karaoke_look()
        self._save_settings()

    def choose_karaoke_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Immagine per la finestra karaoke", "",
                                              "Immagini (*.png *.jpg *.jpeg *.webp *.bmp)")
        if path:
            self.settings.lyrics_bg_image = path
            self.kbg_img_label.setText(Path(path).name)
            self._apply_karaoke_look()
            self._save_settings()

    def choose_background(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Scegli lo sfondo", "", "Immagini (*.png *.jpg *.jpeg *.webp *.bmp)")
        if path:
            self.settings.background = path
            self.bg_label.setText(Path(path).name)
            self._apply_background()
            self._save_settings()

    def clear_background(self) -> None:
        self.settings.background = ""
        self.bg_label.setText("Nessuno sfondo")
        self._apply_background()
        self._save_settings()

    def _background_opacity_changed(self, v: int) -> None:
        self.settings.background_opacity = v
        self.root.set_opacity(v)

    def _save_settings(self) -> None:
        if self._config_path is not None:
            self.settings.save(self._config_path)

    def set_theme(self, name: str) -> None:
        t = themes.get(name)
        self.settings.theme = t.name
        self._restyle()
        self.karaoke.set_theme(t)
        self.song_delegate.theme = self.queue_delegate.theme = self.tile_delegate.theme = t
        self.now_card.set_theme(t)
        self.logo.set_theme(t)
        self._set_icons(t)
        if hasattr(self, "song_list"):
            self.song_list.viewport().update()
            self.queue_list.viewport().update()
        self._save_settings()

    def _search_enter(self) -> None:
        text = self.search.text().strip()
        if is_youtube_url(text):  # un link incollato va nella lista «Da scaricare»
            self.search.clear()
            self.tabs.setCurrentWidget(self.downloads)
            self.downloads.add_link(text)

    def _library_changed(self) -> None:
        self.refresh_library()
        self._fetch_new_covers()

    def _changed(self, *_):
        self._apply_all()
        self.settings.save(self._config_path)

    def _apply_all(self) -> None:
        s = self.settings
        s.base_volume, s.mic_volume, s.reverb = self.base_vol.value(), self.mic_vol.value(), self.reverb.value()
        s.mic_muted, s.lyrics_delay_ms = self.mic_mute.isChecked(), self.delay.value()
        s.mic_gate, s.mic_feedback = self.mic_gate.value(), self.mic_fb.isChecked()
        s.mic_mode = self.mode.currentData()
        s.music_output_device = self.music_out.currentData() or "auto"
        s.mic_input_device = self.mic_in.currentData()
        s.mic_output_device = self.mic_out.currentData()
        self.player.set_volume(s.base_volume)
        self.player.set_audio_device(s.music_output_device)
        self.karaoke.set_delay_ms(s.lyrics_delay_ms)
        enabled = s.mic_mode == "usb"
        for w in (self.mic_vol, self.reverb, self.mic_gate, self.mic_fb, self.mic_mute, self.mic_in, self.mic_out):
            w.setEnabled(enabled)
        for c in (self.bar_volumes, self.party.volumes):
            c.set_mic_enabled(enabled)
        if self.mic is not None:
            self.mic.set_volume(s.mic_volume / 100)
            self.mic.set_reverb(s.reverb / 100)
            self.mic.set_muted(s.mic_muted)
            self.mic.set_gate(s.mic_gate / 100)
            self.mic.set_feedback(s.mic_feedback)
        self._sync_mic()

    def _sync_mic(self) -> None:
        s = self.settings
        want = s.mic_mode == "usb" and s.mic_input_device is not None and s.mic_output_device is not None
        same = (self.mic is not None and self.mic.input_device == s.mic_input_device
                and self.mic.output_device == s.mic_output_device)
        if self.mic is not None and (not want or not same):
            self.mic.stop()
            self.mic = None
        if want and self.mic is None:
            try:
                eng = MicEngine(s.mic_input_device, s.mic_output_device, volume=s.mic_volume / 100,
                                reverb=s.reverb / 100, muted=s.mic_muted,
                                gate=s.mic_gate / 100, feedback=s.mic_feedback)
                eng.start()
                self.mic = eng
                self.status.setText("Microfono attivo")
            except Exception as e:
                self.status.setText(f"Microfono non avviato: {e}")
        elif not want:
            self.status.setText("Microfono spento" if s.mic_mode == "usb" else "Modo mixer: solo musica")

    # ------------------------------------------------------------------ copertine
    def _cover_path(self, song: Song):
        return self.library.root / song.folder / covers.NAME

    def _fetch_new_covers(self) -> None:
        new = [s for s in self.library.search() if s.id not in self._known_ids]
        self._known_ids |= {s.id for s in new}
        self.covers.fetch([s for s in new if not self._cover_path(s).is_file()])

    def fetch_missing_covers(self) -> None:
        todo = [s for s in self.library.search() if not self._cover_path(s).is_file()]
        self.say(f"Cerco {len(todo)} copertine…" if todo else "Tutti i brani hanno già la copertina.")
        self.covers.fetch(todo)

    def choose_cover(self) -> None:
        s = self.selected_song()
        if not s:
            return
        dlg = CoverDialog(f"{s.artist} {s.title}".strip(), self)
        if dlg.exec() == QDialog.Accepted and dlg.data is not None:
            self.set_cover(s, dlg.data)

    def set_cover(self, song: Song, data: bytes) -> None:
        """data vuoto = togli."""
        if not data:
            self._cover_path(song).unlink(missing_ok=True)
        elif not covers.save_cover(self.library.root / song.folder, data):
            self.say("Non riesco a usare questa immagine.")
        self.refresh_library()

    # ------------------------------------------------------------------ libreria
    def refresh_library(self, *_) -> None:
        selected = self.selected_song()
        songs = self.library.search(self.search.text(), "", "", "", self.f_fav.isChecked())
        self.song_list.clear()
        for s in songs:
            it = QListWidgetItem(f"{'★ ' if s.favorite else ''}{s.label}   [{KIND_TAG.get(s.kind, s.kind)}]")
            it.setData(Qt.UserRole, s.id)
            it.setData(COVER_ROLE, str(self._cover_path(s)))
            self.song_list.addItem(it)
            if selected and s.id == selected.id:
                self.song_list.setCurrentItem(it)

    def selected_song(self) -> Song | None:
        it = self.song_list.currentItem()
        return self.library.get(it.data(Qt.UserRole)) if it else None

    def toggle_favorite(self) -> None:
        s = self.selected_song()
        if s:
            self.library.set_favorite(s.id, not s.favorite)
            self.refresh_library()

    def prepare_karaoke(self) -> None:
        s = self.selected_song()
        if not s:
            self.say("Seleziona un brano della libreria.")
            return
        media = self.library.media_path(s)
        needs_ai = not (media.with_suffix(".lrc").exists() or media.with_suffix(".lrc.orig").exists())
        if self._real_ai and needs_ai:
            from karaoke.separation.hardware import ai_status
            ok, why = ai_status()
            if not ok:
                self.say(why)
                QMessageBox.information(self, "Sincronizza testo", why)
                return
        self.processing.prepare(s.id)
        self.say("Lavoro avviato in background: puoi continuare a cantare.")

    def edit_timing(self) -> None:
        s = self.selected_song()
        if not s:
            self.say("Seleziona un brano della libreria.")
            return
        from karaoke.lyrics.media import find_lrc
        from karaoke.ui.timing_editor import TimingEditor
        media = self.library.media_path(s)
        lrc = find_lrc(media)
        if lrc is None:
            self.say("Questo brano non ha un testo con i tempi: usa «Cerca testo…» o «Sincronizza testo…».")
            return
        self._start_token += 1
        self._queue_mode = False
        self._set_tempo(0, 100)
        if not self.karaoke.open_media(media):
            self.say("File mancante.")
            return
        self.karaoke.show_on_best_screen()
        self.player.pause()
        dlg = TimingEditor(self.player, media, lrc, parent=self)
        self.timing_dialog = dlg
        dlg.exec()
        self.player.stop()

    def search_lyrics(self) -> None:
        s = self.selected_song()
        if not s:
            self.say("Seleziona un brano della libreria.")
            return
        from karaoke.lyrics import lrclib
        from karaoke.ui.lyrics_dialog import LyricsSearchDialog
        dlg = LyricsSearchDialog(s.label, parent=self)
        dlg.run_search()
        if dlg.exec() == QDialog.Accepted and dlg.chosen():
            r = dlg.chosen()
            try:
                dest = lrclib.save_for_song(self.library.media_path(s), r)
            except OSError as e:
                self.say(f"Non riesco a salvare il testo: {e}")
                return
            self.say(f"Testo salvato ({dest.name})." if r.has_sync else
                     f"Salvato solo il testo senza tempi ({dest.name}): serve la sincronizzazione per usarlo.")

    def edit_selected(self) -> None:
        s = self.selected_song()
        if not s:
            return
        dlg = EditSongDialog(s, self)
        if dlg.exec() == QDialog.Accepted:
            title, artist, genre, lang = dlg.values()
            if not title or not self.library.update_song(s.id, title, artist, genre, lang):
                QMessageBox.warning(self, "Modifica", "Titolo vuoto, oppure esiste già un brano uguale.")
                return
            self.refresh_library()
            self.refresh_queue()

    def remove_selected(self) -> None:
        s = self.selected_song()
        if not s:
            return
        ok = QMessageBox.question(self, "Rimuovi",
                                  f"Tolgo «{s.label}» dalla libreria e cancello la sua copia?\n"
                                  "Il file originale da cui l'hai importato non viene toccato.")
        if ok == QMessageBox.Yes:
            self.library.remove_song(s.id)
            self.refresh_library()
            self.refresh_queue()

    # ------------------------------------------------------------------ importazione
    def choose_import_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Importa brani", "", IMPORT_FILTER)
        if paths:
            self.start_import(paths)

    def choose_import_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Importa cartella")
        if d:
            self.start_import([d])

    def dragEnterEvent(self, ev) -> None:
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev) -> None:
        paths = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.start_import(paths)
            ev.acceptProposedAction()

    def start_import(self, paths: list[str]) -> bool:
        if self._worker is not None and self._worker.isRunning():
            self.status.setText("C'è già un'importazione in corso")
            return False
        self._worker = ImportWorker(self.library, [str(p) for p in paths])
        self._worker.progress.connect(self._import_progress)
        self._worker.done.connect(self._import_done)
        self.import_bar.setVisible(True)
        self.import_cancel.setVisible(True)
        self.import_bar.setRange(0, 0)
        self.import_label.setText("Importazione…")
        self._worker.start()
        return True

    def _import_progress(self, done: int, total: int, name: str) -> None:
        self.import_bar.setRange(0, max(total, 1))
        self.import_bar.setValue(done)
        self.import_label.setText(f"Importazione {done}/{total}: {name}")

    def _import_done(self, rep: ImportReport) -> None:
        self.import_bar.setVisible(False)
        self.import_cancel.setVisible(False)
        text = rep.summary()
        extra = rep.errors[:3] + [f"già presente: {d}" for d in rep.duplicates[:3]]
        self.import_label.setText(text + ("\n" + "\n".join(extra) if extra else ""))
        self.last_report = rep
        self.refresh_library()
        self._fetch_new_covers()
        self.import_finished.emit(rep)
        if self._worker is not None:
            self._worker.wait()

    # ------------------------------------------------------------------ coda
    def refresh_queue(self) -> None:
        self._refreshing_queue = True  # non bloccare i segnali del modello: la vista non si aggiornerebbe
        self.queue_list.clear()
        for n, q in enumerate(self.library.queue_list(), 1):
            who = q.singer or "—"
            it = QListWidgetItem(f"{n}. {who}: {q.song.label}   (tonalità {q.tone:+d})")
            it.setData(Qt.UserRole, q.id)
            self.queue_list.addItem(it)
        self._refreshing_queue = False

    def _selected_queue_id(self) -> int | None:
        it = self.queue_list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def say(self, text: str) -> None:
        self.status.setText(text)
        self.statusBar().showMessage(text, 6000)

    def enqueue_selected(self) -> None:
        s = self.selected_song()
        if not s:
            self.say("Scegli prima un brano nella libreria (un clic sul brano)")
            return
        self.library.queue_add(s.id)
        self.refresh_queue()
        self.say(f"In coda: {s.label}")

    def play_pause(self) -> None:
        """Con un brano in corso: pausa/play. Altrimenti parte la coda, o il brano scelto nella libreria."""
        if self._start_pending():  # sul cartello: parte subito il brano annunciato
            return
        if self.karaoke.kind is not None:
            self.player.toggle()
        elif self.library.queue_list():
            self.play_next()
        else:
            s = self.selected_song()
            if s is None:
                self.say("Niente da suonare: scegli un brano e mettilo in coda")
            else:
                self.library.queue_add(s.id)
                self.refresh_queue()
                self.play_next()

    def dequeue_selected(self) -> None:
        qid = self._selected_queue_id()
        if qid is not None:
            self.library.queue_remove(qid)
            self.refresh_queue()

    def clear_queue(self) -> None:
        self.library.queue_clear()
        self.refresh_queue()

    def move_selected(self, delta: int) -> None:
        qid = self._selected_queue_id()
        if qid is None:
            return
        self.library.queue_move(qid, delta)
        self.refresh_queue()
        for r in range(self.queue_list.count()):
            if self.queue_list.item(r).data(Qt.UserRole) == qid:
                self.queue_list.setCurrentRow(r)

    def _queue_dragged(self, *_):
        if self._refreshing_queue:
            return
        ids = [self.queue_list.item(r).data(Qt.UserRole) for r in range(self.queue_list.count())]
        self.library.queue_reorder(ids)
        QTimer.singleShot(0, self.refresh_queue)  # rinumera dopo il trascinamento

    # ------------------------------------------------------------------ riproduzione
    def play_next(self) -> bool:
        """Passa al prossimo brano della coda (con il cartello del cantante)."""
        item = self.library.queue_pop()
        self.refresh_queue()
        self._start_token += 1
        if item is None:
            self._queue_mode = False
            self.player.stop()
            self.karaoke.show_interstitial("La coda è finita.\nAggiungi altri brani!")
            self.now_label.setText("Nessun brano")
            return False
        self._queue_mode = False
        self.player.stop()
        who = f"{item.singer}\n" if item.singer else ""
        self.karaoke.show_interstitial(f"{who}{item.song.label}")
        self.karaoke.show_on_best_screen()
        token = self._start_token
        self._pending = (item, token)
        if self.interstitial_ms <= 0:
            self._card_done(token)
        else:
            QTimer.singleShot(self.interstitial_ms, lambda: self._card_done(token))
        return True

    def _set_tempo(self, pitch: int, speed: int) -> None:
        for w, v in ((self.pitch, pitch), (self.speed, speed)):
            w.blockSignals(True)
            w.setValue(v)
            w.blockSignals(False)
        self._tempo_changed()

    def _tempo_changed(self, *_):
        self.player.set_pitch(self.pitch.value())
        self.player.set_speed(self.speed.value() / 100)

    def _queue_selection_changed(self) -> None:
        qid = self._selected_queue_id()
        item = next((q for q in self.library.queue_list() if q.id == qid), None)
        self.queue_tone.blockSignals(True)
        self.queue_tone.setEnabled(item is not None)
        self.queue_tone.setValue(item.tone if item else 0)
        self.queue_tone.blockSignals(False)

    def _queue_tone_changed(self, value: int) -> None:
        qid = self._selected_queue_id()
        if qid is None or self._refreshing_queue:
            return
        self.library.queue_set_tone(qid, value)
        row = self.queue_list.currentRow()
        self.refresh_queue()
        self.queue_list.setCurrentRow(row)

    def _card_done(self, token: int) -> None:
        if token == self._start_token and not self.party_paused:  # in pausa serata il brano aspetta
            self._start_pending()

    def _start_pending(self) -> bool:
        pending, self._pending = self._pending, None
        if pending is None or pending[1] != self._start_token:
            return False  # niente in attesa, o nel frattempo è stato premuto «salta»
        self._start_item(pending[0])
        return True

    def _start_item(self, item: QueueItem) -> None:
        path = self.library.media_path(item.song)
        self._set_tempo(item.tone, 100)  # la tonalità scelta in coda; velocità normale
        if not self.karaoke.open_media(path):
            self.status.setText(f"File mancante: {item.song.label}")
            self.play_next()
            return
        self._queue_mode = True
        self.now_label.setText(f"{item.singer + ': ' if item.singer else ''}{item.song.label}")

    def choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Scegli un brano", "", FILTER)
        if path:
            self.open_path(path)

    def open_path(self, path: str) -> bool:
        self._start_token += 1
        self._queue_mode = False
        self._set_tempo(0, 100)
        ok = self.karaoke.open_media(path)
        if ok:
            self.now_label.setText(path.replace("\\", "/").rsplit("/", 1)[-1])
            self.karaoke.show_on_best_screen()
        else:
            QMessageBox.warning(self, "Brano", "Formato non supportato o file mancante.")
        return ok

    def test_audio(self) -> None:
        try:
            devices.play_test_tone(self.mic_out.currentData())
        except Exception as e:
            self.status.setText(f"Prova audio non riuscita: {e}")

    def _seek(self) -> None:
        d = self.player.duration()
        if d > 0:
            self.player.seek(d * self.pos_slider.value() / 1000)

    def _refresh_position(self) -> None:
        d = self.player.duration()
        if d > 0 and not self.pos_slider.isSliderDown():
            self.pos_slider.setValue(int(1000 * self.player.position() / d))
        self.time_label.setText(f"{_mmss(self.player.position() if d > 0 else 0)} / {_mmss(max(d, 0))}")
        self._update_party()
        if self._queue_mode and self.player.finished():
            if self.party_paused:
                if not self._pause_shown:
                    self._pause_shown = True
                    self.karaoke.show_interstitial("Pausa serata\nSi riparte tra poco")
            else:
                self.play_next()  # il brano è finito: avanti col prossimo

    def closeEvent(self, ev) -> None:
        self.guest.stop()
        self.party.close()
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(5000)
        self.manager.pause()
        self.manager.wait(8000)
        self.processing.wait(0.1)
        if self.mic is not None:
            self.mic.stop()
        self.karaoke.close()
        self.player.shutdown()
        self.library.close()
        super().closeEvent(ev)
