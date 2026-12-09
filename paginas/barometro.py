"""Barómetro: resultados por candidatura.

Tres vistas:
- panorama: cobertura, una fila por candidatura (nivel típico, discursos uno por
  uno, episodios graves, gravedad típica) y la evolución en el tiempo;
- candidatura: sus indicadores, el perfil por dimensión, la composición y sus discursos;
- ficha: un discurso con sus puntuaciones, justificaciones y citas.

Los cálculos están en nucleo/indicadores.py. Solo entran los discursos en estado
"incluido". En la versión de prueba y en el modo desarrollo se muestra una vista
previa que incluye también los pendientes e ilustrativos, con un aviso visible.
"""

from datetime import date, timedelta

from shiny import reactive, render, ui

from nucleo import catalogos as cat
from nucleo import indicadores as ind
from paginas.equipo import MODO_DESARROLLO, MODO_PRUEBA, PANEL_ACTIVO

VISTA_PREVIA = MODO_PRUEBA or MODO_DESARROLLO
ESTADOS_QUE_ENTRAN = ("incluido", "pendiente", "ilustrativo") if VISTA_PREVIA else ("incluido",)
# En la vista previa, la audiencia se ordena con los pocos discursos que haya (al menos dos comparables)
MINIMO_AUDIENCIA = 2 if VISTA_PREVIA else ind.MINIMO_AUDIENCIA

NOMBRE_DIM = {d["codigo"]: d["nombre"] for d in cat.DIMENSIONES}
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
HITOS = [(date.fromisoformat(f), nombre) for f, nombre in cat.HITOS_ELECTORALES]

AVISO_VISTA_PREVIA = (
    "Vista previa con los ejemplos de prueba. Incluye discursos en estado pendiente e "
    "ilustrativo, que en la versión definitiva no entran a los indicadores. Sirve para ver "
    "cómo se presentarán los resultados; no son resultados del Barómetro."
)

_memoria = {}


# Formato ---------------------------------------------------------------------

def num(x, decimales=2):
    return "Sin dato" if x is None else f"{x:.{decimales}f}".replace(".", ",")


def pct(x):
    return f"{x * 100:.0f} %".replace(".", ",")


def fecha(f):
    return f.strftime("%d/%m/%Y") if f else "Sin fecha exacta"


def intervalo(ic, decimales=2, porcentaje=False):
    if ic is None:
        return "Sin intervalo: hace falta más de un discurso"
    a, b = ic
    if porcentaje:
        return f"IC 95 %: {pct(a)} a {pct(b)}"
    return f"IC 95 %: {num(a, decimales)} a {num(b, decimales)}"


def etiqueta(catalogo, clave):
    return catalogo.get(clave, "Sin dato") if clave else "Sin dato"


def dato(titulo, valor):
    """Fila de la ficha; si no hay dato, no se muestra."""
    if valor in (None, ""):
        return None
    return ui.tags.div(ui.tags.dt(titulo), ui.tags.dd(valor))


def accion(vista, ident=0):
    return ("Shiny.setInputValue('bar_ir', {vista: '%s', id: %d, t: Date.now()}, {priority: 'event'})"
            % (vista, ident))


# Datos -----------------------------------------------------------------------

def datos_base(firma):
    """Discursos que entran, con audiencia y gravedad. Se recalcula solo si cambian los datos."""
    clave = ("base", firma)
    if clave not in _memoria:
        discursos, por_adjudicar = ind.discursos_codificados(ESTADOS_QUE_ENTRAN)
        calculados = ind.asignar_audiencia(discursos, MINIMO_AUDIENCIA)
        _memoria.clear()
        _memoria[clave] = (discursos, por_adjudicar, calculados)
    return _memoria[clave]


def resultados(firma, etapa, plataforma, tipo):
    clave = ("res", firma, etapa, plataforma, tipo)
    if clave not in _memoria:
        discursos, por_adjudicar, calculados = datos_base(firma)
        lista = [d for d in discursos
                 if (not etapa or d.get("etapa") == etapa)
                 and (not plataforma or d.get("plataforma") == plataforma)
                 and (not tipo or d.get("tipo_intervencion") == tipo)]
        cands = ind.por_candidatura(lista)
        estandar, tipos_comunes = ind.nivel_estandarizado(lista, cands)
        _memoria[clave] = {
            "discursos": lista, "candidaturas": cands, "cobertura": ind.cobertura(lista),
            "estandar": estandar if estandar and ind.composiciones_distintas(cands) else None,
            "tipos_comunes": tipos_comunes, "por_adjudicar": por_adjudicar,
            "audiencia_calculada": sum(1 for d in lista if d["audiencia_calculada"]),
        }
    return _memoria[clave]


