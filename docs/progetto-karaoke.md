Italiano | [English](project-design.md)

# Soprano: progettazione

11 dicembre 2026

## Obiettivo e principi

App per Windows che trasforma una canzone (file, link YouTube o brano da scaricare) in un karaoke pronto da cantare. Uso domestico, in famiglia. Console per scegliere i brani e finestra karaoke separata.

- Semplice: dalla ricerca al canto in 2 clic, per i brani già in libreria.
- Prima offline: ciò che è stato preparato funziona senza internet.
- Mai bloccante: download ed elaborazione in background.
- Correggibile: testo e tempi automatici si possono ritoccare.

## Ambiente

- PC principale sotto la TV, con NVIDIA GTX 970 (4 GB). L'app deve girare anche su altri PC di casa.
- Audio dalle casse o dall'impianto della TV.
- Microfono USB (uno all'inizio, struttura fino a 4 ingressi). Disponibile anche un impianto con mixer e microfoni a gelato.

## Interfaccia

### Console

| Zona | Contenuto |
| --- | --- |
| In alto | Un solo campo: cerca in libreria oppure incolla un link YouTube |
| Sinistra | Libreria con filtri (artista, genere, lingua, preferiti); trascinamento di file e cartelle |
| Destra | Coda: brano, nome del cantante, tonalità; riordinabile |
| In basso | Play, pausa, salta, volume base, voce guida e microfoni, riverbero, muto microfoni, tonalità ±, velocità |
| Scheda "Da scaricare" | Lista dei brani da procurare |
| Pannello attività | Avanzamento di download ed elaborazioni, errori leggibili |

### Finestra karaoke

- Si apre quando si sceglie il brano e si riusa per i successivi; schermo intero sulla TV o secondo schermo.
- Testo grande, parole colorate a tempo, riga successiva visibile, barra di avanzamento del brano.
- Sfondo video, immagine o animazione.
- Conto alla rovescia prima dell'attacco e nelle pause lunghe.
- Tra un brano e l'altro: nome del prossimo cantante e titolo.
- Spazio pausa, F11 schermo intero, Esc esce.

## Microfono e audio

- Scelta di ingressi (fino a 4, un canale ciascuno) e uscita, con prova audio all'avvio.
- Per 3 o 4 microfoni è consigliata un'unica scheda audio o un mixer USB multicanale: più microfoni USB separati possono andare fuori sincrono.
- **Modo USB:** il microfono entra nel PC; l'app gestisce volume, riverbero, equalizzatore, livello e muto.
- **Modo mixer:** i microfoni vanno al mixer e l'app manda al mixer solo la musica.
- Latenza: WASAPI condiviso come impostazione sicura; modalità esclusiva o ASIO da provare (possono riservare il dispositivo a un solo flusso).
- Cavi e non Bluetooth; TV in modalità gioco.
- Regolazione manuale del ritardo testo/audio, salvata per ogni PC.
- Contro i fischi: microfoni lontani dalle casse, volume graduale, limitatore in uscita.

## Formati supportati

| Formato | Priorità |
| --- | --- |
| MP4, MKV, WEBM | 1 |
| MP3+CDG (anche in ZIP) | 1 |
| MP3, M4A, FLAC, WAV + LRC | 1 |
| TXT UltraStar | 2 |
| ASS | 2 |
| KAR, MID (con SoundFont) | 3 |

## Lista canzoni e download

- Si aggiunge un titolo, un artista o un link; importazione di liste CSV o TXT.
- Per ogni titolo si mostrano i risultati (nome, durata, canale o sito) e si sceglie quello giusto.
- "Scarica selezionati" mette tutto in coda, un brano alla volta, con pausa, annulla e riprova.
- Stati: da scaricare, in corso, pronto, errore. Segnalazione dei doppioni.
- Lista di Natale iniziale, modificabile.

### Siti di basi karaoke

L'app cerca il titolo sui siti in elenco e apre i risultati in un browser interno (Qt WebEngine). L'utente accede o acquista sul sito e usa il pulsante di download del sito; l'app intercetta il file e lo importa in libreria (con estrazione degli ZIP).

| Sito preimpostato | Cosa offre |
| --- | --- |
| Karaoke Version (https://www.karaoke-version.com) | Basi MP3+CDG e MP4, a pagamento |
| SongService (https://www.songservice.it) | Basi MIDI e MP3 con testo, di M-Live |

- "Aggiungi sito": nome, indirizzo e indirizzo di ricerca con `{titolo}`.
- La ricerca automatica usa solo i siti in elenco; l'app non ne aggiunge da sola.
- L'app non salva password; accetta solo file nei formati supportati, mai eseguibili.

### Link YouTube

yt-dlp + FFmpeg + Deno (motore JavaScript richiesto per YouTube), inclusi nell'installazione, con pulsante "Aggiorna downloader". I termini di YouTube vietano i download non autorizzati: usare solo contenuti per cui si ha il diritto o il permesso.

## Importazione e trasformazione in karaoke

File e cartelle già presenti si importano senza modificare gli originali. I file già karaoke saltano l'elaborazione.

| Passo | Cosa si vede |
| --- | --- |
| 1. Download o copia | Percentuale e tempo stimato |
| 2. Separazione voce (base + voce guida) | Barra di avanzamento |
| 3. Ricerca testo (LRCLIB o manuale) | Anteprima del testo |
| 4. Sincronizzazione parola per parola | Avanzamento |
| 5. Controllo | Anteprima, correzione tempi, "Pronto" |

La trasformazione avviene direttamente sul PC con la GTX 970. Va in background con priorità alla riproduzione; se l'audio scatta, la coda si mette in pausa durante il canto.

## Architettura

Python + PySide6.

| Compito | Strumento |
| --- | --- |
| Interfaccia e browser interno | PySide6 (Qt, Qt WebEngine) |
| Riproduzione, tonalità, velocità | mpv (libmpv) con rubberband |
| Download | yt-dlp, Deno, FFmpeg |
| Testi sincronizzati | LRCLIB (https://lrclib.net) |
| Rimozione voce | audio-separator (Roformer, MDX, Demucs) |
| Tempi parola per parola | WhisperX |
| Microfono ed effetti | sounddevice (PortAudio) + pedalboard |
| Libreria e coda | SQLite |
| Distribuzione | PyInstaller (cartella portable, senza installazione) |

Moduli: `ui`, `player`, `audio`, `library`, `importer`, `sites`, `lyrics`, `separation`, `jobs`.

Ogni brano pronto è una cartella con base, voce guida, testo con tempi (JSON), sfondo e dati.

### GTX 970 (Maxwell, 4 GB)

- PyTorch non oltre la 2.14, build CUDA 12.6 (le successive non supportano Maxwell).
- WhisperX con `compute_type="int8"` e modello piccolo o medio, da provare.
- Un solo modello alla volta in memoria; ripiego su CPU se la scheda fallisce.

### Altri PC

Una versione portable unica (nessun installer), con l'hardware rilevato al primo avvio.

| PC | Elaborazione AI |
| --- | --- |
| NVIDIA recente (es. RTX 50) | Pacchetto con CUDA recente |
| NVIDIA vecchia (es. GTX 970) | Pacchetto CUDA 12.6 |
| AMD, Intel o senza GPU dedicata | CPU, più lenta |

Libreria portatile (copia via USB o rete di casa, indice ricostruito su ogni PC). Impostazioni audio, schermo e ritardo separate per PC.

## Funzioni

Prima versione: microfono con volume e riverbero, tonalità e velocità, coda con nomi, voce guida regolabile, editor di testo e tempi, volume uniforme, scaletta di Natale e sfondi a tema.

Dopo: duetti, punteggio, richieste dal telefono con QR code, cronologia e scalette, registrazione, italiano/inglese e tema scuro.

## Rischi

- Brani e testi sono protetti: uso in famiglia, nessuna distribuzione.
- Testi mancanti o errati: importazione manuale di LRC ed editor.
- WhisperX è nato per il parlato: i tempi sul canto vanno controllati.
- La rimozione della voce può lasciare residui: conservare l'originale.
- I siti cambiano: ricerca e download vanno verificati e il modulo `sites` deve gestire gli errori.

## Piano di sviluppo

Ogni fase deve funzionare prima di passare alla successiva.

1. Console, finestra karaoke, MP4 e LRC con avanzamento del testo, audio nei due modi (USB e mixer).
2. Libreria, coda, MP3+CDG, importazione di file e cartelle.
3. Lista "Da scaricare", siti di basi karaoke e download da link.
4. Rimozione voce, ricerca testo, sincronizzazione (fare subito una prova sulla GTX 970 con una canzone).
5. Editor dei tempi, tonalità, velocità, versione portable per tutti i PC.
6. Extra: duetti, punteggio, telefono.

La versione base comprende le fasi 1-4.

## Da chiarire

- Il mixer ha un'uscita USB o solo uscite analogiche?

## Istruzioni per Claude Code

Prima proponi la struttura delle cartelle e il piano della fase 1, senza scrivere codice. Dopo l'approvazione realizza solo la fase 1, con test, e spiega come avviarla. Verifica le versioni attuali delle librerie prima di fissarle.
