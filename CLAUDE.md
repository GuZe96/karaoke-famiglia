# Soprano (karaoke per Windows, Python 3.12 + PySide6)

Fino alla 1.0.0 si chiamava «Karaoke in famiglia»; il pacchetto Python si chiama ancora `karaoke`.

- Specifica originale: `docs/progetto-karaoke.md`. Cronaca, misure e scelte superate: `docs/storia-sviluppo.md` (leggerla solo se serve il perché di una scelta).
- **Questo file resta corto**: solo comandi, regole e decisioni valide oggi. La cronaca del lavoro va in `docs/storia-sviluppo.md`.

## Comandi

```powershell
.\.venv\Scripts\python -m karaoke [file]      # avvio
.\.venv\Scripts\python -m pytest              # test
.\.venv\Scripts\python tools\make_samples.py  # brani di prova in samples\ (serve FFmpeg)
```

## Regole

- **Non aprire i dispositivi audio del PC nelle prove** senza chiedere all'utente: una prova sul cavo virtuale VB-CABLE gli ha fatto
  arrivare un suono fortissimo (il cavo era sia ingresso sia uscita: un anello). Usare simulazioni.
- **Non reintrodurre la separazione base/voce** senza chiedere: la base risultava rovinata. Anche isolare la voce solo per l'analisi va chiesto.
- Testi dell'interfaccia in italiano dentro `tr(...)`, inglese in `i18n.py: EN`: ogni testo nuovo va aggiunto lì (`tests/test_i18n.py` lo controlla).
- Niente emoji nella grafica: le icone sono disegnate in `ui/icons.py`. L'utente ha rifiutato lo stile «app scura con riquadri arrotondati».
- L'app non si blocca mai: download ed elaborazioni in un thread, errori leggibili che non fermano la coda.
- Importazione: si **copia** (originali intatti), mai eseguibili, ZIP senza percorsi pericolosi. La rimozione cancella solo cartelle dentro la libreria.
- Versioni delle dipendenze fissate in `pyproject.toml`. Ricostruire l'exe solo su richiesta.

## Dove sta cosa (`src/karaoke/`)

- `library/db.py`: SQLite in `<libreria>/karaoke.db`, brani in `songs/<Artista - Titolo>/`, percorsi relativi; `rescan()` ricostruisce l'indice dai
  `meta.json`. Stessa base dati per coda (si svuota man mano, niente cronologia) e `wishlist`, che è la coda interna dei download.
- `importer/importer.py`: file, cartelle, ZIP; abbina `.lrc`/`.cdg` con lo stesso nome. Doppione = stesso artista+titolo normalizzati.
- `player/`: mpv e decoder CD+G. `ui/console.py` è la finestra principale, `ui/karaoke_window.py` quella del testo, `ui/party_window.py` il modo serata.
- `downloads/` + `jobs/download_manager.py`: YouTube (video fino a 1080p o MP3), un brano alla volta. `sites/` + `ui/site_browser.py`: siti di basi in
  un browser interno senza profilo su disco (nessuna password o cookie salvati).
- `web/guest_server.py`: coda da cellulare; server acceso solo a richiesta, codice casuale obbligatorio, gli ospiti possono solo cercare e aggiungere.
- `library/covers.py`: copertine da iTunes e Deezer, `cover.jpg` nella cartella del brano.
- `updates.py` (solo exe): guarda l'ultima release all'avvio e ogni 5 minuti, serve l'asset `Soprano-portable.zip`; mai il riavvio mentre qualcuno canta.
- `deps.py`, `deps.json`: libmpv, FFmpeg e Deno non sono nell'exe, si scaricano dalla release `librerie-1` (deve restare pre-release). Si preparano con
  `tools\make_deps.py`.

## Cose da sapere