# Piezas gráficas ---------------------------------------------------------------

def regla(valor, ic=None, estandar=None, ancho=240):
    """Escala de 0 a 4 con el punto del nivel típico y la línea de su intervalo."""
    x = lambda v: 12 + v * (ancho - 24) / 4
    partes = [f'<line x1="{x(0)}" y1="14" x2="{x(4)}" y2="14" class="regla-eje"/>']
    for k in range(5):
        partes.append(f'<line x1="{x(k)}" y1="10" x2="{x(k)}" y2="18" class="regla-marca"/>'
                      f'<text x="{x(k)}" y="32" class="regla-texto">{k}</text>')
    if ic:
        partes.append(f'<line x1="{x(ic[0])}" y1="14" x2="{x(ic[1])}" y2="14" class="regla-intervalo"/>')
    if estandar is not None:
        xe = x(estandar)
        partes.append(f'<path d="M{xe} 6 L{xe + 7} 14 L{xe} 22 L{xe - 7} 14 Z" class="regla-estandar"/>')
    if valor is not None:
        partes.append(f'<circle cx="{x(valor)}" cy="14" r="6" class="regla-punto"/>')
    return ui.HTML(f'<svg viewBox="0 0 {ancho} 36" width="{ancho}" height="36" role="img" '
                   f'aria-label="Nivel típico {num(valor)} en una escala de 0 a 4">{"".join(partes)}</svg>')


def cuadrito(d):
    texto = (f"{d['codigo']}, {fecha(d.get('fecha'))}. Nivel máximo {d['maximo']}, "
             f"intensidad {num(d['intensidad'])}. Clic para ver la ficha.")
    return ui.tags.button(type="button", class_=f"cuadrito nivel-{d['maximo']}", title=texto,
                          **{"aria-label": texto}, onclick=accion("ficha", d["id"]))


def tira(discursos):
    return ui.tags.div(*[cuadrito(d) for d in discursos], class_="tira")


def leyenda_niveles(texto="Cada cuadro es un discurso, según su nivel más alto en las cuatro dimensiones:"):
    return ui.tags.div(
        ui.tags.span(texto),
        *[ui.tags.span(ui.tags.span(class_=f"cuadrito muestra nivel-{k}"), f" {k}", class_="leyenda-item")
          for k in range(5)],
        ui.tags.span("Los niveles 3 y 4 son episodios graves.", class_="leyenda-nota"),
        class_="leyenda",
    )


def barra_distribucion(distribucion):
    total = sum(distribucion)
    segmentos = []
    for k, cuenta in enumerate(distribucion):
        if cuenta:
            segmentos.append(ui.tags.span(str(cuenta), class_=f"segmento nivel-{k}",
                                          style=f"width: {100 * cuenta / total:.2f}%",
                                          title=f"Nivel {k}: {cuenta} de {total} discursos"))
    return ui.tags.div(*segmentos, class_="distribucion")


def _inicio_mes(f):
    return date(f.year, f.month, 1)


def _fin_mes(f):
    siguiente = date(f.year + (f.month == 12), f.month % 12 + 1, 1)
    return siguiente - timedelta(days=1)


def ventana(discursos):
    fechas = [d["fecha"] for d in discursos if d.get("fecha")] + [h[0] for h in HITOS]
    return _inicio_mes(min(fechas)), _fin_mes(max(fechas))


