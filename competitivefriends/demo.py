"""Gente inventada, puntuada con el mismo cálculo que la real."""
from datetime import datetime, timedelta, timezone

from . import puntuacion as P

TIPOS = dict.fromkeys(("banca", "sentadilla", "remo"), ("weight_reps", "barbell"))
NOMBRES = {"banca": "Bench Press", "sentadilla": "Squat", "remo": "Barbell Row"}


def entrenos(ahora, base, mejora, por_semana):
    out = []
    for semana in range(12):
        for d in range(por_semana):
            cuando = ahora - timedelta(days=semana * 7 + d * 2 + 0.5)
            factor = 1 + mejora if cuando >= ahora - timedelta(days=P.DIAS_ACTUAL) else 1
            out.append({"start_time": cuando.isoformat(), "exercises": [
                {"exercise_template_id": k, "title": NOMBRES[k],
                 "sets": [{"type": "normal", "weight_kg": base * m * factor, "reps": 8}]}
                for k, m in (("banca", 1), ("sentadilla", 1.4), ("remo", 0.9))]})
    return out


def filas():
    ahora = datetime.now(timezone.utc)
    gente = [("Lucía", 35, .035, 3, 3), ("Bruno", 110, .004, 3, 4),
             ("Iker", 70, .021, 2, 3), ("Vera", 50, -.012, 3, 3)]
    r = [(n, P.calcular(entrenos(ahora, b, m, s), TIPOS, o, ahora)) for n, b, m, s, o in gente]
    nuevo = [e for e in entrenos(ahora, 40, 0, 2) if P.fecha(e["start_time"]) > ahora - timedelta(21)]
    return r + [("Nico", P.calcular(nuevo, TIPOS, 3, ahora))]
