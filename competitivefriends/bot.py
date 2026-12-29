import logging
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

from . import demo, textos
from .hevy import Desconectado
from .http import ErrorHTTP, pedir

log = logging.getLogger("cf")
CONECTA = "Connect your Hevy account first: send me /connect in a private chat."


class Bot:
    def __init__(self, cfg, db, hevy):
        self.cfg, self.db, self.hevy = cfg, db, hevy
        self.pool = ThreadPoolExecutor(8)
        self.zona = ZoneInfo(cfg["ZONA"])
        self.pub_lock = threading.Lock()
        self.usuario = ""

    # --- Telegram ---
    def tg(self, metodo, espera=20, **datos):
        return pedir(f"{self.cfg['TELEGRAM_API']}/bot{self.cfg['TELEGRAM_TOKEN']}/{metodo}",
                     js=datos, espera=espera)["result"]

    def decir(self, chat, texto, **extra):
        return self.tg("sendMessage", chat_id=chat, text=texto, parse_mode="HTML",
                       link_preview_options={"is_disabled": True}, **extra)

    def arrancar(self):
        self.usuario = self.tg("getMe")["username"].lower()
        self.tg("setMyCommands", commands=[
            {"command": c, "description": d} for c, d in [
                ("connect", "Link your Hevy account (private chat)"),
                ("myform", "Your score (private chat)"),
                ("goal", "Training days per week, e.g. /goal 3"),
                ("join", "Join this group's leaderboard"),
                ("leaderboard", "Show the leaderboard now"),
                ("leave", "Stop sharing in this group"),
                ("demo", "Example with made-up people"),
                ("privacy", "What is stored and shared"),
                ("disconnect", "Delete your data"), ("help", "How it works")]])

    def escuchar(self):
        siguiente = 0
        while True:
            try:
                nuevas = self.tg("getUpdates", espera=65, offset=siguiente, timeout=50,
                                 allowed_updates=["message", "callback_query"])
            except ErrorHTTP as e:
                log.warning("Telegram is not responding (%s). Retrying in 5 s.", e)
                time.sleep(5)
                continue
            for u in nuevas:
                siguiente = u["update_id"] + 1
                self.pool.submit(self.atender, u)

    def atender(self, u):
        try:
            if "callback_query" in u:
                self.boton(u["callback_query"])
            elif "message" in u:
                self.mensaje(u["message"])
        except Exception as e:
            log.error("Error handling a message: %s %s", type(e).__name__, e)

    # --- Mensajes ---
    def mensaje(self, m):
        chat, de = m["chat"], m.get("from")
        if "migrate_to_chat_id" in m:
            nuevo = m["migrate_to_chat_id"]
            for tabla in ("miembros", "publicado"):
                self.db.q(f"UPDATE OR REPLACE {tabla} SET chat=? WHERE chat=?", nuevo, chat["id"])
            return
        if "left_chat_member" in m:
            self.db.q("DELETE FROM miembros WHERE chat=? AND tg=?", chat["id"],
                      m["left_chat_member"]["id"])
            return
        texto = m.get("text", "")
        if not texto.startswith("/") or not de or de.get("is_bot"):
            return
        orden, *args = texto[1:].split() or [""]
        orden, _, destino = orden.lower().partition("@")
        if destino and destino != self.usuario:
            return
        privado = chat["type"] == "private"
        solo_privado = {"start": self.ayuda, "help": self.ayuda, "connect": self.conectar,
                        "myform": self.miforma, "goal": self.objetivo,
                        "disconnect": self.desconectar}
        en_grupo = {"join": self.unirme, "leave": self.salir, "leaderboard": self.ranking}
        try:
            if orden == "demo":
                self.decir(chat["id"], textos.ranking(demo.filas(), "Demo with made-up people"))
            elif orden == "privacy":
                self.decir(chat["id"], f"Privacy notice: {self.cfg['PUBLIC_URL']}/privacy")
            elif orden in solo_privado:
                if privado or orden in ("start", "help"):
                    solo_privado[orden](chat["id"], de, args)
                else:
                    self.decir(chat["id"], f"That one works in a private chat: @{self.usuario}")
            elif orden in en_grupo:
                if privado:
                    self.decir(chat["id"], "That command only works in a group.")
                else:
                    en_grupo[orden](chat["id"], de, args)
            elif privado:
                self.decir(chat["id"], "I don't know that command. See /help for the full list.")
        except Desconectado:
            self.decir(chat["id"], CONECTA)
        except ErrorHTTP as e:
            log.warning("Command /%s: %s", orden, e)
            aviso = ("Hevy is limiting requests. Try again in 5 minutes." if e.codigo == 429
                     else "I couldn't do that. Try again in a while.")
            self.decir(chat["id"], aviso)

    def ayuda(self, chat, de, args):
        self.decir(chat, textos.AYUDA)

    def conectar(self, chat, de, args):
        estado = secrets.token_urlsafe(32)
        self.db.nuevo_estado(estado, de["id"], de["first_name"])
        self.decir(chat, "Open this link to connect your Hevy account. It expires in 15 minutes and is only "
                         f"for you:\n{self.cfg['PUBLIC_URL']}/connect?e={estado}")

    def conectado(self, tg):
        try:
            self.decir(tg, "Hevy connected. Your goal is 3 days a week unless you have changed it "
                           "with /goal. See your score with /myform.")
        except ErrorHTTP as e:
            log.warning("Could not confirm the connection: %s", e)

    def miforma(self, chat, de, args):
        for t in textos.partes(textos.personal(self.hevy.forma(de["id"]))):
            self.decir(chat, t)

    def objetivo(self, chat, de, args):
        if not self.db.usuario(de["id"]):
            raise Desconectado
        if len(args) != 1 or args[0] not in tuple("23456"):
            return self.decir(chat, "Send your training days per week, from 2 to 6. For example: /goal 3")
        self.db.q("UPDATE usuarios SET objetivo=? WHERE tg=?", int(args[0]), de["id"])
        self.hevy.cache.pop(de["id"], None)
        self.decir(chat, f"Goal: {args[0]} days a week.")

    def desconectar(self, chat, de, args):
        self.hevy.olvidar(de["id"])
        self.decir(chat, "Your data has been deleted from this bot. To revoke access in Hevy too: "
                         "profile settings → Apps and AI plugins.")

    def unirme(self, chat, de, args):
        if not self.cfg["APROBADO"]:
            return self.decir(chat, textos.SIN_APROBAR)
        self.decir(chat, textos.CONSENTIMIENTO, reply_markup={"inline_keyboard": [[
            {"text": "I agree to share this here", "callback_data": "join"}]]})

    def boton(self, c):
        chat, de = c.get("message", {}).get("chat", {}), c["from"]
        if c.get("data") != "join" or not chat:
            texto = "That button no longer works."
        elif not self.cfg["APROBADO"]:
            texto = "The group leaderboard is not active yet."
        elif not self.db.usuario(de["id"]):
            texto = f"Connect your Hevy account first: send /connect in a private chat to @{self.usuario}."
        else:
            self.db.q("UPDATE usuarios SET nombre=? WHERE tg=?", de["first_name"], de["id"])
            self.db.q("INSERT OR IGNORE INTO miembros VALUES(?,?,?)", chat["id"], de["id"], time.time())
            texto = "You're in. You can stop at any time with /leave."
        self.tg("answerCallbackQuery", callback_query_id=c["id"], text=texto, show_alert=True)

    def salir(self, chat, de, args):
        self.db.q("DELETE FROM miembros WHERE chat=? AND tg=?", chat, de["id"])
        self.decir(chat, "Done: your score is no longer shared in this group.")

    def ranking(self, chat, de=None, args=None):
        if not self.cfg["APROBADO"]:
            return self.decir(chat, textos.SIN_APROBAR)
        filas = []
        for m in self.db.miembros(chat):
            try:
                filas.append((m["nombre"], self.hevy.forma(m["tg"])))
            except Desconectado:
                pass            # ha retirado el permiso: ya no aparece
            except ErrorHTTP as e:
                log.warning("No data for a participant: %s", e)
                filas.append((m["nombre"], None))
        if not filas:
            return self.decir(chat, "Nobody has joined yet. Join with /join.")
        self.decir(chat, textos.ranking(filas))

    # --- Publicación semanal ---
    def publicar_si_toca(self, ahora=None):
        if not self.cfg["APROBADO"]:
            return
        ahora = ahora or datetime.now(self.zona)
        if ahora.weekday() != int(self.cfg["DIA"]) or ahora.strftime("%H:%M") < self.cfg["HORA"]:
            return
        hoy = ahora.date().isoformat()
        with self.pub_lock:
            for r in self.db.q("SELECT DISTINCT chat FROM miembros WHERE chat NOT IN "
                               "(SELECT chat FROM publicado WHERE dia=?)", hoy):
                try:
                    self.ranking(r["chat"])
                    self.db.q("INSERT OR REPLACE INTO publicado VALUES(?,?)", r["chat"], hoy)
                except ErrorHTTP as e:
                    log.warning("Could not post in a group: %s", e)
                    if e.codigo == 403:      # han echado al bot
                        self.db.q("DELETE FROM miembros WHERE chat=?", r["chat"])

    def reloj(self):
        while True:
            try:
                self.publicar_si_toca()
            except Exception as e:
                log.error("Weekly post failed: %s", type(e).__name__)
            time.sleep(60)
