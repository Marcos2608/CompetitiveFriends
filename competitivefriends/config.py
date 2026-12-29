"""Los secretos y la base de datos viven fuera del proyecto, para que no acaben
en OneDrive ni en GitHub."""
import os
import re
import sys
import time
from getpass import getpass
from pathlib import Path

_BASE = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share")
DATOS = Path(os.environ.get("CF_DATA") or _BASE / "CompetitiveFriends")
# El proyecto se llamaba Pique: si ya estaba configurado, se sigue usando esa carpeta.
if ("CF_DATA" not in os.environ and not (DATOS / "config.env").exists()
        and (_BASE / "PiqueBot/config.env").exists()):
    DATOS = _BASE / "PiqueBot"
FICHERO = DATOS / "config.env"
OBLIGATORIAS = ["TELEGRAM_TOKEN", "HEVY_CLIENT_ID", "HEVY_CLIENT_SECRET", "PUBLIC_URL",
                "CONTACTO", "CLAVE_CIFRADO"]
DEFECTO = {
    "HOST": "127.0.0.1", "PORT": "8000", "ZONA": "Europe/Madrid",
    "DIA": "6", "HORA": "20:07",       # DIA: 0 = lunes ... 6 = domingo
    "RANKING_APROBADO": "no",          # "yes" solo cuando Hevy lo apruebe
    "HEVY_WEB": "https://hevy.com", "HEVY_API": "https://api.hevyapp.com",
    "TELEGRAM_API": "https://api.telegram.org",
}


def leer_fichero():
    v = {}
    if FICHERO.exists():
        for linea in FICHERO.read_text("utf-8").splitlines():
            if "=" in linea and not linea.lstrip().startswith("#"):
                k, _, x = linea.partition("=")
                v[k.strip()] = x.strip()
    return v


TOKEN = r"\d{6,}:[\w-]{30,}"
FORMATO = {
    "TELEGRAM_TOKEN": (TOKEN, "Paste only the token: digits, a colon and letters, on one line."),
    "HEVY_CLIENT_ID": (rf"(?!{TOKEN}$)[^\s:/]+", "That doesn't look like a Hevy client ID."),
    "HEVY_CLIENT_SECRET": (rf"(?!{TOKEN}$)[^\s:/]\S*", "That doesn't look like a Hevy client secret."),
    "PUBLIC_URL": (r"https?://[^\s/]+/?", "It has to look like http://localhost:8000"),
    "CONTACTO": (r"[^\s@]+@[^\s@]+\.[^\s@]+", "That doesn't look like an email address."),
}


def valido(k, x):
    return bool(x) and (k not in FORMATO or re.fullmatch(FORMATO[k][0], x) is not None)


def vaciar_teclado():
    """Descarta las líneas sobrantes de un pegado, para que no respondan a lo siguiente."""
    if sys.platform == "win32":
        import msvcrt
        time.sleep(0.3)
        while msvcrt.kbhit():
            msvcrt.getwch()


def cargar():
    v = {**DEFECTO, **leer_fichero()}
    for k in list(DEFECTO) + OBLIGATORIAS:
        if os.environ.get(k):
            v[k] = os.environ[k]
    faltan = [k for k in OBLIGATORIAS if not valido(k, v.get(k))]
    if faltan:
        raise SystemExit("Missing or invalid: " + ", ".join(faltan)
                         + "\nRun this first:  python main.py setup")
    v["PUBLIC_URL"] = v["PUBLIC_URL"].rstrip("/")
    v["APROBADO"] = v["RANKING_APROBADO"].lower() in ("yes", "si", "sí")
    return v


def configurar():
    from cryptography.fernet import Fernet
    v = leer_fichero()
    print("Press Enter to keep a saved value. Secrets stay hidden while you type.\n")
    for k, texto, secreto in [
        ("TELEGRAM_TOKEN", "Token from @BotFather", True),
        ("HEVY_CLIENT_ID", "Hevy client ID", False),
        ("HEVY_CLIENT_SECRET", "Hevy client secret", True),
        ("PUBLIC_URL", "Public URL (to test on this PC: http://localhost:8000)", False),
        ("CONTACTO", "Contact email for the privacy notice (it will be public)", False),
    ]:
        guardado = valido(k, v.get(k))
        marca = " [saved]" if guardado else ""
        while True:
            x = (getpass if secreto else input)(f"{texto}{marca}: ").strip()
            vaciar_teclado()
            if not x and guardado:
                break
            if valido(k, x):
                v[k] = x
                break
            print("  " + FORMATO[k][1])
    v.setdefault("CLAVE_CIFRADO", Fernet.generate_key().decode())
    v.setdefault("RANKING_APROBADO", "no")
    DATOS.mkdir(parents=True, exist_ok=True)
    FICHERO.touch(mode=0o600)
    FICHERO.write_text("".join(f"{k}={x}\n" for k, x in v.items()), "utf-8")
    print(f"\nSaved in {FICHERO}")
    if v.get("PUBLIC_URL"):
        print("Redirect URI for the Hevy portal:", v["PUBLIC_URL"].rstrip("/") + "/oauth/callback")
