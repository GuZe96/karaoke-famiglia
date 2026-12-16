# Nuove grafiche cambiabili dal vivo

**Perché:** l'utente vuole poter cambiare l'aspetto di Soprano dentro l'app, scegliendo fra idee diverse e non solo fra colori.

**Cosa si vede**
- Pulsante «Grafica» in alto: menu con miniature. Un clic cambia subito console, finestra karaoke, modo serata e dialoghi; il brano non si ferma. La scelta resta salvata.
- Juke-box (grafica iniziale, quattro colori), Musicassette, Televideo, Manifesti, Librone. Bozzetti approvati: `docs/bozzetti/grafiche-nuove.html`.
- Pulsanti e funzioni restano dove sono. Unica aggiunta: le linguette per lettera del Librone.

**Come:** una grafica è una voce di `THEMES` (colori, caratteri) più le funzioni di disegno in `ui/looks.py`; l'impostazione resta `theme`, quindi le configurazioni salvate valgono ancora.

**Alternative scartate:** finestre separate per ogni grafica (ogni funzione andrebbe rifatta cinque volte); solo fogli di stile Qt (cambierebbero i colori, non l'oggetto disegnato).

**Fuori:** cambio automatico a ogni brano, grafiche create dall'utente.

**Deciso dall'utente (16/12/2026):** tutte e quattro. Il carattere VT323 (licenza OFL) è incluso nell'app per il Televideo.
