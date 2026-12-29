import json
import urllib.error
import urllib.parse
import urllib.request


class ErrorHTTP(Exception):
    """El mensaje nunca incluye la URL: la de Telegram lleva el token."""
    def __init__(self, codigo, cuerpo=""):
        super().__init__(f"HTTP {codigo}")
        self.codigo, self.cuerpo = codigo, cuerpo


def pedir(url, *, cabeceras=None, form=None, js=None, espera=20):
    datos, h = None, {"User-Agent": "CompetitiveFriends/1.0", "Accept": "application/json", **(cabeceras or {})}
    if form is not None:
        datos = urllib.parse.urlencode(form).encode()
    elif js is not None:
        datos, h["Content-Type"] = json.dumps(js).encode(), "application/json"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, datos, h), timeout=espera) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise ErrorHTTP(e.code, e.read(2000).decode("utf-8", "replace")) from None
    except (OSError, ValueError) as e:
        raise ErrorHTTP(0, type(e).__name__) from None