def grafico_tiempo(lista, desde, hasta, nombres_hitos=True, ancho=880, alto=150):
    """Intensidad de cada discurso en el tiempo y el nivel típico de cada mes (escalones)."""
    izq, der, arriba, abajo = 34, 12, 22, 26
    dias = max((hasta - desde).days, 1)
    x = lambda f: izq + (f - desde).days * (ancho - izq - der) / dias
    y = lambda v: arriba + (4 - v) * (alto - arriba - abajo) / 4
    p = []
    for k in (0, 2, 4):
        p.append(f'<line x1="{izq}" y1="{y(k)}" x2="{ancho - der}" y2="{y(k)}" class="t-guia"/>'
                 f'<text x="{izq - 8}" y="{y(k) + 4}" class="t-eje" text-anchor="end">{k}</text>')
    mes = desde
    while mes <= hasta:
        p.append(f'<text x="{x(mes) + 3}" y="{alto - 8}" class="t-eje">{MESES[mes.month - 1]} {mes.year}</text>'
                 f'<line x1="{x(mes)}" y1="{alto - abajo}" x2="{x(mes)}" y2="{alto - abajo + 5}" class="t-guia"/>')
        mes = _fin_mes(mes) + timedelta(days=1)
    for f, nombre in HITOS:
        if desde <= f <= hasta:
            p.append(f'<line x1="{x(f)}" y1="{arriba - 4}" x2="{x(f)}" y2="{alto - abajo}" class="t-hito"/>')
            if nombres_hitos:
                # El nombre va a la izquierda de la línea, salvo que no quepa
                cerca_del_borde = x(f) < izq + 160
                p.append(f'<text x="{x(f) + (4 if cerca_del_borde else -4)}" y="{arriba - 8}" class="t-hito-texto" '
                         f'text-anchor="{"start" if cerca_del_borde else "end"}">{nombre}</text>')
    for a, m, nivel, n in ind.serie_mensual(lista):
        inicio = max(date(a, m, 1), desde)
        fin = min(_fin_mes(date(a, m, 1)), hasta)
        p.append(f'<line x1="{x(inicio)}" y1="{y(nivel)}" x2="{x(fin)}" y2="{y(nivel)}" class="t-nivel">'
                 f'<title>Nivel típico de {MESES[m - 1]} {a}: {num(nivel)} ({n} discursos)</title></line>')
    for d in lista:
        if d.get("fecha"):
            p.append(f'<circle cx="{x(d["fecha"])}" cy="{y(d["intensidad"])}" r="5" '
                     f'class="t-punto nivel-{d["maximo"]}" onclick="{accion("ficha", d["id"])}">'
                     f'<title>{d["codigo"]}, {fecha(d["fecha"])}: intensidad {num(d["intensidad"])}</title></circle>')
    return ui.HTML(f'<svg viewBox="0 0 {ancho} {alto}" class="grafico-tiempo" role="img" '
                   f'aria-label="Intensidad de los discursos en el tiempo">{"".join(p)}</svg>')


# Vistas ------------------------------------------------------------------------

def nota_gravedad(r):
    total = len(r["discursos"])
    calc = r["audiencia_calculada"]
    if calc == total:
        return None
    return ui.tags.p(
        f"La gravedad típica se calcula, por ahora, con la audiencia comparada de {calc} de {total} "
        "discursos; los demás toman el valor central de audiencia (0,5). A medida que se analicen más "
        "discursos por plataforma, reflejará mejor la audiencia real de cada uno.",
        class_="nota-grafico",
    )


def frase_cobertura(cob, con_candidaturas=True):
    plataformas = ", ".join(f"{etiqueta(cat.PLATAFORMAS, k)} ({v})" for k, v in cob["plataformas"].most_common())
    tipos = ", ".join(f"{etiqueta(cat.TIPOS_INTERVENCION, k).lower()} ({v})" for k, v in cob["tipos"].most_common())
    periodo = (f"entre el {fecha(cob['desde'])} y el {fecha(cob['hasta'])}" if cob["desde"] else "sin fechas")
    return ui.tags.div(
        ui.tags.p(
            ui.tags.strong(f"{cob['n']} discurso{'s' if cob['n'] != 1 else ''}"),
            *([" de ", ui.tags.strong(f"{cob['candidaturas']} candidaturas" if cob["candidaturas"] != 1
                                      else "1 candidatura")] if con_candidaturas else []),
            f", publicado{'s' if cob['n'] != 1 else ''} {periodo}.",
            class_="cobertura-principal",
        ),
        ui.tags.p(f"Plataformas: {plataformas}. Tipos de intervención: {tipos}.", class_="cobertura-detalle"),
        class_="cobertura",
    )


