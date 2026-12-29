"""SQLite. No se guardan entrenos: solo la conexión (cifrada), el objetivo y los grupos."""
import sqlite3
import threading
import time

from cryptography.fernet import Fernet

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios(
  tg INTEGER PRIMARY KEY, nombre TEXT, hevy_id TEXT, hevy_nombre TEXT,
  acceso BLOB, refresco BLOB, caduca REAL, objetivo INTEGER DEFAULT 3);
CREATE TABLE IF NOT EXISTS miembros(
  chat INTEGER, tg INTEGER REFERENCES usuarios(tg) ON DELETE CASCADE,
  aceptado REAL, PRIMARY KEY(chat, tg));
CREATE TABLE IF NOT EXISTS publicado(chat INTEGER PRIMARY KEY, dia TEXT);
CREATE TABLE IF NOT EXISTS estados(estado TEXT PRIMARY KEY, tg INTEGER, nombre TEXT, caduca REAL);
"""


class DB:
    def __init__(self, ruta, clave):
        self.f = Fernet(clave.encode())
        self.lock = threading.RLock()
        self.c = sqlite3.connect(ruta, check_same_thread=False, isolation_level=None)
        self.c.row_factory = sqlite3.Row
        self.c.execute("PRAGMA foreign_keys=ON")
        self.c.execute("PRAGMA secure_delete=ON")
        self.c.executescript(ESQUEMA)

    def q(self, sql, *a):
        with self.lock:
            return self.c.execute(sql, a).fetchall()

    def usuario(self, tg):
        r = self.q("SELECT * FROM usuarios WHERE tg=?", tg)
        if not r:
            return None
        u = dict(r[0])
        for k in ("acceso", "refresco"):
            u[k] = self.f.decrypt(u[k]).decode()
        return u

    def conectar(self, tg, nombre, t):
        self.q("""INSERT INTO usuarios(tg,nombre,hevy_id,hevy_nombre,acceso,refresco,caduca)
                  VALUES(?,?,?,?,?,?,?) ON CONFLICT(tg) DO UPDATE SET nombre=excluded.nombre,
                  hevy_id=excluded.hevy_id, hevy_nombre=excluded.hevy_nombre,
                  acceso=excluded.acceso, refresco=excluded.refresco, caduca=excluded.caduca""",
               tg, nombre, t.get("user_id"), t.get("username"), *self._cifrar(t))

    def tokens(self, tg, t):
        self.q("UPDATE usuarios SET acceso=?,refresco=?,caduca=? WHERE tg=?", *self._cifrar(t), tg)

    def _cifrar(self, t):
        return (self.f.encrypt(t["access_token"].encode()),
                self.f.encrypt(t["refresh_token"].encode()),
                time.time() + t.get("expires_in", 3600))

    def borrar(self, tg):
        self.q("DELETE FROM usuarios WHERE tg=?", tg)
        self.q("DELETE FROM estados WHERE tg=?", tg)

    def nuevo_estado(self, estado, tg, nombre):
        self.q("DELETE FROM estados WHERE caduca<? OR tg=?", time.time(), tg)
        self.q("INSERT INTO estados VALUES(?,?,?,?)", estado, tg, nombre, time.time() + 900)

    def ver_estado(self, estado):
        r = self.q("SELECT * FROM estados WHERE estado=? AND caduca>?", estado, time.time())
        return dict(r[0]) if r else None

    def gastar_estado(self, estado):
        with self.lock:
            r = self.ver_estado(estado)
            self.q("DELETE FROM estados WHERE estado=?", estado)
            return r

    def miembros(self, chat):
        return [dict(r) for r in self.q(
            "SELECT u.tg,u.nombre FROM miembros m JOIN usuarios u USING(tg) WHERE m.chat=?", chat)]
