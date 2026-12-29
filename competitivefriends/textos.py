from html import escape

from .puntuacion import (DIAS_ACTUAL, DIAS_ANTES, MIN_EJERCICIOS, MIN_SESIONES, SALTO_MAQUINA)

AYUDA = (
    "<b>CompetitiveFriends</b>: a weekly current form leaderboard for your group, using your "
    "Hevy data. You compete on improvement, not on who lifts the most.\n\n"
    "<b>In a private chat</b>\n"
    "/connect – link your Hevy account\n"
    "/myform – your score, exercise by exercise\n"
    "/goal 3 – training days per week you aim for (2 to 6)\n"
    "/disconnect – delete your data from this bot\n"
    "/privacy – what is stored and shared\n\n"
    "<b>In a group</b>\n"
    "/join – take part in that group's leaderboard\n"
    "/leave – stop sharing in that group\n"
    "/leaderboard – show it now\n"
    "/demo – example with made-up people\n\n"
    "Independent project, not operated by Hevy."
)
CONSENTIMIENTO = (
    "<b>Do you want to join this group's leaderboard?</b>\n\n"
    "Everyone here will see your Telegram name, your score, your % improvement and your "
    "training days against your goal. Your weights and exercises are not shared.\n\n"
    "It is posted every week and whenever someone uses /leaderboard. You can stop with /leave, "
    "but messages already sent stay in the chat."
)
SIN_APROBAR = (
    "The group leaderboard is not active yet: Hevy has to approve it before scores can be "
    "shared. In the meantime, /demo shows what it looks like and /myform works in a private chat."
)


def pct(x):
    return f"{x * 100:+.1f}%".replace("-", "−")


def _linea(f):
    return f"{f.dias} of {round(f.objetivo * DIAS_ACTUAL / 7)} days"


def ranking(filas, titulo="Current form leaderboard"):
    """filas: [(nombre, Forma o None)]. None = no se pudieron leer sus datos."""
    con = sorted((x for x in filas if x[1] and x[1].puntos is not None),
                 key=lambda x: (-x[1].puntos, -x[1].mejora))
    sin = [x for x in filas if x[1] and x[1].puntos is None]
    mal = [x for x in filas if x[1] is None]
    out = [f"🏆 <b>{titulo}</b> · last {DIAS_ACTUAL} days", ""]
    puesto = 0
    for i, (nombre, f) in enumerate(con):
        if i == 0 or f.puntos != con[i - 1][1].puntos:
            puesto = i + 1
        medalla = {1: "🥇", 2: "🥈", 3: "🥉"}.get(puesto, f"{puesto}.")
        out.append(f"{medalla} <b>{escape(nombre)}</b> · {f.puntos} points")
        out.append(f"      strength {pct(f.mejora)} · {_linea(f)}")
    if not con:
        out.append("Nobody has enough data yet.")
    if sin:
        out += ["", "<b>No score yet</b> (not enough workouts to compare)"]
        out += [f"• {escape(n)} · {_linea(f)}" for n, f in sin]
    if mal:
        out += ["", "I couldn't read the data of: " + ", ".join(escape(n) for n, _ in mal)]
    return "\n".join(out)


def personal(f):
    if f.puntos is None:
        cab = (f"<b>No score yet</b>\nI need at least {MIN_EJERCICIOS} weight and reps exercises "
               f"done {MIN_SESIONES} times in the last {DIAS_ACTUAL} days and another "
               f"{MIN_SESIONES} in the {DIAS_ANTES} before.")
    else:
        cab = f"<b>Your form: {f.puntos} points out of 100</b>\nStrength: {pct(f.mejora)}"
    out = [cab, f"Consistency: {_linea(f)} ({f.constancia * 100:.0f}%)"]
    validos = [x[:2] for x in f.detalle if x[2]]
    fuera = len(f.detalle) - len(validos)
    if validos:
        out += ["", f"<b>By exercise</b> (estimated 1RM, last {DIAS_ACTUAL} days against the "
                    f"{DIAS_ANTES} before)"]
        out += [f"{pct(m)}  {escape(n)}" for n, m in validos]
    if fuera:
        que = "exercise" if fuera == 1 else "exercises"
        out += ["", f"<i>Left out: {fuera} machine or cable {que} that changed by more than "
                    f"{SALTO_MAQUINA:.0%} (probably different equipment).</i>"]
    return "\n".join(out)


def partes(texto, maximo=3800):
    """Telegram admite 4096 caracteres por mensaje: corta por líneas."""
    trozo = ""
    for linea in texto.split("\n"):
        if trozo and len(trozo) + len(linea) + 1 > maximo:
            yield trozo
            trozo = ""
        trozo += ("\n" if trozo else "") + linea
    yield trozo