def fila_candidatura(c, estandar):
    nivel_est = estandar.get(c["candidatura_id"]) if estandar else None
    return ui.tags.div(
        ui.tags.div(
            ui.tags.button(c["candidatura"], type="button", class_="nombre-candidatura",
                           onclick=accion("candidatura", c["candidatura_id"])),
            ui.tags.span(c["partido"], class_="partido"),
            ui.tags.span(f"{c['n']} discurso{'s' if c['n'] != 1 else ''}", class_="n-discursos"),
            class_="col-nombre",
        ),
        ui.tags.div(
            regla(c["nivel"], c["nivel_ic"], nivel_est),
            ui.tags.span(ui.tags.strong(num(c["nivel"])),
                         f" · ajustado {num(nivel_est)}" if nivel_est is not None else "",
                         class_="valor"),
            class_="col-nivel",
        ),
        ui.tags.div(tira(c["discursos"]), class_="col-tira"),
        ui.tags.div(
            ui.tags.span(ui.tags.strong(str(c["graves"])), f" de {c['n']} ({pct(c['proporcion'])})"),
            ui.tags.span(f"nivel 3: {c['graves_3']} · nivel 4: {c['graves_4']}", class_="sub"),
            class_="col-graves",
        ),
        ui.tags.div(ui.tags.strong(num(c["gravedad"])), class_="col-gravedad"),
        class_="fila-panorama",
    )


def vista_panorama(r, ajuste):
    cands = r["candidaturas"]
    estandar = r["estandar"] if ajuste else None
    encabezado = ui.tags.div(
        ui.tags.div("Candidatura", class_="col-nombre"),
        ui.tags.div("Nivel típico (0 a 4)", class_="col-nivel"),
        ui.tags.div("Discursos analizados", class_="col-tira"),
        ui.tags.div("Episodios graves", class_="col-graves"),
        ui.tags.div("Gravedad típica", class_="col-gravedad"),
        class_="fila-panorama encabezado-panorama",
    )
    desde, hasta = ventana(r["discursos"])
    tiempo = [
        ui.tags.div(
            ui.tags.h3(c["candidatura"], class_="titulo-tiempo"),
            grafico_tiempo(c["discursos"], desde, hasta, nombres_hitos=(i == 0)),
            class_="bloque-tiempo",
        )
        for i, c in enumerate(cands)
    ]
    nota_ajuste = None
    if ajuste and not estandar:
        nota_ajuste = ui.tags.p(
            "El ajuste se aplica cuando hay dos o más candidaturas con distinta mezcla de tipos de "
            "intervención y al menos un tipo en común.", class_="nota-grafico")
    if estandar:
        tipos = ", ".join(etiqueta(cat.TIPOS_INTERVENCION, t).lower() for t in r["tipos_comunes"])
        nota_ajuste = ui.tags.p(
            "El rombo es el nivel típico ajustado: el que tendría cada candidatura con la misma mezcla "
            f"de tipos de intervención. Se calcula con los tipos que todas comparten ({tipos}).",
            class_="nota-grafico")
    return ui.TagList(
        frase_cobertura(r["cobertura"]),
        ui.tags.h2("Panorama por candidatura"),
        ui.tags.div(encabezado, *[fila_candidatura(c, estandar) for c in cands], class_="panorama"),
        leyenda_niveles(),
        ui.tags.p(
            "El punto es el nivel típico (promedio de la intensidad de los discursos) y la línea, su "
            "intervalo de confianza de 95 %; con pocos discursos la línea es larga. La gravedad típica "
            "(de 0 a 6) pondera la intensidad por la audiencia que tuvo cada discurso. Clic en una candidatura para "
            "ver su detalle o en un cuadro para ver el discurso.",
            class_="nota-grafico"),
        nota_ajuste,
        nota_gravedad(r),
        ui.tags.h2("Evolución en el tiempo"),
        ui.tags.p(
            "Cada punto es un discurso, a la altura de su intensidad. La línea horizontal es el nivel "
            "típico de cada mes. Las líneas verticales marcan las jornadas electorales.",
            class_="nota-grafico antes"),
        *tiempo,
    )


