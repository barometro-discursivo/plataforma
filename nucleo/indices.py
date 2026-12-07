"""Índices por discurso, según el documento técnico de medición."""

from math import sqrt


def intensidad(puntajes):
    """Media cuadrática de las cuatro puntuaciones (R, D, L, G). None si falta alguna."""
    valores = [puntajes.get(d) for d in ("R", "D", "L", "G")]
    if any(v is None for v in valores):
        return None
    return sqrt(sum(v * v for v in valores) / 4)


def nivel_maximo(puntajes):
    valores = [v for v in puntajes.values() if v is not None]
    return max(valores) if valores else None


def es_episodio_grave(puntajes, umbral=3):
    maximo = nivel_maximo(puntajes)
    return maximo is not None and maximo >= umbral
