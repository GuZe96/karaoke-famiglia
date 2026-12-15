[Italiano](progetto-karaoke.md) | English

# Soprano: project design

11 December 2026

## Goal and principles

Windows app that turns a song (a file, a YouTube link or a track to download) into a karaoke track ready to sing. Home use, for the family. A console to choose tracks and a separate karaoke window.

- Simple: from search to singing in 2 clicks, for tracks already in the library.
- Offline first: what has been prepared works without internet.
- Never blocking: downloads and processing run in the background.
- Correctable: automatic lyrics and timings can be adjusted.

## Environment

- Main PC under the TV, with an NVIDIA GTX 970 (4 GB). The app must also run on other PCs at home.
- Audio from the speakers or from the TV's sound system.
- USB microphone (one at first, structure for up to 4 inputs). A setup with a mixer and handheld microphones is also available.

## Interface

### Console

| Zone | Content |
| --- | --- |
| Top | A single field: search the library or paste a YouTube link |
| Left | Library with filters (artist, genre, language, favourites); drag and drop of files and folders |
| Right | Queue: track, singer name, key; reorderable |
| Bottom | Play, pause, skip, base volume, guide vocal and microphones, reverb, mute microphones, key ±, speed |
| "To download" tab | List of tracks to get |
| Activity panel | Progress of downloads and processing, readable errors |

### Karaoke window

- Opens when you choose the track and is reused for the next ones; full screen on the TV or on a second screen.
- Large text, words coloured in time with the music, next line visible, track progress bar.
- Background: video, image or animation.
- Countdown before the start and during long pauses.
- Between tracks: name of the next singer and the title.
- Space to pause, F11 for full screen, Esc to exit.

## Microphone and audio

- Choice of inputs (up to 4, one channel each) and output, with an audio test at startup.
- For 3 or 4 microphones, a single sound card or a multichannel USB mixer is recommended: separate USB microphones may drift out of sync.
- **USB mode:** the microphone goes into the PC; the app handles volume, reverb, equaliser, level and mute.
- **Mixer mode:** the microphones go to the mixer, and the app sends only the music to the mixer.
- Latency: shared WASAPI as the safe setting; exclusive mode or ASIO to try (they may reserve the device for a single stream).
- Use cables, not Bluetooth; TV in game mode.
- Manual adjustment of the lyrics/audio delay, saved for each PC.
- Against feedback whistles: microphones far from the speakers, gradual volume, output limiter.

## Supported formats

| Format | Priority |
| --- | --- |
| MP4, MKV, WEBM | 1 |
| MP3+CDG (also in ZIP) | 1 |
| MP3, M4A, FLAC, WAV + LRC | 1 |
| TXT UltraStar | 2 |
| ASS | 2 |
| KAR, MID (with SoundFont) | 3 |

## Song list and downloads

- Add a title, an artist or a link; import of CSV or TXT lists.
- For each title, the results are shown (name, duration, channel or site) and you choose the right one.
- "Download selected" queues everything, one track at a time, with pause, cancel and retry.
- Statuses: to download, in progress, ready, error. Duplicates are flagged.
- Initial Christmas list, editable.

### Karaoke backing track sites

The app searches for the title on the listed sites and opens the results in an internal browser (Qt WebEngine). The user logs in or buys on the site and uses the site's download button; the app intercepts the file and imports it into the library (extracting ZIP files as needed).

| Preset site | What it offers |
| --- | --- |
| Karaoke Version (https://www.karaoke-version.com) | MP3+CDG and MP4 backing tracks, paid |
| SongService (https://www.songservice.it) | MIDI and MP3 backing tracks with lyrics, by M-Live |

- "Add site": name, address, and search address with `{titolo}`.
- Automatic search uses only the sites in the list; the app does not add any on its own.
- The app does not save passwords; it accepts only files in the supported formats, never executables.

### YouTube links

yt-dlp + FFmpeg + Deno (a JavaScript engine required for YouTube), included in the installation, with an "Update downloader" button. YouTube's terms prohibit unauthorised downloads: use only content for which you have the rights or permission.

## Import and conversion to karaoke

Files and folders already present are imported without modifying the originals. Files that are already karaoke skip the processing.

| Step | What you see |
| --- | --- |
| 1. Download or copy | Percentage and estimated time |
| 2. Vocal separation (base + guide vocal) | Progress bar |
| 3. Lyrics search (LRCLIB or manual) | Lyrics preview |
| 4. Word-by-word syncing | Progress |
| 5. Check | Preview, timing correction, "Ready" |

The conversion happens directly on the PC with the GTX 970. It runs in the background with priority given to playback; if the audio stutters, the queue is paused during singing.

## Architecture

Python + PySide6.

| Task | Tool |
| --- | --- |
| Interface and internal browser | PySide6 (Qt, Qt WebEngine) |
| Playback, key, speed | mpv (libmpv) with rubberband |
| Downloads | yt-dlp, Deno, FFmpeg |
| Synced lyrics | LRCLIB (https://lrclib.net) |
| Vocal removal | audio-separator (Roformer, MDX, Demucs) |
| Word-by-word timings | WhisperX |
| Microphone and effects | sounddevice (PortAudio) + pedalboard |
| Library and queue | SQLite |
| Distribution | PyInstaller (portable folder, no installation) |

Modules: `ui`, `player`, `audio`, `library`, `importer`, `sites`, `lyrics`, `separation`, `jobs`.

Each ready track is a folder with the base, the guide vocal, the timed lyrics (JSON), the background and the data.

### GTX 970 (Maxwell, 4 GB)

- PyTorch no later than 2.14, CUDA 12.6 build (later versions do not support Maxwell).
- WhisperX with `compute_type="int8"` and a small or medium model, to be tested.
- Only one model in memory at a time; fallback to CPU if the card fails.

### Other PCs

A single portable version (no installer), with the hardware detected at first start.

| PC | AI processing |
| --- | --- |
| Recent NVIDIA (e.g. RTX 50) | Package with recent CUDA |
| Older NVIDIA (e.g. GTX 970) | CUDA 12.6 package |
| AMD, Intel or no dedicated GPU | CPU, slower |

Portable library (copy via USB or home network; the index is rebuilt on each PC). Audio, screen and delay settings are kept separately for each PC.

## Features

First version: microphone with volume and reverb, key and speed, queue with singer names, editable guide vocal, lyrics and timing editor, uniform volume, Christmas setlist and themed backgrounds.

Later: duets, scoring, song requests from the phone via QR code, history and setlists, recording, Italian/English and dark theme.

## Risks

- Tracks and lyrics are protected: family use only, no distribution.
- Missing or wrong lyrics: manual import of LRC files and the editor.
- WhisperX was designed for speech: timings on singing must be checked.
- Vocal removal may leave residue: keep the original.
- Sites change: search and download must be verified, and the `sites` module must handle errors.

## Development plan

Each phase must work before moving on to the next one.

1. Console, karaoke window, MP4 and LRC with lyrics progress, audio in both modes (USB and mixer).
2. Library, queue, MP3+CDG, import of files and folders.
3. "To download" list, karaoke backing track sites and download from links.
4. Vocal removal, lyrics search, syncing (test on the GTX 970 with one song right away).
5. Timing editor, key, speed, portable version for all PCs.
6. Extras: duets, scoring, phone.

The basic version includes phases 1-4.

## To clarify

- Does the mixer have a USB output, or only analogue outputs?

## Instructions for Claude Code

First propose the folder structure and the phase 1 plan, without writing code. After approval, implement only phase 1, with tests, and explain how to start it. Check the current versions of the libraries before pinning them.