- **Impostazioni**: `%APPDATA%\Soprano`; libreria `~/Karaoke`. Con `portable.txt` accanto all'exe stanno entrambe in `dati\`.
- **mpv**: le proprietà si leggono con `getattr(mpv, "time_pos")`, non `mpv["time-pos"]`. Parte con `load_scripts=no`, `ytdl=no`, `sub_auto=no`. Chiudere
  la finestra karaoke deve solo nasconderla: distruggerla uccide mpv (`MpvPlayer._ensure` lo ricrea).
- **Testo**: due righe a schermo che cambiano insieme. `.lrc` a parole, con sillabe `<t>al<t>tri`; prefissi `M:`/`F:`/`D:` (o `v1:`/`v2:`/`v3:`) per i duetti.
  Il ritardo testo (ms, anche negativo) si applica al tempo del lettore, anche per il CDG.
- **Tempi parola per parola** (`lyrics/aligner.py`, `word_timing.py`, `ctc.py`): modello ONNX da 197 MB scaricato al primo uso, solo processore. Parte da
  solo quando si salva un testo con i tempi di riga. Una riga cambia solo se riconosciuta bene (`MIN_SCORE`), un brano solo se lo è almeno 1 riga su 4
  (`MIN_GOOD`); altrimenti prova gli altri testi di LRCLIB e il riaggancio (`relocate`). Su alcuni brani (metal, k-pop) restano i tempi di riga.
- **Testi senza tempi**: WhisperX, facoltativo (`tools\install_ai.py`) ed escluso dall'exe. Con i ritornelli ripetuti sbaglia: i tempi vanno controllati.
- **Microfoni** (`audio/mic_engine.py`): modo USB (WASAPI condiviso) o mixer (solo musica). Fino a 4 in `Settings.mics`; il primo apparecchio che si apre
  lavora nel flusso dell'uscita, gli altri passano da `DriftBuffer`. Se uno si scollega si prosegue con gli altri; per riaverlo si riavvia l'app.
  `mic_input_device` serve solo a convertire le impostazioni fino alla 1.2.2. L'anti-ritorno spegne i fischi, non è un cancellatore d'eco.
- **Grafiche**: juke-box (4 colori, predefinito), Musicassette, Televideo, Manifesti, Librone; si cambiano dal vivo (`Console.show_looks`), salvate in
  `theme`. Colori e caratteri in `theme.THEMES`, QSS proprio in `theme.EXTRA`, disegni in `ui/looks.py`. VT323 (`fonts/`) è copiato anche dallo spec.
- **Codice brano** (`delegates.song_code`, dall'id): scritto nella ricerca + Invio mette in coda.
- **Test**: `faulthandler` è spento apposta (eccezioni interne di libmpv, innocue).
- Nel PC sotto la TV c'è una GTX 970 (CUDA 12.6); su quello di sviluppo una RTX 5070 Ti.

## Non ancora provato dal vero

Più microfoni insieme, anti-ritorno, coda da cellulare con un telefono, CDG commerciali, accesso e download dai siti di basi, GTX 970 e PC senza GPU.

## Pubblicare una versione

Alzare `__version__` in `src/karaoke/__init__.py`, `installer\build.ps1`, release `vX.Y.Z` con `release\Soprano-portable.zip`.
Licenza GPL-3.0-or-later, obbligata da pedalboard. README in inglese (`README.md`) e italiano (`README.it.md`): vanno aggiornati entrambi.

## Ripartire da un clone (PC nuovo)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]" PyInstaller==6.22.3
```

- `vendor\libmpv-2.dll` non è in git: pacchetto `mpv-dev-x86_64` da github.com/zhongfly/mpv-winbuild/releases (o da `dati\bin\` di una portable).
- FFmpeg (`ffmpeg`, `ffprobe`) nel PATH: `winget install Gyan.FFmpeg`. Motore AI facoltativo: `.\.venv\Scripts\python tools\install_ai.py`.
- Brani, impostazioni e la portable (`release\`) non sono in git.
