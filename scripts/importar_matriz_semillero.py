"""Importa la matriz de codificación del semillero (Excel) a la base de datos.

Lee la hoja 1_Registro (ficha de cada discurso) y la hoja 2_Analisis_ACD
(planos, puntuaciones y justificaciones). Las codificaciones quedan a nombre
del "Codificador no identificado", porque la matriz no indica quién codificó,
y se marcan como codificadas. Cada discurso conserva en sus comentarios el
identificador que tenía en la matriz.

Como el formato del Excel puede variar, las columnas de texto libre (etapa,
tipo, plataforma, métrica, material, estado) se traducen a las listas
cerradas de la plataforma con reglas simples. Conviene revisar el resultado
en el panel después de importar.

Uso (desde la carpeta plataforma):
    python scripts/importar_matriz_semillero.py --archivo "<ruta al Excel>" --eleccion "Presidencial 2026"

Se puede correr varias veces: los discursos ya importados (mismo identificador
de la matriz) se omiten.
"""

import argparse
import re
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import openpyxl  # noqa: E402
from sqlalchemy import insert, select  # noqa: E402

from nucleo import base_datos as bd  # noqa: E402

MARCA_ORIGEN = "ID en la matriz del semillero:"


def normal(texto):
    texto = str(texto or "").lower()
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def como_fecha(valor):
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    return None


def texto(valor):
    if valor is None:
        return None
    v = str(valor).strip()
    return v or None


# Traducción de texto libre a listas cerradas ----------------------------------

def etapa(t):
    t = normal(t)
    if "precandidatura" in t or "inscripcion" in t:
        return "precandidatura"
    if "entre vueltas" in t:
        return "entre_vueltas"
    if "segunda" in t:
        return "segunda_vuelta"
    if "primera vuelta" in t or "campana" in t or "cierre" in t or "vispera" in t:
        return "primera_vuelta"
    return "por_verificar"


def tipo_intervencion(t):
    t = normal(t)
    for clave, palabras in [
        ("debate", ["debate"]),
        ("entrevista", ["entrevista", "conversacion", "transmision en vivo"]),
        ("publicacion_red", ["publicacion"]),
        ("video", ["video"]),
        ("discurso_publico", ["discurso"]),
        ("alocucion", ["alocucion"]),
        ("comunicado", ["comunicado"]),
        ("audio", ["audio"]),
    ]:
        if any(p in t for p in palabras):
            return clave
    return "otro"


def plataforma(t):
    t = " " + normal(t) + " "
    candidatos = {
        "youtube": "youtube", "kick": "kick", "tiktok": "tiktok", "instagram": "instagram",
        "facebook": "facebook", " x ": "x", "x (": "x", "television": "television", "radio": "radio",
    }
    posiciones = [(t.find(k), v) for k, v in candidatos.items() if k in t]
    return min(posiciones)[1] if posiciones else "otra"


def metrica(tipo_texto, valor):
    """Devuelve (tipo, valor, exactitud)."""
    t = normal(tipo_texto)
    if valor is None or "no disponible" in normal(valor):
        return "no_disponible", None, None
    if isinstance(valor, (int, float)):
        numero, exactitud = int(valor), "exacta"
    else:
        digitos = re.sub(r"[^\d]", "", str(valor).split(";")[0].split("(")[0])
        if not digitos:
            return "no_disponible", None, None
        numero, exactitud = int(digitos), "aproximada"
    if "simultane" in t or "conectad" in t:
        tipo = "audiencia_simultanea"
    elif "interaccion" in t:
        tipo = "interacciones"
    elif "audiencia estimada" in t:
        tipo = "audiencia_medio"
    else:
        tipo = "reproducciones"
    return tipo, numero, exactitud


def material(t):
    t = normal(t)
    if "fragmento" in t or "citas" in t:
        return "fragmentos"
    if t.startswith("si"):
        return "completo"
    if "metadatos" in t or "no disponible" in t or "descripcion" in t:
        return "solo_descripcion"
    return "parcial"


def estado(cumple, justificacion, observaciones):
    """Respeta lo que anotó el semillero: si lo designó como caso ilustrativo, queda ilustrativo.
    Los demás entran con la selección pendiente, y la administración decide en la plataforma."""
    todo = normal(f"{cumple} {justificacion} {observaciones}")
    if "ilustrativ" in todo:
        return "ilustrativo"
    return "pendiente"


def citas_de(texto_plano):
    """Fragmentos entre comillas («...», “...” o "...") del texto del plano textual."""
    if not texto_plano:
        return []
    hallados = re.findall(r"«([^»]+)»|“([^”]+)”|\"([^\"]+)\"", str(texto_plano))
    return [{"minuto": None, "texto": next(x for x in h if x)} for h in hallados]


def confianza(notas):
    n = normal(notas)
    if "baja confianza" in n or "confianza baja" in n:
        return "baja"
    if "confianza media" in n:
        return "media"
    if "confianza alta" in n:
        return "alta"
    return None


