import json
import re
import sys
import tempfile
import threading
import unittest
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).parents[1]))
from cryptography.fernet import Fernet
from competitivefriends import demo, puntuacion as P, textos
from competitivefriends.bot import Bot
from competitivefriends.db import DB
from competitivefriends.hevy import Desconectado, Hevy
from competitivefriends.web import servidor

AHORA = datetime.now(timezone.utc)


def calc(e, tipos=demo.TIPOS):
    return P.calcular(e, tipos, AHORA)


class Puntuacion(unittest.TestCase):
    def test_epley(self):
        self.assertAlmostEqual(P.rm1(70, 8), 88.667, 2)
        self.assertEqual(P.rm1(100, 1), 100)

    def test_no_depende_de_los_kilos(self):
        a, b = (calc(demo.entrenos(AHORA, k, .02, 3)) for k in (30, 120))
        self.assertEqual(a.puntos, b.puntos)
        self.assertAlmostEqual(a.mejora, .02)
        self.assertEqual(a.puntos, 70)

    def test_escala(self):
        for mejora, puntos in ((0, 50), (.05, 100), (.09, 100), (-.05, 0), (-.09, 0)):
            self.assertEqual(calc(demo.entrenos(AHORA, 50, mejora, 3)).puntos, puntos)

    def test_empate_solo_con_la_misma_mejora(self):
        a, b = (calc(demo.entrenos(AHORA, 50, m, 3)) for m in (.06, .09))
        t = textos.ranking([("a", a), ("b", b)])
        self.assertLess(t.index("🥇 <b>b"), t.index("🥈 <b>a"))

    def test_sin_historial(self):
        self.assertIsNone(calc([]).puntos)
        self.assertIsNone(calc(demo.entrenos(AHORA, 50, 0, 3), tipos={}).puntos)

    def test_ignora_calentamiento_altas_reps_y_nulos(self):
        s = [{"type": "warmup", "weight_kg": 500, "reps": 5}, {"type": "normal", "weight_kg": 500, "reps": 20},
             {"type": "normal", "weight_kg": None, "reps": 5}, {"type": "normal", "weight_kg": 60, "reps": 5}]
        self.assertEqual(P._mejor_rm({"sets": s}), 70)

    def test_error_de_dedo_acotado(self):
        self.assertLessEqual(calc(demo.entrenos(AHORA, 50, 9, 3)).mejora, P.RECORTE)

    def test_cambio_de_maquina_no_cuenta(self):
        e = demo.entrenos(AHORA, 50, .02, 3)
        for w in e:
            if P.fecha(w["start_time"]) > AHORA - timedelta(P.DIAS_ACTUAL):
                w["exercises"][2]["sets"][0]["weight_kg"] *= .6     # otra polea
        f = calc(e, tipos={**demo.TIPOS, "remo": ("weight_reps", "machine")})
        self.assertAlmostEqual(f.mejora, .02)
        self.assertEqual([x[0] for x in f.detalle if not x[2]], ["Barbell Row"])
        self.assertIn("Left out: 1 machine or cable exercise that", textos.personal(f))

    def test_lo_que_no_se_compara_no_sale(self):
        e = demo.entrenos(AHORA, 50, .02, 3)
        e[0]["exercises"] += [
            {"exercise_template_id": "p", "title": "Plank", "sets": []},
            {"exercise_template_id": "n", "title": "New lift", "sets": [{"type": "normal", "weight_kg": 9, "reps": 5}]}]
        t = textos.personal(calc(e, tipos={**demo.TIPOS, "n": ("weight_reps", "machine")}))
        self.assertIn("Squat", t)
        self.assertNotIn("Plank", t)
        self.assertNotIn("New lift", t)
        self.assertNotIn("Left out", t)

    def test_nombre_escapado_y_empate(self):
        f = calc(demo.entrenos(AHORA, 50, .02, 3))
        t = textos.ranking([("<b>x", f), ("y", f), ("caido", None)])
        self.assertIn("&lt;b&gt;x", t)
        self.assertEqual(t.count("🥇"), 2)
        self.assertIn("caido", t)


