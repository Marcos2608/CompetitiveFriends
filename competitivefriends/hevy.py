import threading
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from . import puntuacion as P
from .http import ErrorHTTP, pedir

MAX_PAGINAS = 30


class Desconectado(Exception):
    """El usuario ha retirado el permiso o no está conectado."""


def descargar(api, cabeceras):
    """Entrenos de las últimas 12 semanas y tipo de cada ejercicio."""
    def get(ruta, **q):
        return pedir(f"{api}{ruta}?{urlencode(q)}", cabeceras=cabeceras)

    limite = datetime.now(timezone.utc) - timedelta(days=P.DIAS_ACTUAL + P.DIAS_ANTES)
    entrenos = []
    for n in range(1, MAX_PAGINAS + 1):
        r = get("/v1/workouts", page=n, pageSize=10)
        pag = r.get("workouts", [])
        entrenos += pag
        if not pag or n >= r.get("page_count", 1) or all(
                P.fecha(e["start_time"]) < limite for e in pag):
            break
    tipos = {}
    for n in range(1, MAX_PAGINAS + 1):
        r = get("/v1/exercise_templates", page=n, pageSize=100)
        tipos.update({t["id"]: (t["type"], t.get("equipment")) for t in r.get("exercise_templates", [])})
        if n >= r.get("page_count", 1):
            break
    return entrenos, tipos


class Hevy:
    def __init__(self, cfg, db):
        self.cfg, self.db = cfg, db
        self.locks = defaultdict(threading.Lock)
        self.cache = {}      # solo en memoria, 10 minutos

    def url_permiso(self, estado):
        return f"{self.cfg['HEVY_WEB']}/oauth/authorize?" + urlencode({
            "client_id": self.cfg["HEVY_CLIENT_ID"],
            "redirect_uri": self.cfg["PUBLIC_URL"] + "/oauth/callback", "state": estado})

    def _token(self, **datos):
        return pedir(self.cfg["HEVY_WEB"] + "/api/token", form={
            **datos, "client_id": self.cfg["HEVY_CLIENT_ID"],
            "client_secret": self.cfg["HEVY_CLIENT_SECRET"]})

    def canjear(self, codigo):
        return self._token(grant_type="authorization_code", code=codigo)

    def _acceso(self, tg, renovar=False):
        u = self.db.usuario(tg)
        if not u:
            raise Desconectado
        if renovar or u["caduca"] < time.time() + 60:
            try:
                t = self._token(grant_type="refresh_token", refresh_token=u["refresco"])
            except ErrorHTTP as e:
                # Solo se borra si Hevy dice que el permiso ya no vale; no por otros fallos.
                if e.codigo in (400, 401) and "invalid_client" not in e.cuerpo:
                    self.olvidar(tg)
                    raise Desconectado from None
                raise
            self.db.tokens(tg, t)     # el anterior ya no sirve: guardar antes de usar
            return t["access_token"]
        return u["acceso"]

    def olvidar(self, tg):
        self.cache.pop(tg, None)
        self.db.borrar(tg)

    def forma(self, tg):
        with self.locks[tg]:          # un token de renovación solo se puede usar una vez
            u = self.db.usuario(tg)
            if not u:
                raise Desconectado
            guardado = self.cache.get(tg)
            if guardado and guardado[0] > time.time():
                return guardado[1]
            bearer = lambda t: {"Authorization": "Bearer " + t}
            try:
                datos = descargar(self.cfg["HEVY_API"], bearer(self._acceso(tg)))
            except ErrorHTTP as e:
                if e.codigo != 401:
                    raise
                datos = descargar(self.cfg["HEVY_API"], bearer(self._acceso(tg, renovar=True)))
            f = P.calcular(*datos, u["objetivo"], datetime.now(timezone.utc),
                           ZoneInfo(self.cfg["ZONA"]))
            self.cache[tg] = (time.time() + 600, f)
            return f
