"""Indicadores por candidatura (secciones 5 a 7 del documento técnico de medición).

Toma los discursos codificados de la base de datos y calcula:
- por discurso: intensidad, nivel máximo, audiencia y gravedad;
- por candidatura: nivel típico, episodios graves, gravedad típica y perfil
  dimensional, con sus intervalos;
- la comparación estandarizada por tipo de intervención;
- la información de cobertura y la serie mensual.

Qué codificación cuenta: si un discurso tiene una sola codificación terminada,
se usa esa. Si tiene varias, queda pendiente de adjudicación y no entra hasta
que exista la puntuación adjudicada.
"""

import random
from collections import Counter, defaultdict
from math import sqrt
from statistics import median

from sqlalchemy import func, select

from nucleo import base_datos as bd
from nucleo.indices import es_episodio_grave, intensidad, nivel_maximo

DIMS = ("R", "D", "L", "G")
ALFA = 0.5               # peso de la audiencia en la gravedad (sección 5.2)
UMBRAL_GRAVE = 3         # episodio grave: alguna dimensión en 3 o 4 (sección 6.2)
MINIMO_AUDIENCIA = 30    # discursos por plataforma y tipo de métrica para ordenar la audiencia (sección 5.1)
REPETICIONES = 10_000    # remuestreos del intervalo por bootstrap (sección 6.1)
SEMILLA = 2026           # fija, para que el intervalo no cambie cada vez que se abre la página


# Lectura de la base -----------------------------------------------------------

def firma_datos():
    """Cambia cuando cambia algo que afecta los indicadores; sirve para refrescar la página."""
    with bd.motor.connect() as c:
        d = c.execute(select(func.count(), func.max(bd.discursos.c.actualizado_en))).one()
        k = c.execute(select(func.count(), func.max(bd.codificaciones.c.actualizada_en))
                      .where(bd.codificaciones.c.estado == "enviada")).one()
    return (tuple(d), tuple(k))


def discursos_codificados(estados):
    """Discursos con codificación terminada cuya selección está en `estados`.

    Devuelve (discursos, n_por_adjudicar). Cada discurso trae su candidatura,
    su procedencia y las cuatro puntuaciones de la codificación que cuenta.
    """
    with bd.motor.connect() as c:
        filas = c.execute(
            select(bd.discursos, bd.candidaturas.c.nombres, bd.candidaturas.c.apellidos,
                   bd.candidaturas.c.partido, bd.candidaturas.c.sigla, bd.candidaturas.c.segunda_vuelta)
            .join(bd.candidaturas, bd.candidaturas.c.id == bd.discursos.c.candidatura_id)
            .where(bd.discursos.c.estado.in_(estados))
        ).mappings().all()
        cods = c.execute(
            select(bd.codificaciones.c.id, bd.codificaciones.c.discurso_id)
            .where(bd.codificaciones.c.estado == "enviada")
        ).all()
        por_discurso = defaultdict(list)
        for cid, did in cods:
            por_discurso[did].append(cid)
        puntos = defaultdict(dict)
        for cid, dim, p in c.execute(select(bd.puntuaciones.c.codificacion_id, bd.puntuaciones.c.dimension,
                                            bd.puntuaciones.c.puntaje)).all():
            puntos[cid][dim] = p

    resultado, por_adjudicar = [], 0
    for f in filas:
        ids = por_discurso.get(f["id"], [])
        if len(ids) > 1:
            por_adjudicar += 1
            continue
        if not ids:
            continue
        pts = {d: puntos[ids[0]].get(d) for d in DIMS}
        i = intensidad(pts)
        if i is None:
            continue
        d = dict(f)
        d.update(puntajes=pts, intensidad=i, maximo=nivel_maximo(pts),
                 grave=es_episodio_grave(pts, UMBRAL_GRAVE), codificacion_id=ids[0],
                 candidatura=f"{f['nombres']} {f['apellidos']}")
        resultado.append(d)
    return resultado, por_adjudicar


# Audiencia y gravedad (sección 5) ----------------------------------------------

