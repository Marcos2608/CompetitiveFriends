"""CompetitiveFriends: a weekly current form leaderboard using Hevy data.

  python main.py demo     example with made-up people, no accounts needed
  python main.py score    your real score with your API key (needs Hevy Pro)
  python main.py setup    save the keys
  python main.py bot      start the bot
"""
import html
import logging
import re
import sys
import threading


def plano(t):
    return html.unescape(re.sub(r"<[^>]+>", "", t))


def probar():
    from datetime import datetime, timezone
    from getpass import getpass
    from competitivefriends import config, hevy, puntuacion, textos
    from competitivefriends.http import ErrorHTTP
    clave = getpass("Hevy API key (hidden while you paste it, never saved): ").strip()
    dias = input("How many days a week do you aim to train? (2 to 6) [3]: ").strip() or "3"
    if dias not in tuple("23456"):
        raise SystemExit("It has to be a number from 2 to 6.")
    print("Reading your workouts...\n")
    try:
        datos = hevy.descargar(config.DEFECTO["HEVY_API"], {"api-key": clave})
    except ErrorHTTP as e:
        raise SystemExit("Hevy did not accept that key." if e.codigo in (401, 403)
                         else f"Could not read from Hevy ({e}).")
    print(plano(textos.personal(puntuacion.calcular(*datos, int(dias), datetime.now(timezone.utc)))))


def bot():
    from competitivefriends import config
    from competitivefriends.bot import Bot
    from competitivefriends.db import DB
    from competitivefriends.hevy import Hevy
    from competitivefriends.http import ErrorHTTP
    from competitivefriends.web import servidor
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M")
    cfg = config.cargar()
    config.DATOS.mkdir(parents=True, exist_ok=True)
    antigua = config.DATOS / "pique.db"       # nombre anterior del proyecto
    db = DB(antigua if antigua.exists() else config.DATOS / "bot.db", cfg["CLAVE_CIFRADO"])
    h = Hevy(cfg, db)
    b = Bot(cfg, db, h)
    try:
        b.arrancar()
    except ErrorHTTP as e:
        raise SystemExit(f"Telegram rejected the token or there is no connection ({e}).")
    web = servidor(cfg, db, h, b.conectado)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    threading.Thread(target=b.reloj, daemon=True).start()
    logging.info("Running: @%s, web at %s", b.usuario, cfg["PUBLIC_URL"])
    logging.info("Group leaderboard: %s", "active" if cfg["APROBADO"] else "locked until Hevy approves it")
    b.escuchar()


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    orden = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        if orden == "demo":
            from competitivefriends import demo, textos
            print(plano(textos.ranking(demo.filas(), "Demo with made-up people")))
        elif orden == "score":
            probar()
        elif orden == "setup":
            from competitivefriends.config import configurar
            configurar()
        elif orden == "bot":
            bot()
        else:
            print(__doc__)
    except KeyboardInterrupt:
        print("\nStopped.")