def tabla_discursos(lista):
    filas = []
    for d in lista:
        perfil = ui.tags.span(*[ui.tags.span(str(d["puntajes"][k]), class_=f"mini nivel-{d['puntajes'][k]}",
                                             title=f"{NOMBRE_DIM[k]}: {d['puntajes'][k]}")
                                for k in ind.DIMS], class_="perfil-mini")
        filas.append(ui.tags.tr(
            ui.tags.td(d["codigo"]),
            ui.tags.td(fecha(d.get("fecha"))),
            ui.tags.td(etiqueta(cat.TIPOS_INTERVENCION, d.get("tipo_intervencion"))),
            ui.tags.td(etiqueta(cat.PLATAFORMAS, d.get("plataforma"))),
            ui.tags.td(perfil),
            ui.tags.td(num(d["intensidad"]), class_="numero"),
            ui.tags.td(num(d["gravedad"]), class_="numero"),
            ui.tags.td(ui.tags.button("Ver ficha", type="button", class_="btn-tabla",
                                      onclick=accion("ficha", d["id"]))),
        ))
    return ui.tags.table(
        ui.tags.thead(ui.tags.tr(
            ui.tags.th("Código"), ui.tags.th("Fecha"), ui.tags.th("Tipo"), ui.tags.th("Plataforma"),
            ui.tags.th(ui.tags.span("R D L G", title="Reconocimiento, Deliberación, Legitimidad, Dignidad")),
            ui.tags.th("Intensidad", class_="numero"), ui.tags.th("Gravedad", class_="numero"), ui.tags.th(""),
        )),
        ui.tags.tbody(*filas),
        class_="tabla-barometro",
    )


def vista_candidatura(r, cid):
    c = next((x for x in r["candidaturas"] if x["candidatura_id"] == cid), None)
    if c is None:
        return ui.tags.p("Esta candidatura no tiene discursos con los filtros elegidos.", class_="ayuda")
    perfil = []
    for k in ind.DIMS:
        p = c["perfil"][k]
        perfil.append(ui.tags.div(
            ui.tags.div(ui.tags.span(k, class_=f"codigo dim-{k.lower()}"), " ", NOMBRE_DIM[k], class_="perfil-nombre"),
            barra_distribucion(p["distribucion"]),
            ui.tags.div(num(p["promedio"]), class_="numero"),
            ui.tags.div(num(p["mediana"], 1), class_="numero"),
            ui.tags.div(str(p["graves"]), class_="numero"),
            class_="fila-perfil",
        ))
    cob = ind.cobertura(c["discursos"])
    desde, hasta = ventana(c["discursos"])
    return ui.TagList(
        ui.tags.button("Volver al panorama", type="button", class_="btn-secundario btn-volver",
                       onclick=accion("panorama")),
        ui.tags.h2(c["candidatura"], class_="titulo-candidatura"),
        ui.tags.p(c["partido"], class_="partido-grande"),
        frase_cobertura(cob, con_candidaturas=False),
        ui.tags.div(
            ui.tags.div(
                ui.tags.h3("Nivel típico"),
                ui.tags.p(ui.tags.strong(num(c["nivel"]), class_="cifra"), " de 4"),
                regla(c["nivel"], c["nivel_ic"]),
                ui.tags.p(intervalo(c["nivel_ic"]), class_="sub"),
                ui.tags.p("Intensidad habitual de sus discursos.", class_="sub"),
                class_="indicador",
            ),
            ui.tags.div(
                ui.tags.h3("Episodios graves"),
                ui.tags.p(ui.tags.strong(str(c["graves"]), class_="cifra"),
                          f" de {c['n']} discursos ({pct(c['proporcion'])})"),
                ui.tags.p(f"Nivel 3: {c['graves_3']}. Nivel 4: {c['graves_4']}.", class_="sub"),
                ui.tags.p(intervalo(c["proporcion_ic"], porcentaje=True), class_="sub"),
                ui.tags.p("Discursos con alguna dimensión en 3 o 4.", class_="sub"),
                class_="indicador",
            ),
            ui.tags.div(
                ui.tags.h3("Gravedad típica"),
                ui.tags.p(ui.tags.strong(num(c["gravedad"]), class_="cifra"), " de 6"),
                ui.tags.p(intervalo(c["gravedad_ic"]), class_="sub"),
                ui.tags.p("Intensidad ponderada por la audiencia de cada discurso.", class_="sub"),
                class_="indicador",
            ),
            class_="indicadores",
        ),
        nota_gravedad({"discursos": c["discursos"],
                       "audiencia_calculada": sum(1 for d in c["discursos"] if d["audiencia_calculada"])}),
        ui.tags.h2("Perfil por dimensión"),
        ui.tags.div(
            ui.tags.div(ui.tags.div("Dimensión"), ui.tags.div("Discursos por nivel (0 a 4)"),
                        ui.tags.div("Promedio", class_="numero"), ui.tags.div("Mediana", class_="numero"),
                        ui.tags.div("En 3 o 4", class_="numero"), class_="fila-perfil encabezado-perfil"),
            *perfil,
            class_="perfil",
        ),
        leyenda_niveles("Tono de cada nivel:"),
        ui.tags.h2("Evolución en el tiempo"),
        grafico_tiempo(c["discursos"], desde, hasta),
        ui.tags.h2("Discursos analizados"),
        tabla_discursos(c["discursos"]),
    )


