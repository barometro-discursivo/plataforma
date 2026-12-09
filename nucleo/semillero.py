"""Ejemplos codificados por el semillero: lectura de la matriz de Excel y carga en la base.

La matriz no dice quién codificó, así que las codificaciones quedan a nombre del
"Codificador no identificado" y se marcan como terminadas. Cada discurso guarda en
sus comentarios el identificador que tenía en la matriz, para no cargarlo dos veces.

Como el formato del Excel puede variar, las columnas de texto libre (etapa, tipo,
plataforma, métrica, material, estado) se traducen a las listas cerradas con reglas
simples. Conviene revisar el resultado en el panel después de cargar.

Las codificaciones del semillero son confidenciales: nunca van al repositorio, que es
público. Para la versión publicada se entregan en una variable secreta
(BAROMETRO_PRUEBA_EJEMPLOS), que se genera con scripts/importar_matriz_semillero.py.
"""

import base64
import gzip
import json
import re
import unicodedata
from datetime import date, datetime

from sqlalchemy import select

from nucleo import base_datos as bd

MARCA_ORIGEN = "ID en la matriz del semillero:"
CAMPOS_FECHA = ("fecha", "metrica_fecha_consulta")


# Traducción de texto libre a listas cerradas ----------------------------------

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



# Lectura de la matriz ------------------------------------------------------------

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



def leer_matriz(archivo, candidaturas):
    """Lee la matriz y devuelve (registros, omitidos). Cada registro tiene la sigla de la
    candidatura, los datos del discurso y, si fue puntuado, su codificación."""
    import openpyxl  # solo se necesita para leer el Excel

    libro = openpyxl.load_workbook(archivo, data_only=True)
    registro = leer_hoja(libro["1_Registro"])
    analisis = {str(f[0]).strip(): f for f in leer_hoja(libro["2_Analisis_ACD"])}
    registros, omitidos = [], []
    for r in registro:
        id_matriz = str(r[0]).strip()
        cand = buscar_candidatura(r[1], candidaturas)
        if cand is None:
            omitidos.append(f"{id_matriz} (candidatura no encontrada: {r[1]})")
            continue
        an = analisis.get(id_matriz, {})
        tipo_m, valor_m, exactitud_m = metrica(r[10], r[11])
        mat = material(r[9])
        discurso = {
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
            "comentarios": f"{MARCA_ORIGEN} {id_matriz}." + (f" {texto(r[16])}" if texto(r[16]) else ""),
        }
        codificacion = None
        if any(isinstance(an.get(col), (int, float)) for col in (6, 8, 10, 12)):
            fragmentos = citas_de(an.get(3))
            puntuaciones = {}
            for d, col_p, col_j in zip("RDLG", (6, 8, 10, 12), (7, 9, 11, 13)):
                valor = an.get(col_p)
                puntaje = int(valor) if isinstance(valor, (int, float)) else None
                puntuaciones[d] = {"puntaje": puntaje, "justificacion": texto(an.get(col_j)),
                                   "citas": fragmentos if puntaje else []}
            codificacion = {
                "plano_texto": texto(an.get(3)),
                "plano_discursivo": texto(an.get(4)),
                "plano_social": texto(an.get(5)),
                "confianza": confianza(an.get(15)),
                "comentarios": texto(an.get(15)),
                "puntuaciones": puntuaciones,
            }
        registros.append({"id_matriz": id_matriz, "sigla": cand["sigla"], "discurso": discurso,
                          "codificacion": codificacion})
    return registros, omitidos


# Carga en la base ----------------------------------------------------------------

def cargar(registros, eleccion_id):
    """Guarda los registros en la base. Omite los que ya estaban. Devuelve [(id_matriz, código, estado)]."""
    candidaturas = {c["sigla"]: c for c in bd.candidaturas_de(eleccion_id)}
    no_identificado = bd.usuario_no_identificado()
    resultado = []
    for reg in registros:
        with bd.motor.connect() as c:
            ya = c.execute(select(bd.discursos.c.id).where(
                bd.discursos.c.comentarios.like(f"%{MARCA_ORIGEN} {reg['id_matriz']}.%"))).first()
        cand = candidaturas.get(reg["sigla"])
        if ya or cand is None:
            resultado.append((reg["id_matriz"], None, "ya cargado" if ya else "candidatura no encontrada"))
            continue
        did = bd.guardar_discurso({**reg["discurso"], "eleccion_id": eleccion_id, "candidatura_id": cand["id"]},
                                  no_identificado)
        if reg["codificacion"]:
            bd.guardar_codificacion(did, no_identificado, reg["codificacion"], enviar=True)
        else:
            # Sin codificación: queda sin encargado para que la administración lo asigne
            with bd.motor.begin() as c:
                c.execute(bd.asignaciones.delete().where(bd.asignaciones.c.discurso_id == did))
        resultado.append((reg["id_matriz"], bd.obtener_discurso(did)["codigo"],
                          "codificado" if reg["codificacion"] else "solo registro"))
    return resultado


# Variable secreta para la versión publicada ---------------------------------------

def a_variable(registros):
    """Comprime los registros en un texto para pegar en una variable secreta."""
    def serial(v):
        return v.isoformat() if isinstance(v, (date, datetime)) else v
    datos = json.dumps(registros, default=serial, ensure_ascii=False).encode("utf-8")
    return base64.b64encode(gzip.compress(datos, 9)).decode("ascii")


VARIABLE_EJEMPLOS = "BAROMETRO_PRUEBA_EJEMPLOS"
TAMANO_TROZO = 2000  # Posit no acepta variables mucho más largas


def a_variables(registros):
    """Reparte el texto en trozos: BAROMETRO_PRUEBA_EJEMPLOS, ..._2, ..._3, etc."""
    texto = a_variable(registros)
    trozos = [texto[i:i + TAMANO_TROZO] for i in range(0, len(texto), TAMANO_TROZO)]
    return {VARIABLE_EJEMPLOS + ("" if n == 1 else f"_{n}"): t for n, t in enumerate(trozos, 1)}


def texto_de_entorno(entorno):
    """Une los trozos de las variables de ejemplos en el orden correcto."""
    texto, n = (entorno.get(VARIABLE_EJEMPLOS) or "").strip(), 2
    while entorno.get(f"{VARIABLE_EJEMPLOS}_{n}"):
        texto += entorno[f"{VARIABLE_EJEMPLOS}_{n}"].strip()
        n += 1
    return texto


def desde_variable(texto_variable):
    registros = json.loads(gzip.decompress(base64.b64decode(texto_variable)).decode("utf-8"))
    for reg in registros:
        for campo in CAMPOS_FECHA:
            if reg["discurso"].get(campo):
                reg["discurso"][campo] = date.fromisoformat(reg["discurso"][campo])
    return registros
