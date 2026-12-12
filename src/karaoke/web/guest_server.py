"""Coda da cellulare: una piccola pagina web sul Wi-Fi di casa. Gli ospiti cercano un brano e lo mettono in coda.

Sicurezza: si accende solo quando l'utente lo chiede; l'indirizzo contiene un codice casuale (nel QR) senza il quale
non si legge né si scrive nulla; si può solo cercare in libreria e aggiungere in coda (mai cancellare o riprodurre);
nomi e richieste hanno limiti di lunghezza e frequenza.
"""
from __future__ import annotations

import json
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from PySide6.QtCore import QObject, Signal

from karaoke.library.db import Library

MAX_QUEUE = 100
MAX_BODY = 2048
MIN_SECONDS_BETWEEN_ADDS = 2.0
BASE_PORT = 8765

PAGE = """<!doctype html><html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Karaoke: metti un brano in coda</title>
<style>
*{box-sizing:border-box}body{margin:0;font-family:system-ui,sans-serif;background:#12142b;color:#eceefc}
header{padding:16px;font-size:20px;font-weight:700;color:#ffd23f;position:sticky;top:0;background:#12142b}
main{padding:0 14px 90px}input{width:100%;padding:14px;border-radius:12px;border:1px solid #2a2f5c;background:#1b1e3d;
color:#eceefc;font-size:17px;margin-bottom:10px}
.song{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:12px;margin:8px 0;
background:#1b1e3d;border-radius:12px}.t{font-weight:600}.a{font-size:13px;color:#9aa3d1}
button{background:#ffd23f;color:#1a1530;border:0;border-radius:10px;padding:10px 14px;font-weight:700;font-size:15px}
#msg{position:fixed;left:0;right:0;bottom:0;padding:16px;background:#2a2f5c;text-align:center;display:none}
h2{font-size:15px;color:#9aa3d1;margin:22px 0 6px}.q{padding:6px 0;color:#cfd4f5}
</style></head><body>
<header>Karaoke in famiglia</header><main>
<input id="name" placeholder="Il tuo nome" maxlength="30" autocomplete="off">
<input id="q" placeholder="Cerca un brano o un artista…" autocomplete="off">
<div id="list"></div><h2>In coda adesso</h2><div id="queue"></div></main><div id="msg"></div>
<script>
const k=new URLSearchParams(location.search).get('k')||'';
const $=id=>document.getElementById(id);
$('name').value=localStorage.getItem('name')||'';
function say(t){const m=$('msg');m.textContent=t;m.style.display='block';setTimeout(()=>m.style.display='none',3000)}
async function api(path,opt){const r=await fetch(path+(path.includes('?')?'&':'?')+'k='+encodeURIComponent(k),opt);
 if(!r.ok)throw new Error((await r.json().catch(()=>({}))).error||'Errore');return r.json()}
function row(parent,cls){const d=document.createElement('div');d.className=cls;parent.appendChild(d);return d}
async function search(){try{const d=await api('/api/songs?q='+encodeURIComponent($('q').value));
 const l=$('list');l.textContent='';
 for(const s of d.songs){const r=row(l,'song'),b=row(r,'');
  row(b,'t').textContent=s.title;row(b,'a').textContent=s.artist;
  const btn=document.createElement('button');btn.textContent='Canta';
  btn.onclick=async()=>{const n=$('name').value.trim();if(!n){say('Scrivi prima il tuo nome');return}
   localStorage.setItem('name',n);
   try{await api('/api/queue',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({song_id:s.id,singer:n})});
    say('Aggiunto in coda!');queue()}catch(e){say(e.message)}};
  r.appendChild(btn)}}catch(e){say(e.message)}}
async function queue(){try{const d=await api('/api/queue');const l=$('queue');l.textContent='';
 if(d.now){row(l,'q').textContent='Ora: '+d.now}
 d.queue.forEach((x,i)=>{row(l,'q').textContent=(i+1)+'. '+(x.singer||'—')+': '+x.title})}catch(e){}}
let t;$('q').oninput=()=>{clearTimeout(t);t=setTimeout(search,250)};
search();queue();setInterval(queue,5000);
</script></body></html>"""


