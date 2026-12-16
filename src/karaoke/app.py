"""Avvio: python -m karaoke [file]"""
from __future__ import annotations

import ctypes
import sys
from pathlib import Path

import truststore
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from karaoke import deps, i18n, updates
from karaoke.config import Settings, default_config_path, default_library_dir, migrate_old_config
from karaoke.library.db import Library
from karaoke.player.mpv_player import MpvPlayer, MpvUnavailable
from karaoke.ui.branding import NAME, make_icon
from karaoke.ui.console import Console


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    if len(argv) == 4 and argv[1] == updates.FLAG:  # siamo l'exe nuovo: installa e riapre il programma
        return updates.apply(argv[2:])
    # certificati controllati da Windows: su un PC nuovo OpenSSL non trova ancora quello di GitHub
    truststore.inject_into_ssl()
    if sys.platform == "win32":  # senza, la barra di Windows mostra l'icona di Python
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Soprano")
    app = QApplication(argv)
    app.setApplicationName(NAME)
    app.setWindowIcon(make_icon())
    migrate_old_config()
    settings = Settings.load()
    i18n.set_language(settings.language)
    if todo := deps.missing():
        from karaoke.ui.setup_dialog import SetupDialog
        if SetupDialog(todo).exec() != QDialog.Accepted:
            return 0
    deps.activate()
    try:
        player = MpvPlayer()
    except MpvUnavailable as e:
        QMessageBox.critical(None, NAME, str(e))
        return 1
    library = Library(Path(settings.library_dir) if settings.library_dir else default_library_dir())
    library.rescan()  # l'indice si ricostruisce dalle cartelle, anche se la libreria arriva da un altro PC
    console = Console(player, settings, library, config_path=default_config_path())
    console.show()
    if getattr(sys, "frozen", False):  # dai sorgenti si aggiorna con git
        console.use_updater(updates.Updater(updates.app_dir(), console))
        if why := updates.take_failure(updates.app_dir()):
            console.say(i18n.tr("Aggiornamento non riuscito: {}", why))
    if len(argv) > 1:
        console.open_path(argv[1])
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