def asignar_audiencia(discursos, minimo=MINIMO_AUDIENCIA):
    """Agrega a cada discurso su audiencia A (percentil dentro de su plataforma) y su gravedad.

    Se compara solo con discursos de la misma plataforma y el mismo tipo de
    métrica. Si la plataforma reúne `minimo` discursos en cada etapa, se compara
    dentro de la etapa. Sin cifra, o si el grupo no llega a `minimo`, A = 0,5.
    Devuelve cuántos discursos quedaron con una audiencia calculada.
    """
    con_cifra = [d for d in discursos if d.get("metrica_valor") is not None
                 and d.get("metrica_tipo") not in (None, "no_disponible")]
    grupos = defaultdict(list)
    for d in con_cifra:
        grupos[(d["plataforma"], d["metrica_tipo"])].append(d)

    calculados = 0
    for d in discursos:
        d["audiencia"], d["audiencia_calculada"] = 0.5, False
    for grupo in grupos.values():
        if len(grupo) < minimo:
            continue
        por_etapa = defaultdict(list)
        for d in grupo:
            por_etapa[d.get("etapa")].append(d)
        subgrupos = (list(por_etapa.values())
                     if all(len(g) >= minimo for g in por_etapa.values()) else [grupo])
        for g in subgrupos:
            for d in g:
                menores = sum(1 for o in g if o is not d and o["metrica_valor"] < d["metrica_valor"])
                empates = sum(1 for o in g if o is not d and o["metrica_valor"] == d["metrica_valor"])
                d["audiencia"] = (menores + 0.5 * empates) / len(g)
                d["audiencia_calculada"] = True
                calculados += 1
    for d in discursos:
        d["gravedad"] = d["intensidad"] * (1 + ALFA * d["audiencia"])
    return calculados


# Intervalos ---------------------------------------------------------------------

def intervalo_bootstrap(valores, repeticiones=REPETICIONES):
    """Intervalo de 95% del promedio por remuestreo. None con menos de dos discursos."""
    n = len(valores)
    if n < 2:
        return None
    azar = random.Random(SEMILLA)
    promedios = sorted(sum(azar.choices(valores, k=n)) / n for _ in range(repeticiones))
    return promedios[int(0.025 * repeticiones)], promedios[int(0.975 * repeticiones) - 1]


def intervalo_wilson(e, n, z=1.96):
    if n == 0:
        return None
    h = e / n
    centro = (h + z * z / (2 * n)) / (1 + z * z / n)
    margen = z * sqrt(h * (1 - h) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centro - margen), min(1.0, centro + margen)


# Indicadores por candidatura (sección 6) ----------------------------------------

def _promedio(valores):
    return sum(valores) / len(valores) if valores else None


def por_candidatura(discursos):
    """Un diccionario por candidatura con sus cuatro indicadores, ordenado por apellido."""
    grupos = defaultdict(list)
    for d in discursos:
        grupos[d["candidatura_id"]].append(d)
    resultado = []
    for lista in grupos.values():
        n = len(lista)
        intensidades = [d["intensidad"] for d in lista]
        gravedades = [d["gravedad"] for d in lista]
        e3 = sum(1 for d in lista if d["maximo"] == 3)
        e4 = sum(1 for d in lista if d["maximo"] is not None and d["maximo"] >= 4)
        perfil = {}
        for dim in DIMS:
            valores = [d["puntajes"][dim] for d in lista]
            perfil[dim] = {
                "promedio": _promedio(valores),
                "mediana": median(valores),
                "graves": sum(1 for v in valores if v >= UMBRAL_GRAVE),
                "distribucion": [sum(1 for v in valores if v == k) for k in range(5)],
            }
        primero = lista[0]
        resultado.append({
            "candidatura_id": primero["candidatura_id"],
            "candidatura": primero["candidatura"],
            "apellidos": primero["apellidos"],
            "partido": primero["partido"],
            "sigla": primero["sigla"],
            "n": n,
            "nivel": _promedio(intensidades),
            "nivel_ic": intervalo_bootstrap(intensidades),
            "graves": e3 + e4, "graves_3": e3, "graves_4": e4,
            "proporcion": (e3 + e4) / n,
            "proporcion_ic": intervalo_wilson(e3 + e4, n),
            "gravedad": _promedio(gravedades),
            "gravedad_ic": intervalo_bootstrap(gravedades),
            "perfil": perfil,
            "discursos": sorted(lista, key=lambda d: (d["fecha"] is None, d["fecha"] or 0, d["codigo"])),
        })
    return sorted(resultado, key=lambda c: bd._clave_apellido(c["apellidos"]))