def lan_ip() -> str:
    """Indirizzo del PC sulla rete di casa (senza inviare nulla)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def clean_name(name: str) -> str:
    return "".join(c for c in str(name) if c.isprintable()).strip()[:30]


class GuestServer(QObject):
    queue_changed = Signal(str)  # testo per il pannello attività

    def __init__(self, library: Library, host: str = "0.0.0.0", port: int = BASE_PORT):
        super().__init__()
        self.library, self.host, self.port = library, host, port
        self.token = ""
        self.now_text = ""
        self._httpd: ThreadingHTTPServer | None = None
        self._last_add: dict[str, float] = {}
        self._lock = threading.Lock()

    @property
    def running(self) -> bool:
        return self._httpd is not None

    def url(self, ip: str | None = None) -> str:
        return f"http://{ip or lan_ip()}:{self.port}/?k={self.token}"

    def start(self) -> str:
        if self._httpd:
            return self.url()
        self.token = secrets.token_urlsafe(8)
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):  # niente rumore sulla console
                pass

            def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8") -> None:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Security-Policy",
                                 "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                                 "connect-src 'self'")
                self.end_headers()
                self.wfile.write(body)

            def _json(self, code: int, obj) -> None:
                self._send(code, json.dumps(obj, ensure_ascii=False).encode())

            def _auth(self, qs) -> bool:
                k = (qs.get("k") or [""])[0]
                if not secrets.compare_digest(k.encode(), owner.token.encode()):
                    self._json(403, {"error": "Codice non valido: rileggi il QR."})
                    return False
                return True

            def do_GET(self):
                u = urlparse(self.path)
                qs = parse_qs(u.query)
                if not self._auth(qs):
                    return
                if u.path == "/":
                    self._send(200, PAGE.encode(), "text/html; charset=utf-8")
                elif u.path == "/api/songs":
                    q = (qs.get("q") or [""])[0][:60]
                    songs = owner.library.search(q)[:60]
                    self._json(200, {"songs": [{"id": s.id, "title": s.title, "artist": s.artist} for s in songs]})
                elif u.path == "/api/queue":
                    items = owner.library.queue_list()[:50]
                    self._json(200, {"now": owner.now_text,
                                     "queue": [{"singer": q.singer, "title": q.song.label} for q in items]})
                else:
                    self._json(404, {"error": "Non trovato"})

            def do_POST(self):
                u = urlparse(self.path)
                if not self._auth(parse_qs(u.query)):
                    return
                if u.path != "/api/queue":
                    return self._json(404, {"error": "Non trovato"})
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    if n <= 0 or n > MAX_BODY:
                        raise ValueError
                    data = json.loads(self.rfile.read(n))
                    song_id = int(data["song_id"])
                except (ValueError, KeyError, TypeError):
                    return self._json(400, {"error": "Richiesta non valida"})
                ip = self.client_address[0]
                with owner._lock:
                    now = time.monotonic()
                    if now - owner._last_add.get(ip, -99) < MIN_SECONDS_BETWEEN_ADDS:
                        return self._json(429, {"error": "Piano, un brano alla volta!"})
                    if len(owner.library.queue_list()) >= MAX_QUEUE:
                        return self._json(409, {"error": "La coda è piena."})
                    song = owner.library.get(song_id)
                    if song is None:
                        return self._json(404, {"error": "Brano non trovato"})
                    singer = clean_name(data.get("singer", ""))
                    owner.library.queue_add(song_id, singer)
                    owner._last_add[ip] = now
                owner.queue_changed.emit(f"Dal cellulare: {singer or '—'} ha messo in coda {song.label}")
                self._json(200, {"ok": True})

        last = None
        for port in range(self.port, self.port + 10):
            try:
                self._httpd = ThreadingHTTPServer((self.host, port), Handler)
                self.port = port
                break
            except OSError as e:
                last = e
        if self._httpd is None:
            raise OSError(f"Nessuna porta libera ({last})")
        self._httpd.daemon_threads = True
        threading.Thread(target=self._httpd.serve_forever, name="guest-server", daemon=True).start()
        return self.url()

    def stop(self) -> None:
        if self._httpd:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