def vista_ficha(r, did):
    discursos, _, _ = datos_base(r["firma"])
    d = next((x for x in discursos if x["id"] == did), None)
    if d is None:
        return ui.tags.p("Este discurso no está disponible.", class_="ayuda")
    from nucleo import base_datos as bd
    cod = None
    for c in bd.codificaciones_enviadas(did):
        if c["id"] == d["codificacion_id"]:
            cod = c
    circulacion = "Sin cifra"
    if d.get("metrica_valor") is not None:
        prefijo = "Más de " if d.get("metrica_exactitud") == "aproximada" else ""
        circulacion = (f"{prefijo}{d['metrica_valor']:,}".replace(",", ".") + " "
                       + etiqueta(cat.TIPOS_METRICA, d.get("metrica_tipo")).lower())
    dims = []
    for k in ind.DIMS:
        p = (cod or {}).get("puntuaciones", {}).get(k) or {}
        puntaje = d["puntajes"][k]
        citas = [ui.tags.li((f"[{x['minuto']}] " if x.get("minuto") else "") + x["texto"]) for x in p.get("citas", [])]
        dims.append(ui.tags.div(
            ui.tags.h3(ui.tags.span(k, class_=f"codigo dim-{k.lower()}"), " ", NOMBRE_DIM[k],
                       ui.tags.span(str(puntaje), class_=f"puntaje-ficha nivel-{puntaje}"), class_="dimension-titulo"),
            ui.tags.p(cat.DESCRIPTORES[k][puntaje], class_="sub"),
            ui.tags.p(p.get("justificacion") or ""),
            ui.tags.ul(*citas, class_="citas") if citas else None,
            class_="tema",
        ))
    return ui.TagList(
        ui.tags.button("Volver", type="button", class_="btn-secundario btn-volver", onclick=accion("volver")),
        ui.tags.h2(f"Discurso {d['codigo']}", class_="titulo-candidatura"),
        ui.tags.p(d["candidatura"], " · ", d["partido"], class_="partido-grande"),
        ui.tags.div(
            ui.tags.div(
                ui.tags.h3("Resultado"),
                ui.tags.p(ui.tags.strong(num(d["intensidad"]), class_="cifra"), " de 4 en intensidad",
                          ". Episodio grave." if d["grave"] else "."),
                ui.tags.p(f"Gravedad: {num(d['gravedad'])} de 6, con audiencia {num(d['audiencia'])}"
                          + ("" if d["audiencia_calculada"] else " (valor central)") + ".", class_="sub"),
                ui.tags.dl(
                    dato("Fecha", fecha(d.get("fecha"))),
                    dato("Etapa", etiqueta(cat.ETAPAS, d.get("etapa"))),
                    dato("Tipo de intervención", etiqueta(cat.TIPOS_INTERVENCION, d.get("tipo_intervencion"))),
                    dato("Plataforma", etiqueta(cat.PLATAFORMAS, d.get("plataforma"))),
                    dato("Fuente o cuenta", d.get("fuente_cuenta")),
                    dato("Enlace", ui.tags.a("Abrir la fuente", href=d["url"], target="_blank", rel="noopener")
                         if d.get("url") else None),
                    dato("Material analizado", etiqueta(cat.MATERIAL, d.get("material"))),
                    dato("Circulación", circulacion),
                    class_="resumen",
                ),
                ui.tags.h3("Análisis del discurso"),
                ui.tags.dl(
                    dato("Texto", (cod or {}).get("plano_texto")),
                    dato("Práctica discursiva", (cod or {}).get("plano_discursivo")),
                    dato("Práctica social", (cod or {}).get("plano_social")),
                    class_="resumen",
                ),
                ui.tags.details(ui.tags.summary("Ver la transcripción"),
                                ui.tags.div(d.get("transcripcion") or "Sin transcripción registrada.",
                                            class_="transcripcion")),
                class_="ficha-bloque",
            ),
            ui.tags.div(ui.tags.h3("Puntuación por dimensión"), *dims, class_="ficha-bloque"),
            class_="ficha-publica",
        ),
    )


# Página ------------------------------------------------------------------------

def _opciones(catalogo, texto_todas):
    return {"": texto_todas, **catalogo}