# Importación -------------------------------------------------------------------

def leer_hoja(ws, fila_encabezado=4):
    encabezados = [c.value for c in ws[fila_encabezado]]
    filas = []
    for fila in ws.iter_rows(min_row=fila_encabezado + 1, values_only=True):
        if not fila or not fila[0] or not str(fila[0]).strip():
            continue
        if str(fila[0]).strip().upper().startswith("NOTA"):  # notas del instrumento, no discursos
            continue
        filas.append(dict(zip(range(len(encabezados)), fila)))
    return filas


def buscar_candidatura(nombre, candidaturas):
    partes = normal(nombre).split()
    for c in candidaturas:
        completo = normal(f"{c['nombres']} {c['apellidos']}")
        if all(p in completo.split() for p in partes):
            return c
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--archivo", required=True)
    ap.add_argument("--eleccion", required=True)
    a = ap.parse_args()

    bd.crear_tablas()
    eleccion = next((e for e in bd.elecciones_activas() if e["nombre"] == a.eleccion), None)
    if eleccion is None:
        sys.exit(f"No existe la elección {a.eleccion!r}. Cargue primero las candidaturas.")
    candidaturas = bd.candidaturas_de(eleccion["id"])
    no_identificado = bd.usuario_no_identificado()

    libro = openpyxl.load_workbook(a.archivo, data_only=True)
    registro = leer_hoja(libro["1_Registro"])
    analisis = {str(f[0]).strip(): f for f in leer_hoja(libro["2_Analisis_ACD"])}

    importados, omitidos = 0, []
    for r in registro:
        id_matriz = str(r[0]).strip()
        with bd.motor.connect() as c:
            ya = c.execute(select(bd.discursos.c.id).where(
                bd.discursos.c.comentarios.like(f"%{MARCA_ORIGEN} {id_matriz}.%"))).first()
        if ya:
            omitidos.append(f"{id_matriz} (ya importado)")
            continue
        cand = buscar_candidatura(r[1], candidaturas)
        if cand is None:
            omitidos.append(f"{id_matriz} (candidatura no encontrada: {r[1]})")
            continue
        an = analisis.get(id_matriz, {})
        tipo_m, valor_m, exactitud_m = metrica(r[10], r[11])
        mat = material(r[9])
        comentarios = f"{MARCA_ORIGEN} {id_matriz}." + (f" {texto(r[16])}" if texto(r[16]) else "")
        datos = {
            "eleccion_id": eleccion["id"],
            "candidatura_id": cand["id"],
            "fecha": como_fecha(r[2]),
            "etapa": etapa(r[3]),
            "tipo_intervencion": tipo_intervencion(r[4]),
            "plataforma": plataforma(r[5]),
            "url": texto(r[6]),
            "fuente_cuenta": texto(r[7]),
            "contexto": texto(r[8]),
            "transcripcion": texto(an.get(3)) if mat != "solo_descripcion" else None,
            "metrica_tipo": tipo_m,
            "metrica_valor": valor_m,
            "metrica_exactitud": exactitud_m,
            "metrica_fecha_consulta": como_fecha(r[12]) if valor_m is not None else None,
            "material": mat,
            "estado": estado(r[13], r[14], r[16]),
            "justificacion_inclusion": texto(r[14]),
            "comentarios": comentarios,
        }
        did = bd.guardar_discurso(datos, no_identificado)

        puntajes = {d: an.get(col) for d, col in zip("RDLG", (6, 8, 10, 12))}
        if any(isinstance(v, (int, float)) for v in puntajes.values()):
            fragmentos = citas_de(an.get(3))
            puntuaciones = {}
            for d, col_p, col_j in zip("RDLG", (6, 8, 10, 12), (7, 9, 11, 13)):
                valor = an.get(col_p)
                puntaje = int(valor) if isinstance(valor, (int, float)) else None
                puntuaciones[d] = {
                    "puntaje": puntaje,
                    "justificacion": texto(an.get(col_j)),
                    "citas": fragmentos if puntaje else [],
                }
            bd.guardar_codificacion(did, no_identificado, {
                "plano_texto": texto(an.get(3)),
                "plano_discursivo": texto(an.get(4)),
                "plano_social": texto(an.get(5)),
                "confianza": confianza(an.get(15)),
                "comentarios": texto(an.get(15)),
                "puntuaciones": puntuaciones,
            }, enviar=True)
        else:
            # Sin codificación: queda sin encargado para que la administración lo asigne
            with bd.motor.begin() as c:
                c.execute(bd.asignaciones.delete().where(bd.asignaciones.c.discurso_id == did))
        importados += 1
        codigo = bd.obtener_discurso(did)["codigo"]
        print(f"  {id_matriz:<26} -> {codigo}  {'codificado' if any(isinstance(v, (int, float)) for v in puntajes.values()) else 'solo registro'}")

    print(f"Importados: {importados}.")
    for o in omitidos:
        print(f"  Omitido: {o}")


if __name__ == "__main__":
    main()