class Completo(unittest.TestCase):
    """Hevy y Telegram simulados, con el flujo entero por HTTP."""
    def setUp(self):
        s = self
        s.enviados, s.refrescos, s.revocado, s.caido = [], 0, False, False
        s.valido, s.refresh = "a0", "r0"
        datos = demo.entrenos(AHORA, 50, .02, 3)

        class F(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def out(self, c, o):
                b = json.dumps(o).encode()
                self.send_response(c); self.send_header("Content-Length", str(len(b)))
                self.end_headers(); self.wfile.write(b)

            def do_POST(self):
                cuerpo = self.rfile.read(int(self.headers["Content-Length"])).decode()
                if self.path == "/api/token":
                    q = {k: v[0] for k, v in parse_qs(cuerpo).items()}
                    if s.caido:
                        return self.out(503, {})
                    if q["grant_type"] == "refresh_token":
                        if s.revocado or q["refresh_token"] != s.refresh:
                            return self.out(400, {"error": "invalid_grant"})
                        s.refrescos += 1
                        s.valido, s.refresh = f"a{s.refrescos}", f"r{s.refrescos}"
                    return self.out(200, {"access_token": s.valido, "refresh_token": s.refresh,
                                          "expires_in": 3600, "user_id": "h", "username": "u"})
                s.enviados.append((self.path.split("/")[-1], json.loads(cuerpo)))
                self.out(200, {"ok": True, "result": {}})

            def do_GET(self):
                if self.headers["Authorization"] != "Bearer " + s.valido:
                    return self.out(401, {})
                u = urlsplit(self.path); n = int(parse_qs(u.query)["page"][0])
                if u.path == "/v1/workouts":
                    return self.out(200, {"page_count": 4, "workouts": datos[(n-1)*10:n*10]})
                self.out(200, {"page_count": 1, "exercise_templates":
                               [{"id": k, "type": v[0], "equipment": v[1]} for k, v in demo.TIPOS.items()]})

        s.falso = ThreadingHTTPServer(("127.0.0.1", 0), F)
        threading.Thread(target=s.falso.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{s.falso.server_port}"
        s.cfg = {"HEVY_WEB": base, "HEVY_API": base, "TELEGRAM_API": base, "TELEGRAM_TOKEN": "t",
                 "HEVY_CLIENT_ID": "i", "HEVY_CLIENT_SECRET": "s", "CONTACTO": "a@b.c", "HOST": "127.0.0.1",
                 "PORT": "0", "ZONA": "Europe/Madrid", "DIA": "6", "HORA": "20:07", "APROBADO": True}
        s.tmp = tempfile.TemporaryDirectory()
        s.db = DB(Path(s.tmp.name) / "x.db", Fernet.generate_key().decode())
        s.hevy = Hevy(s.cfg, s.db); s.bot = Bot(s.cfg, s.db, s.hevy); s.bot.usuario = "cfbot"
        s.web = servidor(s.cfg, s.db, s.hevy, s.bot.conectado)
        s.cfg["PUBLIC_URL"] = f"http://127.0.0.1:{s.web.server_port}"
        threading.Thread(target=s.web.serve_forever, daemon=True).start()

    def tearDown(self):
        for x in (self.falso, self.web):
            x.shutdown(); x.server_close()
        self.db.c.close(); self.tmp.cleanup()

    def di(self, texto, chat=1, tipo="private"):
        self.bot.mensaje({"chat": {"id": chat, "type": tipo}, "from": {"id": 1, "first_name": "Ana"}, "text": texto})
        return self.enviados[-1][1].get("text", "")

    def conectar(self):
        url = re.search(r"http\S+", self.di("/connect"))[0]
        self.assertIn("Ana", urllib.request.urlopen(url).read().decode())
        e = url.split("e=")[1]
        cb = f"{self.cfg['PUBLIC_URL']}/oauth/callback?code=c&state={e}"
        self.assertIn("Connected", urllib.request.urlopen(cb).read().decode())
        with self.assertRaises(urllib.error.HTTPError):     # el enlace es de un solo uso
            urllib.request.urlopen(cb)

    def unir(self):
        self.bot.boton({"id": "q", "data": "join", "from": {"id": 1, "first_name": "Ana"},
                        "message": {"chat": {"id": -5}}})

    def test_flujo_y_borrado(self):
        self.assertIn("Connect", self.di("/myform"))
        self.conectar()
        self.assertIn("70 points", self.di("/myform"))
        self.assertNotIn(b"a0", bytes(self.db.q("SELECT acceso FROM usuarios")[0][0])[:4])
        self.assertIn("Nobody", self.di("/leaderboard@cfbot", -5, "supergroup"))
        self.unir()
        self.assertIn("Ana", self.di("/leaderboard", -5, "supergroup"))
        self.di("/disconnect")
        self.assertEqual(self.db.q("SELECT * FROM miembros"), [])
        self.assertEqual(self.db.q("SELECT * FROM usuarios"), [])

    def test_bloqueado_sin_aprobacion(self):
        self.conectar(); self.cfg["APROBADO"] = False
        self.unir()
        self.assertEqual(self.db.q("SELECT * FROM miembros"), [])
        self.assertIn("approve", self.di("/leaderboard", -5, "group"))

    def test_renueva_y_revoca(self):
        self.conectar(); self.valido = "otro"
        self.hevy.forma(1)
        self.assertEqual((self.refrescos, self.db.usuario(1)["refresco"]), (1, "r1"))
        self.hevy.cache.clear(); self.valido = "x"; self.caido = True
        with self.assertRaises(Exception): self.hevy.forma(1)
        self.assertIsNotNone(self.db.usuario(1))            # una caída de Hevy no borra nada
        self.caido = False; self.revocado = True
        with self.assertRaises(Desconectado): self.hevy.forma(1)
        self.assertIsNone(self.db.usuario(1))

    def test_publica_una_vez(self):
        self.conectar(); self.unir(); n = len(self.enviados)
        dom = datetime(2027, 1, 3, 20, 6)
        self.bot.publicar_si_toca(dom); self.assertEqual(len(self.enviados), n)
        for _ in range(2): self.bot.publicar_si_toca(dom + timedelta(minutes=2))
        self.assertEqual(len(self.enviados), n + 1)

    def test_comando_desconocido(self):
        self.assertIn("/help", self.di("/miforma"))
        n = len(self.enviados)
        self.di("/otracosa", -5, "group")       # en un grupo puede ser de otro bot
        self.assertEqual(len(self.enviados), n)


if __name__ == "__main__":
    unittest.main()
