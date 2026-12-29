"""Página de conexión, vuelta de OAuth y aviso de privacidad."""
import logging
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from .http import ErrorHTTP

CSS = """body{font:17px/1.55 system-ui,sans-serif;max-width:36rem;margin:12vh auto;padding:0 1.25rem;
color:#17202a;background:#f7f8fa}h1{font-size:1.7rem;line-height:1.2}a{color:#0b5cad}
.b{display:inline-block;background:#0b5cad;color:#fff;padding:.8rem 1.3rem;border-radius:.5rem;
text-decoration:none;font-weight:600}small{color:#55606b}
@media(prefers-color-scheme:dark){body{background:#12161b;color:#e8ebee}a{color:#7db8f5}
.b{color:#fff}small{color:#a3adb8}}"""


def pagina(titulo, cuerpo):
    return (f'<!doctype html><html lang="en"><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{titulo} · CompetitiveFriends</title><style>{CSS}</style><h1>{titulo}</h1>{cuerpo}"
            f"<p><small>CompetitiveFriends is an independent add-on. It is not operated or endorsed "
            f'by Hevy. <a href="/privacy">Privacy</a></small></p></html>')


def privacidad(contacto):
    c = escape(contacto)
    return pagina("Privacy", f"""
<p><b>Controller:</b> {c}</p>
<p><b>Purpose:</b> to calculate your current form score and, if you agree in a group, post it there.
The legal basis is your consent.</p>
<p><b>What is read from Hevy:</b> your workouts and your exercise list. The bot cannot change anything.</p>
<p><b>What is stored:</b> your Telegram ID and name, your Hevy ID and username, the access tokens
(encrypted), your goal and the groups you have joined. Workouts are not stored: they are read, the
score is calculated, and the result stays in memory for about 10 minutes.</p>
<p><b>Who sees it:</b> in a private chat, only you. In a group you join, its members see your name,
score, % improvement and training days. Messages go through Telegram.</p>
<p><b>How long:</b> until you use /disconnect or revoke access. If you revoke it in Hevy, the bot
deletes your data the next time it tries to read it. Messages already posted stay in the chat.</p>
<p><b>Your rights:</b> access, rectification, erasure, portability, restriction and objection, by
writing to {c}. You can also complain to the Spanish Data Protection Agency (AEPD).</p>
<p>Your data is not used for advertising or to train AI models, and it is never sold.</p>""")


def servidor(cfg, db, hevy, al_conectar):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass          # la URL de vuelta lleva el código de acceso: no se registra

        def responder(self, codigo, html):
            b = html.encode()
            self.send_response(codigo)
            for k, v in {"Content-Type": "text/html; charset=utf-8", "Content-Length": str(len(b)),
                         "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                         "X-Frame-Options": "DENY",
                         "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
                         }.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            u = urlsplit(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            malo = pagina("This link has expired",
                          "<p>Links last 15 minutes. Get a new one with /connect in Telegram.</p>")
            if u.path == "/":
                self.responder(200, pagina("CompetitiveFriends", "<p>A weekly current form "
                    "leaderboard for Telegram groups. The winner isn't whoever lifts the most, but "
                    "whoever improves the most on their own numbers and sticks to their goal.</p>"))
            elif u.path == "/privacy":
                self.responder(200, privacidad(cfg["CONTACTO"]))
            elif u.path == "/connect":
                e = db.ver_estado(q.get("e", ""))
                if not e:
                    return self.responder(400, malo)
                self.responder(200, pagina("Connect your Hevy account", f"""
<p>You are about to link your Hevy account to the Telegram account of <b>{escape(e['nombre'])}</b>.
If that isn't you, close this page.</p>
<p>The bot will be able to <b>read</b> your workouts and exercises to calculate your score. It cannot
change anything. Only you will see the result, unless you later agree to join a group.</p>
<p><a class="b" href="{escape(hevy.url_permiso(e['estado']))}">Continue to Hevy</a></p>"""))
            elif u.path == "/oauth/callback":
                e = db.gastar_estado(q.get("state", ""))
                if not e:
                    return self.responder(400, malo)
                if "code" not in q:
                    return self.responder(200, pagina("Not connected",
                        "<p>You declined access. Nothing from Hevy has been saved.</p>"))
                try:
                    t = hevy.canjear(q["code"])
                    hevy.cache.pop(e["tg"], None)
                    db.conectar(e["tg"], e["nombre"], t)
                except (ErrorHTTP, KeyError) as err:
                    logging.warning("Connection failed: %s", err)
                    return self.responder(502, pagina("Hevy did not respond properly",
                        "<p>Try again with /connect in Telegram.</p>"))
                self.responder(200, pagina("Connected", "<p>You can go back to Telegram now.</p>"))
                al_conectar(e["tg"])
            else:
                self.responder(404, pagina("Not found", "<p>That page does not exist.</p>"))

    return ThreadingHTTPServer((cfg["HOST"], int(cfg["PORT"])), H)
