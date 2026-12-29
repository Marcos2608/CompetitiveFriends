"""Puntuación de forma actual (0-100). Solo cálculo: ni red ni base de datos.

  fuerza     (60 %): 1RM estimado de los últimos 30 días frente a los 60 anteriores
  constancia (40 %): días entrenados en 30 días frente al objetivo propio
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from statistics import mean, median

# --- Ajustes: cámbialos aquí si el ranking no os parece justo ---
DIAS_ACTUAL = 30
DIAS_ANTES = 60
PESO_FUERZA = 0.6
MEJORA_TOPE = 0.05      # +5 % = 100 puntos de fuerza, 0 % = 50, -5 % = 0
RECORTE = 0.15          # límite por ejercicio: un dato mal apuntado no decide el ranking
PESO_LIBRE = {"barbell", "dumbbell", "kettlebell", "plate"}
SALTO_MAQUINA = 0.10    # en máquinas y poleas, un cambio mayor se toma por otro aparato
MAX_REPS = 12           # por encima, el 1RM estimado pierde precisión
MIN_SESIONES = 2        # por ejercicio y periodo
MIN_EJERCICIOS = 2      # ejercicios comparables para entrar en el ranking
SERIES_VALIDAS = {"normal", "failure"}


@dataclass
class Forma:
    dias: int
    objetivo: int                 # días por semana
    constancia: float             # 0..1
    mejora: float | None          # 0.02 = +2 %; None si faltan datos
    puntos: int | None
    detalle: list                 # [(ejercicio, mejora, cuenta)], de más a menos


def rm1(peso, reps):
    """Epley. Con 1 repetición, el 1RM es el propio peso."""
    return peso if reps == 1 else peso * (1 + reps / 30)


def fecha(texto):
    d = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _mejor_rm(ejercicio):
    valores = [
        rm1(s["weight_kg"], s["reps"])
        for s in ejercicio.get("sets", [])
        if s.get("type") in SERIES_VALIDAS
        and (s.get("weight_kg") or 0) > 0
        and 1 <= (s.get("reps") or 0) <= MAX_REPS
    ]
    return max(valores, default=None)


def calcular(entrenos, tipos, objetivo, ahora, zona=timezone.utc):
    """`tipos` es {id de ejercicio: (tipo, material)}. Solo cuenta `weight_reps`: en los
    asistidos más peso es más fácil, y en los de peso corporal falta tu peso."""
    corte = ahora - timedelta(days=DIAS_ACTUAL)
    inicio = corte - timedelta(days=DIAS_ANTES)
    dias, series, nombres = set(), {}, {}

    for e in entrenos:
        cuando = fecha(e["start_time"])
        if not inicio <= cuando <= ahora:
            continue
        actual = cuando >= corte
        if actual:
            dias.add(cuando.astimezone(zona).date())
        mejores = {}
        for ej in e.get("exercises", []):
            clave = ej.get("exercise_template_id")
            rm = _mejor_rm(ej) if tipos.get(clave, ("",))[0] == "weight_reps" else None
            if rm is not None:
                mejores[clave] = max(rm, mejores.get(clave, 0))
                nombres[clave] = ej.get("title", "?")
        for clave, rm in mejores.items():
            series.setdefault(clave, ([], []))[1 if actual else 0].append(rm)

    detalle = []
    for clave, (antes, ahora_) in series.items():
        if len(antes) >= MIN_SESIONES and len(ahora_) >= MIN_SESIONES:
            m = mean(ahora_) / mean(antes) - 1
            # Cada máquina o polea marca los kilos a su manera: un salto grande suele ser
            # un cambio de aparato, no de fuerza. Se descarta igual si sube que si baja.
            cuenta = tipos[clave][1] in PESO_LIBRE or abs(m) <= SALTO_MAQUINA
            detalle.append((nombres[clave], max(-RECORTE, min(RECORTE, m)), cuenta))
    detalle.sort(key=lambda x: -x[1])

    constancia = min(1.0, len(dias) / round(objetivo * DIAS_ACTUAL / 7))
    validas = [m for _, m, cuenta in detalle if cuenta]
    if len(validas) < MIN_EJERCICIOS:
        return Forma(len(dias), objetivo, constancia, None, None, detalle)
    mejora = median(validas)      # un ejercicio raro no arrastra la nota
    fuerza = max(0.0, min(1.0, 0.5 + mejora / (2 * MEJORA_TOPE)))
    puntos = round(100 * (PESO_FUERZA * fuerza + (1 - PESO_FUERZA) * constancia))
    return Forma(len(dias), objetivo, constancia, mejora, puntos, detalle)