def panel():
    return ui.nav_panel(
        "Barómetro",
        ui.tags.section(
            ui.tags.h1("Barómetro"),
            ui.tags.p(
                "Resultados de los discursos de las candidaturas presidenciales analizados por el equipo "
                "de investigación. Describen los discursos analizados, no la personalidad, la intención "
                "ni la peligrosidad de ninguna candidatura. Un 0 indica falta de evidencia en el discurso, "
                "no ausencia de la práctica.",
                class_="entradilla",
            ),
            ui.tags.p(AVISO_VISTA_PREVIA, class_="aviso-prueba") if VISTA_PREVIA and PANEL_ACTIVO else None,
            ui.output_ui("bar_filtros"),
            ui.output_ui("bar_contenido"),
            ui.tags.p(
                ui.tags.button("Cómo se calcula cada indicador", type="button", class_="enlace-accion",
                               onclick="Shiny.setInputValue('bar_metodologia', Date.now(), {priority: 'event'})"),
                class_="pie-barometro",
            ),
            class_="contenedor bloque barometro",
        ),
        value="barometro",
    )


def vacio():
    return ui.tags.div(
        ui.tags.h2("Aún no hay discursos analizados"),
        ui.tags.p("Los resultados aparecerán aquí a medida que el equipo registre y codifique los discursos."),
        class_="vacio",
    )


def server(input, output, session):
    vista = reactive.value(("panorama", 0))
    anterior = reactive.value(("panorama", 0))

    @reactive.poll(lambda: ind.firma_datos() if PANEL_ACTIVO else None, 15)
    def firma():
        return ind.firma_datos() if PANEL_ACTIVO else None

    @reactive.effect
    @reactive.event(input.bar_ir)
    def _ir():
        destino = input.bar_ir()
        if destino["vista"] == "volver":
            vista.set(anterior())
            return
        if destino["vista"] == "ficha":
            anterior.set(vista())
        vista.set((destino["vista"], int(destino["id"])))

    @reactive.effect
    @reactive.event(input.bar_metodologia)
    def _metodologia():
        ui.update_navset("navegacion", selected="metodologia")

    def filtros_actuales():
        return (input.bar_etapa() if "bar_etapa" in input else "") or "", \
               (input.bar_plataforma() if "bar_plataforma" in input else "") or "", \
               (input.bar_tipo() if "bar_tipo" in input else "") or ""

    @render.ui
    def bar_filtros():
        f = firma()
        if f is None:
            return None
        discursos, _, _ = datos_base(f)
        if not discursos:
            return None
        presentes = lambda campo, catalogo: {k: v for k, v in catalogo.items()
                                             if any(d.get(campo) == k for d in discursos)}
        with reactive.isolate():
            etapa, plataforma, tipo = filtros_actuales()
            ajuste = input.bar_ajuste() if "bar_ajuste" in input else False
        return ui.tags.div(
            ui.input_select("bar_etapa", "Etapa", _opciones(presentes("etapa", cat.ETAPAS), "Todas"), selected=etapa),
            ui.input_select("bar_plataforma", "Plataforma",
                            _opciones(presentes("plataforma", cat.PLATAFORMAS), "Todas"), selected=plataforma),
            ui.input_select("bar_tipo", "Tipo de intervención",
                            _opciones(presentes("tipo_intervencion", cat.TIPOS_INTERVENCION), "Todos"), selected=tipo),
            ui.input_switch("bar_ajuste", "Ajustar por tipo de intervención", value=ajuste),
            class_="filtros-barometro",
        )

    @render.ui
    def bar_contenido():
        f = firma()
        if f is None:
            return vacio()
        r = dict(resultados(f, *filtros_actuales()))
        r["firma"] = f
        if not r["discursos"]:
            discursos, _, _ = datos_base(f)
            return vacio() if not discursos else ui.tags.p(
                "No hay discursos analizados con los filtros elegidos.", class_="ayuda")
        tipo_vista, ident = vista()
        subir = ui.tags.script("document.querySelector('.barometro').scrollIntoView({block: 'start'});")
        if tipo_vista == "candidatura":
            return ui.TagList(vista_candidatura(r, ident), subir)
        if tipo_vista == "ficha":
            return ui.TagList(vista_ficha(r, ident), subir)
        ajuste = input.bar_ajuste() if "bar_ajuste" in input else False
        return vista_panorama(r, ajuste)