def nivel_estandarizado(discursos, candidaturas):
    """Nivel típico con una composición común de tipos de intervención (sección 7.2).

    Usa solo los tipos en que todas las candidaturas comparadas tienen al menos un
    discurso; los pesos son la proporción de cada tipo en el total y se reescalan.
    Devuelve ({candidatura_id: nivel}, tipos usados) o (None, []) si no hay tipos comunes
    o hay menos de dos candidaturas.
    """
    if len(candidaturas) < 2:
        return None, []
    tipos_por_cand = {c["candidatura_id"]: {d["tipo_intervencion"] for d in c["discursos"]} for c in candidaturas}
    comunes = set.intersection(*tipos_por_cand.values())
    if not comunes:
        return None, []
    total = Counter(d["tipo_intervencion"] for d in discursos if d["tipo_intervencion"] in comunes)
    suma = sum(total.values())
    pesos = {k: v / suma for k, v in total.items()}
    niveles = {}
    for c in candidaturas:
        niveles[c["candidatura_id"]] = sum(
            peso * _promedio([d["intensidad"] for d in c["discursos"] if d["tipo_intervencion"] == tipo])
            for tipo, peso in pesos.items()
        )
    return niveles, sorted(comunes)


def composiciones_distintas(candidaturas):
    """True si las candidaturas no tienen la misma mezcla de tipos de intervención."""
    mezclas = set()
    for c in candidaturas:
        cuenta = Counter(d["tipo_intervencion"] for d in c["discursos"])
        mezclas.add(tuple(sorted((k, round(v / c["n"], 3)) for k, v in cuenta.items())))
    return len(mezclas) > 1


# Cobertura y tiempo (sección 7) -------------------------------------------------

def cobertura(discursos):
    fechas = [d["fecha"] for d in discursos if d.get("fecha")]
    return {
        "n": len(discursos),
        "candidaturas": len({d["candidatura_id"] for d in discursos}),
        "desde": min(fechas) if fechas else None,
        "hasta": max(fechas) if fechas else None,
        "sin_fecha": sum(1 for d in discursos if not d.get("fecha")),
        "plataformas": Counter(d.get("plataforma") for d in discursos),
        "tipos": Counter(d.get("tipo_intervencion") for d in discursos),
    }


def resumen_grupo(lista):
    """Nivel típico, episodios graves y conteo de discursos por nivel máximo de un grupo cualquiera."""
    n = len(lista)
    return {
        "n": n,
        "nivel": _promedio([d["intensidad"] for d in lista]),
        "graves": sum(1 for d in lista if d["grave"]),
        "por_nivel": [sum(1 for d in lista if d["maximo"] == k) for k in range(5)],
        "candidaturas": Counter(d["candidatura"] for d in lista),
    }


def agrupar(discursos, campo):
    """{valor del campo: [discursos]}"""
    grupos = defaultdict(list)
    for d in discursos:
        grupos[d.get(campo)].append(d)
    return grupos


def citas_por_dimension(codificacion_id):
    """{dimensión: {"justificacion", "citas": [{"minuto", "texto"}]}} de una codificación."""
    with bd.motor.connect() as c:
        filas = c.execute(
            select(bd.puntuaciones.c.dimension, bd.puntuaciones.c.justificacion,
                   bd.citas.c.minuto, bd.citas.c.texto)
            .outerjoin(bd.citas, bd.citas.c.puntuacion_id == bd.puntuaciones.c.id)
            .where(bd.puntuaciones.c.codificacion_id == codificacion_id)
            .order_by(bd.puntuaciones.c.dimension, bd.citas.c.orden)
        ).all()
    resultado = {}
    for dim, justificacion, minuto, texto in filas:
        entrada = resultado.setdefault(dim, {"justificacion": justificacion, "citas": []})
        if texto:
            entrada["citas"].append({"minuto": minuto, "texto": texto})
    return resultado


def serie_mensual(lista):
    """Nivel típico por mes: [(año, mes, nivel, n)], en orden."""
    meses = defaultdict(list)
    for d in lista:
        if d.get("fecha"):
            meses[(d["fecha"].year, d["fecha"].month)].append(d["intensidad"])
    return [(a, m, _promedio(v), len(v)) for (a, m), v in sorted(meses.items())]
