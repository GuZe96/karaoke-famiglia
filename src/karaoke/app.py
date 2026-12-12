"""Avvio: python -m karaoke [file]"""
from __future__ import annotations

import ctypes
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox

from karaoke.config import Settings, default_config_path, default_library_dir
from karaoke.library.db import Library
from karaoke.player.mpv_player import MpvPlayer, MpvUnavailable
from karaoke.ui.branding import make_icon
from karaoke.ui.console import Console


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    if sys.platform == "win32":  # senza, la barra di Windows mostra l'icona di Python
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("KaraokeFamiglia")
    app = QApplication(argv)
    app.setApplicationName("Karaoke in famiglia")
    app.setWindowIcon(make_icon())
    try:
        player = MpvPlayer()
    except MpvUnavailable as e:
        QMessageBox.critical(None, "Karaoke", str(e))
        return 1
    settings = Settings.load()
    library = Library(Path(settings.library_dir) if settings.library_dir else default_library_dir())
    library.rescan()  # l'indice si ricostruisce dalle cartelle, anche se la libreria arriva da un altro PC
    console = Console(player, settings, library, config_path=default_config_path())
    console.show()
    if len(argv) > 1:
        console.open_path(argv[1])
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
