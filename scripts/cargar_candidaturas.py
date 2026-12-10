"""Carga las candidaturas de una elección desde los archivos básicos de la Registraduría.

Lee CANDIDATOS.TXT y PARTIDOS.TXT (formato de ancho fijo, según
Formato-archivos-basicos.pdf). Puede leer además los archivos de segunda
vuelta, para marcar qué candidaturas pasaron a esa vuelta. No carga la cédula.

Uso (desde la carpeta plataforma):
    python scripts/cargar_candidaturas.py --eleccion "Presidenciales 2026" --tipo Presidencial --anio 2026 \
        --carpeta "<ruta a archivos básicos de primera vuelta>" \
        --carpeta-segunda "<ruta a archivos básicos de segunda vuelta>"

Se puede correr varias veces: actualiza lo que ya existe sin duplicar.
"""

import argparse
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import insert, select, update  # noqa: E402

from nucleo import base_datos as bd  # noqa: E402

PARTICULAS = {"de", "del", "la", "las", "los", "y", "e"}

# Ancho de cada campo de CANDIDATOS.TXT, en orden
CAMPOS_CANDIDATOS = [
    ("corporacion", 3), ("circunscripcion", 1), ("departamento", 2), ("municipio", 3),
    ("comuna", 2), ("partido", 5), ("candidato", 3), ("preferente", 1),
    ("nombres", 50), ("apellidos", 50), ("cedula", 15), ("genero", 1), ("sorteo", 2),
]


def leer_texto(ruta):
    """Los archivos llegan en UTF-8 o en Latin-1, según la vuelta. Se prueba UTF-8 primero."""
    datos = Path(ruta).read_bytes()
    try:
        return datos.decode("utf-8")
    except UnicodeDecodeError:
        return datos.decode("latin-1")


def partir(linea, campos):
    registro, pos = {}, 0
    for nombre, ancho in campos:
        registro[nombre] = linea[pos:pos + ancho].strip()
        pos += ancho
    return registro


def nombre_propio(texto, particulas_al_inicio=False):
    """Mayúscula inicial, con partículas (de, la, del...) en minúscula.

    En los apellidos la partícula va en minúscula incluso al inicio ("de la Espriella").
    """
    palabras = texto.lower().split()
    return " ".join(
        p if (p in PARTICULAS and (i > 0 or particulas_al_inicio)) else p.capitalize()
        for i, p in enumerate(palabras)
    )


def sin_tildes(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn").upper()


def leer_candidatos(carpeta):
    partidos = {}
    for linea in leer_texto(Path(carpeta) / "PARTIDOS.TXT").splitlines():
        if linea.strip():
            partidos[linea[:5]] = linea[5:205].strip()
    candidatos = []
    for linea in leer_texto(Path(carpeta) / "CANDIDATOS.TXT").splitlines():
        if not linea.strip():
            continue
        r = partir(linea, CAMPOS_CANDIDATOS)
        if r["candidato"] == "000":  # cabeceras de lista; no aplica en presidencia
            continue
        candidatos.append({
            "codigo_partido": r["partido"],
            "partido": partidos.get(r["partido"], ""),
            "codigo_candidato": r["candidato"],
            "nombres": nombre_propio(r["nombres"]),
            "apellidos": nombre_propio(r["apellidos"], particulas_al_inicio=True),
            "genero": r["genero"] or None,
        })
    return candidatos


def asignar_siglas(candidatos):
    """Sigla corta y única: inicial del nombre e inicial del primer apellido; si se repite, se alarga."""
    def primer_apellido(c):
        return next((p for p in c["apellidos"].split() if p.lower() not in PARTICULAS), c["apellidos"])

    propuestas = [sin_tildes(c["nombres"][0] + primer_apellido(c)[0]) for c in candidatos]
    for i, c in enumerate(candidatos):
        sigla = propuestas[i]
        if propuestas.count(sigla) > 1:
            sigla = sin_tildes(c["nombres"][0] + primer_apellido(c)[:2])
        c["sigla"] = sigla
    usadas = {}
    for c in candidatos:  # último recurso: número al final
        n = usadas.get(c["sigla"], 0)
        usadas[c["sigla"]] = n + 1
        if n:
            c["sigla"] = f"{c['sigla']}{n + 1}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--eleccion", required=True)
    ap.add_argument("--tipo", required=True)
    ap.add_argument("--anio", type=int, required=True)
    ap.add_argument("--carpeta", required=True)
    ap.add_argument("--carpeta-segunda")
    a = ap.parse_args()

    candidatos = leer_candidatos(a.carpeta)
    asignar_siglas(candidatos)
    # En segunda vuelta el código de candidato cambia (orden en la tarjeta); se identifica por partido
    segunda_partidos = set()
    if a.carpeta_segunda:
        segunda_partidos = {c["codigo_partido"] for c in leer_candidatos(a.carpeta_segunda)}
    bd.crear_tablas()
    with bd.motor.begin() as c:
        eid = c.execute(select(bd.elecciones.c.id).where(bd.elecciones.c.nombre == a.eleccion)).scalar_one_or_none()
        if eid is None:
            eid = c.execute(insert(bd.elecciones).values(nombre=a.eleccion, tipo=a.tipo, anio=a.anio, activa=True)).inserted_primary_key[0]
        for cand in candidatos:
            cand["segunda_vuelta"] = bool(a.carpeta_segunda) and cand["codigo_partido"] in segunda_partidos
            clave = (bd.candidaturas.c.eleccion_id == eid,
                     bd.candidaturas.c.codigo_partido == cand["codigo_partido"],
                     bd.candidaturas.c.codigo_candidato == cand["codigo_candidato"])
            existe = c.execute(select(bd.candidaturas.c.id).where(*clave)).scalar_one_or_none()
            if existe:
                c.execute(update(bd.candidaturas).where(bd.candidaturas.c.id == existe).values(**cand))
            else:
                c.execute(insert(bd.candidaturas).values(eleccion_id=eid, activa=True, **cand))
    print(f"{a.eleccion}: {len(candidatos)} candidaturas cargadas")
    for cand in candidatos:
        marca = " (segunda vuelta)" if cand["segunda_vuelta"] else ""
        print(f"  {cand['sigla']:<5} {cand['nombres']} {cand['apellidos']}, {cand['partido']}{marca}")


if __name__ == "__main__":
    main()
