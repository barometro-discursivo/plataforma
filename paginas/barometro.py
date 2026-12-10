"""Barómetro: resultados por candidatura.

Cinco secciones, con los mismos filtros (elección, segunda vuelta, etapa,
plataforma y tipo de intervención):
- panorama (la principal): cobertura, una fila por candidatura (nivel típico,
  discursos uno por uno, episodios graves, gravedad típica) y la evolución en el tiempo;
- comparar candidaturas: perfil por dimensión de todas, y la evolución mensual y
  por etapa de las que el visitante elija (hasta cuatro);
- plataformas y formatos: discursos por nivel en cada plataforma y tipo de
  intervención, y la matriz candidatura por plataforma;
- episodios y ejemplos: los episodios graves y los discursos de mayor intensidad, con su cita;
- cobertura: discursos por candidatura, plataformas, formatos, material y meses.

Desde cualquier sección se abren dos vistas de detalle:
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
    """Clic que cambia de vista: sección, candidatura o ficha. Comillas simples para servir también en SVG."""
    return ("Shiny.setInputValue('bar_ir', {vista: '%s', id: '%s', t: Date.now()}, {priority: 'event'})"
            % (vista, ident))


# Datos -----------------------------------------------------------------------

def datos_base(firma):
    """Discursos que entran, con audiencia y gravedad. Se recalcula solo si cambian los datos."""
    clave = ("base", firma)
    if clave not in _memoria:
        discursos, por_adjudicar = ind.discursos_codificados(ESTADOS_QUE_ENTRAN)
        # La audiencia se compara solo entre discursos de la misma elección
        calculados = sum(ind.asignar_audiencia(grupo, MINIMO_AUDIENCIA)
                         for grupo in ind.agrupar(discursos, "eleccion_id").values())
        _memoria.clear()
        _memoria[clave] = (discursos, por_adjudicar, calculados)
    return _memoria[clave]


def resultados(firma, eleccion, segunda, etapa, plataforma, tipo):
    clave = ("res", firma, eleccion, segunda, etapa, plataforma, tipo)
    if clave not in _memoria:
        discursos, por_adjudicar, calculados = datos_base(firma)
        lista = [d for d in discursos
                 if (not eleccion or d["eleccion_id"] == eleccion)
                 and (not segunda or d.get("segunda_vuelta"))
                 and (not etapa or d.get("etapa") == etapa)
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


def leyenda_niveles(texto="Cada cuadro es un discurso, según su nivel más alto en las cuatro dimensiones:",
                    episodios=True):
    return ui.tags.div(
        ui.tags.span(texto),
        *[ui.tags.span(ui.tags.span(class_=f"cuadrito muestra nivel-{k}"), f" {k}", class_="leyenda-item")
          for k in range(5)],
        ui.tags.span("Los niveles 3 y 4 son episodios graves.", class_="leyenda-nota") if episodios else None,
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
    periodo = (f"entre el {fecha(cob['desde'])} y el {fecha(cob['hasta'])}" if cob["desde"] else "sin fechas")
    return ui.tags.div(
        ui.tags.p(
            ui.tags.strong(f"{cob['n']} discurso{'s' if cob['n'] != 1 else ''}"),
            *([" de ", ui.tags.strong(f"{cob['candidaturas']} candidaturas" if cob["candidaturas"] != 1
                                      else "1 candidatura")] if con_candidaturas else []),
            f", publicado{'s' if cob['n'] != 1 else ''} {periodo}.",
            class_="cobertura-principal",
        ),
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


def vista_panorama(r, ajuste, interruptor=None):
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
        ui.tags.h2("Panorama por candidatura"),
        interruptor,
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
        ui.tags.button("Volver", type="button", class_="btn-secundario btn-volver", onclick=accion("volver")),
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
        leyenda_niveles("Tono de cada nivel:", episodios=False),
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


# Secciones ---------------------------------------------------------------------

SECCIONES = [
    ("panorama", "Panorama"),
    ("comparar", "Comparar candidaturas"),
    ("donde", "Plataformas y formatos"),
    ("episodios", "Episodios y ejemplos"),
    ("cobertura", "Cobertura"),
]

# Colores para distinguir candidaturas en una misma gráfica (máximo cuatro a la vez)
COLORES = ["#063B6D", "#B4552D", "#1F8A70", "#7A5195"]

ETAPA_CORTA = {
    "precandidatura": "Precandidatura", "primera_vuelta": "Primera vuelta", "entre_vueltas": "Entre vueltas",
    "segunda_vuelta": "Segunda vuelta", "definicion": "Definición", "por_verificar": "Por verificar",
}


def menu_secciones(actual):
    return ui.tags.nav(
        *[ui.tags.button(texto, type="button", class_="seccion-boton" + (" activo" if clave == actual else ""),
                         onclick=accion("seccion", clave), **({"aria-current": "page"} if clave == actual else {}))
          for clave, texto in SECCIONES],
        class_="secciones-barometro", **{"aria-label": "Secciones del Barómetro"},
    )


def nivel_redondeado(valor):
    return min(4, int(valor + 0.5)) if valor is not None else 0


def apellido_corto(c):
    return c["candidatura"]


# Comparar candidaturas

def matriz_perfil(cands):
    """Tabla de calor: candidaturas en filas, dimensiones en columnas, tono según el promedio."""
    encabezado = ui.tags.tr(
        ui.tags.th("Candidatura"),
        *[ui.tags.th(ui.tags.span(k, class_=f"codigo dim-{k.lower()}"), " ", NOMBRE_DIM[k], class_="col-dim")
          for k in ind.DIMS],
        ui.tags.th("Discursos", class_="numero"),
    )
    filas = []
    for c in cands:
        celdas = []
        for k in ind.DIMS:
            p = c["perfil"][k]
            celdas.append(ui.tags.td(
                ui.tags.span(num(p["promedio"]), class_="celda-valor"),
                ui.tags.span(f"{p['graves']} en 3 o 4", class_="celda-sub"),
                class_=f"celda-calor nivel-{nivel_redondeado(p['promedio'])}",
                title=f"{c['candidatura']}, {NOMBRE_DIM[k]}: promedio {num(p['promedio'])}, "
                      f"{p['graves']} discursos en 3 o 4",
            ))
        filas.append(ui.tags.tr(
            ui.tags.th(ui.tags.button(c["candidatura"], type="button", class_="nombre-candidatura",
                                      onclick=accion("candidatura", c["candidatura_id"]))),
            *celdas,
            ui.tags.td(str(c["n"]), class_="numero"),
        ))
    return ui.tags.table(ui.tags.thead(encabezado), ui.tags.tbody(*filas), class_="matriz-perfil")


def leyenda_series(series):
    return ui.tags.div(
        *[ui.tags.span(ui.tags.span(class_="linea-muestra", style=f"background: {color}"), nombre,
                       class_="leyenda-item") for nombre, color, _ in series],
        class_="leyenda leyenda-series",
    )


def grafico_lineas(series, desde, hasta, ancho=880, alto=230):
    """Nivel típico mensual de varias candidaturas en una misma gráfica."""
    izq, der, arriba, abajo = 34, 12, 24, 28
    dias = max((hasta - desde).days, 1)
    x = lambda f: izq + (f - desde).days * (ancho - izq - der) / dias
    y = lambda v: arriba + (4 - v) * (alto - arriba - abajo) / 4
    p = []
    for k in range(5):
        p.append(f'<line x1="{izq}" y1="{y(k)}" x2="{ancho - der}" y2="{y(k)}" class="t-guia"/>'
                 f'<text x="{izq - 8}" y="{y(k) + 4}" class="t-eje" text-anchor="end">{k}</text>')
    mes = desde
    while mes <= hasta:
        p.append(f'<text x="{x(mes) + 3}" y="{alto - 8}" class="t-eje">{MESES[mes.month - 1]} {mes.year}</text>')
        mes = _fin_mes(mes) + timedelta(days=1)
    for f, nombre in HITOS:
        if desde <= f <= hasta:
            cerca = x(f) < izq + 160
            p.append(f'<line x1="{x(f)}" y1="{arriba - 4}" x2="{x(f)}" y2="{alto - abajo}" class="t-hito"/>'
                     f'<text x="{x(f) + (4 if cerca else -4)}" y="{arriba - 10}" class="t-hito-texto" '
                     f'text-anchor="{"start" if cerca else "end"}">{nombre}</text>')
    for nombre, color, lista in series:
        puntos = [(x(date(a, m, 15)), y(nivel), a, m, nivel, n) for a, m, nivel, n in ind.serie_mensual(lista)]
        if len(puntos) > 1:
            trazo = " ".join(f"{px},{py}" for px, py, *_ in puntos)
            p.append(f'<polyline points="{trazo}" fill="none" stroke="{color}" stroke-width="2.5"/>')
        for px, py, a, m, nivel, n in puntos:
            p.append(f'<circle cx="{px}" cy="{py}" r="5" fill="{color}" stroke="#FFFFFF" stroke-width="1.5">'
                     f'<title>{nombre}, {MESES[m - 1]} {a}: nivel típico {num(nivel)} ({n} discursos)</title></circle>')
    return ui.HTML(f'<svg viewBox="0 0 {ancho} {alto}" class="grafico-tiempo" role="img" '
                   f'aria-label="Nivel típico mensual de las candidaturas elegidas">{"".join(p)}</svg>')


def grafico_etapas(series, ancho=880, alto=240):
    """Columnas agrupadas: nivel típico de cada candidatura en cada etapa electoral."""
    presentes = [e for e in cat.ETAPAS if any(d.get("etapa") == e for _, _, lista in series for d in lista)]
    if not presentes:
        return ui.tags.p("Los discursos elegidos no tienen etapa registrada.", class_="ayuda")
    izq, der, arriba, abajo = 34, 12, 20, 34
    y = lambda v: arriba + (4 - v) * (alto - arriba - abajo) / 4
    ancho_grupo = (ancho - izq - der) / len(presentes)
    ancho_col = min(46, (ancho_grupo - 24) / max(len(series), 1))
    p = []
    for k in range(5):
        p.append(f'<line x1="{izq}" y1="{y(k)}" x2="{ancho - der}" y2="{y(k)}" class="t-guia"/>'
                 f'<text x="{izq - 8}" y="{y(k) + 4}" class="t-eje" text-anchor="end">{k}</text>')
    for i, etapa in enumerate(presentes):
        centro = izq + ancho_grupo * (i + 0.5)
        inicio = centro - ancho_col * len(series) / 2
        p.append(f'<text x="{centro}" y="{alto - 10}" class="t-eje-etapa" text-anchor="middle">'
                 f'{ETAPA_CORTA.get(etapa, etapa)}</text>')
        for j, (nombre, color, lista) in enumerate(series):
            grupo = [d for d in lista if d.get("etapa") == etapa]
            if not grupo:
                continue
            nivel = sum(d["intensidad"] for d in grupo) / len(grupo)
            x0 = inicio + j * ancho_col + 2
            alto_col = max(y(0) - y(nivel), 1.5)
            p.append(f'<rect x="{x0}" y="{y(0) - alto_col}" width="{ancho_col - 4}" height="{alto_col}" fill="{color}">'
                     f'<title>{nombre}, {ETAPA_CORTA.get(etapa, etapa)}: nivel típico {num(nivel)} '
                     f'({len(grupo)} discursos)</title></rect>'
                     f'<text x="{x0 + (ancho_col - 4) / 2}" y="{y(0) - alto_col - 5}" class="t-eje" '
                     f'text-anchor="middle">{num(nivel)}</text>')
    return ui.HTML(f'<svg viewBox="0 0 {ancho} {alto}" class="grafico-tiempo" role="img" '
                   f'aria-label="Nivel típico por etapa electoral">{"".join(p)}</svg>')


def vista_comparar(r, seleccion_ui):
    return ui.TagList(
        ui.tags.h2("Perfil por dimensión"),
        ui.tags.p("Promedio de cada dimensión en los discursos de cada candidatura, y cuántos llegan a 3 o 4. "
                  "Muestra en qué tipo de práctica se concentra la intensidad.", class_="nota-grafico antes"),
        matriz_perfil(r["candidaturas"]),
        leyenda_niveles("Tono según el promedio redondeado:", episodios=False),
        ui.tags.h2("Comparar en el tiempo"),
        seleccion_ui,
        ui.output_ui("bar_comparar"),
    )


# Plataformas y formatos

def barra_escala(valor, ancho=600, alto=30):
    """Barra horizontal sobre la escala de 0 a 4, con guías en cada nivel; el tono sigue el nivel redondeado."""
    izq, der = 6, 6
    x = lambda v: izq + v * (ancho - izq - der) / 4
    p = [f'<line x1="{x(k)}" y1="2" x2="{x(k)}" y2="{alto - 2}" class="t-guia"/>' for k in range(5)]
    if valor is not None:
        p.append(f'<rect x="{x(0)}" y="7" width="{max(x(valor) - x(0), 2):.1f}" height="{alto - 14}" '
                 f'class="nivel-{nivel_redondeado(valor)} barra-nivel"/>')
    return ui.HTML(f'<svg viewBox="0 0 {ancho} {alto}" class="barra-escala" role="img" '
                   f'aria-label="Nivel típico {num(valor)} en la escala de 0 a 4">{"".join(p)}</svg>')


def eje_escala(ancho=600):
    izq, der = 6, 6
    x = lambda v: izq + v * (ancho - izq - der) / 4
    marcas = "".join(f'<text x="{x(k)}" y="14" class="t-eje" text-anchor="middle">{k}</text>' for k in range(5))
    return ui.HTML(f'<svg viewBox="0 0 {ancho} 18" class="barra-escala eje" aria-hidden="true">{marcas}</svg>')


def barras_niveles(grupos, catalogo):
    """Una fila por grupo: barra con su nivel típico en la escala de 0 a 4, de mayor a menor."""
    resumenes = [(clave, ind.resumen_grupo(lista)) for clave, lista in grupos.items()]
    resumenes.sort(key=lambda kv: (-(kv[1]["nivel"] or 0), -kv[1]["n"], etiqueta(catalogo, kv[0])))
    filas = [ui.tags.div(
        ui.tags.div("", class_="barra-nombre"),
        ui.tags.div(eje_escala(), class_="barra-cuerpo"),
        ui.tags.div("Nivel típico", class_="barra-cifras encabezado-barra"),
        class_="fila-barra fila-eje",
    )]
    for clave, res in resumenes:
        quienes = ", ".join(f"{nombre} ({n})" for nombre, n in res["candidaturas"].most_common())
        filas.append(ui.tags.div(
            ui.tags.div(etiqueta(catalogo, clave), class_="barra-nombre"),
            ui.tags.div(
                barra_escala(res["nivel"]),
                ui.tags.div(f"Discursos de: {quienes}", class_="sub"),
                class_="barra-cuerpo",
            ),
            ui.tags.div(ui.tags.strong(num(res["nivel"])), ui.tags.br(),
                        ui.tags.span(f"{res['n']} discurso" + ("s" if res["n"] != 1 else "") +
                                     f" · {res['graves']} grave" + ("s" if res["graves"] != 1 else ""), class_="sub"),
                        class_="barra-cifras"),
            class_="fila-barra",
        ))
    return ui.tags.div(*filas, class_="barras-niveles")


def matriz_plataformas(r):
    """Tabla: candidaturas en filas, plataformas en columnas; cada celda dice cuántos discursos hay y su nivel típico."""
    cands = r["candidaturas"]
    plataformas = [k for k, _ in r["cobertura"]["plataformas"].most_common()]
    encabezado = ui.tags.tr(
        ui.tags.th("Candidatura"),
        *[ui.tags.th(etiqueta(cat.PLATAFORMAS, pl), class_="col-plataforma") for pl in plataformas],
    )
    filas = []
    for c in cands:
        celdas = []
        for pl in plataformas:
            grupo = [d for d in c["discursos"] if d.get("plataforma") == pl]
            if not grupo:
                celdas.append(ui.tags.td("", class_="celda-calor celda-vacia"))
                continue
            nivel = sum(d["intensidad"] for d in grupo) / len(grupo)
            celdas.append(ui.tags.td(
                ui.tags.span(num(nivel), class_="celda-valor"),
                ui.tags.span(f"{len(grupo)} discurso{'s' if len(grupo) != 1 else ''}", class_="celda-sub"),
                class_=f"celda-calor nivel-{nivel_redondeado(nivel)}",
                title=f"{c['candidatura']} en {etiqueta(cat.PLATAFORMAS, pl)}: {len(grupo)} discursos, "
                      f"nivel típico {num(nivel)}",
            ))
        filas.append(ui.tags.tr(
            ui.tags.th(ui.tags.button(c["candidatura"], type="button", class_="nombre-candidatura",
                                      onclick=accion("candidatura", c["candidatura_id"]))),
            *celdas,
        ))
    return ui.tags.table(ui.tags.thead(encabezado), ui.tags.tbody(*filas), class_="matriz-perfil matriz-plataformas")


def vista_donde(r):
    return ui.TagList(
        ui.tags.h2("Por plataforma"),
        ui.tags.p("Nivel típico de los discursos publicados en cada plataforma, en la escala de 0 a 4: promedio de "
                  "la intensidad de esos discursos. Las filas van de mayor a menor nivel. Debajo, de qué candidaturas "
                  "vienen.", class_="nota-grafico antes"),
        leyenda_niveles("Tono según el nivel típico redondeado:", episodios=False),
        barras_niveles(ind.agrupar(r["discursos"], "plataforma"), cat.PLATAFORMAS),
        ui.tags.h2("Por tipo de intervención"),
        ui.tags.p("El mismo indicador según el formato del discurso.", class_="nota-grafico antes"),
        barras_niveles(ind.agrupar(r["discursos"], "tipo_intervencion"), cat.TIPOS_INTERVENCION),
        ui.tags.h2("Candidaturas y plataformas"),
        ui.tags.p("Cada casilla muestra el nivel típico de los discursos de la candidatura en esa plataforma y "
                  "cuántos son. Las casillas en blanco indican que no hay discursos analizados.",
                  class_="nota-grafico antes"),
        ui.tags.div(matriz_plataformas(r), class_="desplazable"),
        leyenda_niveles("Tono según el nivel típico redondeado:", episodios=False),
    )


# Episodios y ejemplos

def ejemplo(d):
    """Un discurso con su perfil y la cita de la dimensión con mayor puntuación."""
    dims = ind.citas_por_dimension(d["codificacion_id"])
    principal = max(ind.DIMS, key=lambda k: (d["puntajes"][k], -ind.DIMS.index(k)))
    entrada = dims.get(principal) or {}
    cita = (entrada.get("citas") or [None])[0]
    if cita is None:  # si esa dimensión no tiene cita, la primera disponible
        cita = next((x["citas"][0] for x in dims.values() if x["citas"]), None)
    perfil = ui.tags.span(*[ui.tags.span(str(d["puntajes"][k]), class_=f"mini nivel-{d['puntajes'][k]}",
                                         title=f"{NOMBRE_DIM[k]}: {d['puntajes'][k]}") for k in ind.DIMS],
                          class_="perfil-mini")
    return ui.tags.article(
        ui.tags.div(
            ui.tags.p(ui.tags.strong(d["candidatura"]), f" · {fecha(d.get('fecha'))} · "
                      f"{etiqueta(cat.PLATAFORMAS, d.get('plataforma'))} · "
                      f"{etiqueta(cat.TIPOS_INTERVENCION, d.get('tipo_intervencion')).lower()}", class_="ejemplo-datos"),
            ui.tags.p(perfil, f" Intensidad {num(d['intensidad'])}. Dimensión más alta: {NOMBRE_DIM[principal]} "
                      f"({d['puntajes'][principal]}).", class_="sub"),
            ui.tags.blockquote(((f"[{cita['minuto']}] " if cita.get("minuto") else "") + cita["texto"]),
                               class_="cita-ejemplo") if cita else None,
            ui.tags.p(entrada.get("justificacion"), class_="ejemplo-justificacion") if entrada.get("justificacion") else None,
        ),
        ui.tags.button(f"Ver ficha {d['codigo']}", type="button", class_="btn-tabla", onclick=accion("ficha", d["id"])),
        class_="ejemplo",
    )


def vista_episodios(r):
    graves = sorted((d for d in r["discursos"] if d["grave"]), key=lambda d: (-d["maximo"], -d["intensidad"]))
    otros = sorted((d for d in r["discursos"] if not d["grave"] and d["intensidad"] > 0),
                   key=lambda d: -d["intensidad"])[:6]
    return ui.TagList(
        ui.tags.h2("Episodios graves"),
        ui.tags.p("Discursos con alguna dimensión en 3 o 4, con la cita que sustenta la puntuación más alta.",
                  class_="nota-grafico antes"),
        ui.TagList(*[ejemplo(d) for d in graves]) if graves else ui.tags.p(
            "Ningún discurso analizado alcanza el nivel 3 o 4 en alguna dimensión.", class_="resultado-vacio"),
        ui.tags.h2("Discursos de mayor intensidad"),
        ui.tags.p("Los discursos con más intensidad entre los que no son episodios graves.", class_="nota-grafico antes"),
        ui.TagList(*[ejemplo(d) for d in otros]) if otros else ui.tags.p(
            "No hay otros discursos con evidencia en alguna dimensión.", class_="resultado-vacio"),
    )


# Cobertura

def columnas_meses(discursos, ancho=880, alto=180):
    """Número de discursos analizados por mes, con su fecha de publicación."""
    meses = ind.agrupar([d for d in discursos if d.get("fecha")], "fecha")
    conteo = {}
    for f, lista in meses.items():
        conteo[(f.year, f.month)] = conteo.get((f.year, f.month), 0) + len(lista)
    if not conteo:
        return None
    desde, hasta = ventana(discursos)
    todos = []
    mes = desde
    while mes <= hasta:
        todos.append((mes.year, mes.month))
        mes = _fin_mes(mes) + timedelta(days=1)
    izq, abajo, arriba = 10, 26, 18
    ancho_col = (ancho - izq * 2) / len(todos)
    maximo = max(conteo.values())
    p = []
    for i, (a, m) in enumerate(todos):
        n = conteo.get((a, m), 0)
        x0 = izq + i * ancho_col
        h = (alto - abajo - arriba) * n / maximo
        p.append(f'<text x="{x0 + ancho_col / 2}" y="{alto - 8}" class="t-eje" text-anchor="middle">'
                 f'{MESES[m - 1]} {a}</text>')
        if n:
            p.append(f'<rect x="{x0 + 6}" y="{alto - abajo - h}" width="{ancho_col - 12}" height="{h}" '
                     f'class="columna-volumen"><title>{MESES[m - 1]} {a}: {n} discursos</title></rect>'
                     f'<text x="{x0 + ancho_col / 2}" y="{alto - abajo - h - 5}" class="t-eje" '
                     f'text-anchor="middle">{n}</text>')
    p.append(f'<line x1="{izq}" y1="{alto - abajo}" x2="{ancho - izq}" y2="{alto - abajo}" class="t-guia"/>')
    return ui.HTML(f'<svg viewBox="0 0 {ancho} {alto}" class="grafico-tiempo" role="img" '
                   f'aria-label="Discursos analizados por mes">{"".join(p)}</svg>')


def tabla_cobertura(r):
    maximo = max((c["n"] for c in r["candidaturas"]), default=1)
    filas = []
    for c in r["candidaturas"]:
        cob = ind.cobertura(c["discursos"])
        material = ind.agrupar(c["discursos"], "material")
        texto_lista = lambda contador, catalogo: ", ".join(
            f"{etiqueta(catalogo, k)} ({v})" for k, v in contador.most_common())
        filas.append(ui.tags.tr(
            ui.tags.th(ui.tags.button(c["candidatura"], type="button", class_="nombre-candidatura",
                                      onclick=accion("candidatura", c["candidatura_id"]))),
            ui.tags.td(ui.tags.div(ui.tags.span(class_="barra-volumen", style=f"width: {100 * c['n'] / maximo:.1f}%"),
                                   ui.tags.span(str(c["n"]), class_="barra-volumen-n"), class_="celda-volumen")),
            ui.tags.td(f"{fecha(cob['desde'])} a {fecha(cob['hasta'])}" if cob["desde"] else ""),
            ui.tags.td(texto_lista(cob["plataformas"], cat.PLATAFORMAS)),
            ui.tags.td(texto_lista(cob["tipos"], cat.TIPOS_INTERVENCION)),
            ui.tags.td(", ".join(f"{etiqueta(cat.MATERIAL, k)} ({len(v)})" for k, v in material.items())),
        ))
    return ui.tags.table(
        ui.tags.thead(ui.tags.tr(ui.tags.th("Candidatura"), ui.tags.th("Discursos"), ui.tags.th("Periodo"),
                                 ui.tags.th("Plataformas"), ui.tags.th("Tipos de intervención"),
                                 ui.tags.th("Material analizado"))),
        ui.tags.tbody(*filas),
        class_="tabla-barometro tabla-cobertura",
    )


def vista_cobertura(r):
    return ui.TagList(
        ui.tags.h2("Discursos por candidatura"),
        ui.tags.p("Con qué discursos se calcula cada indicador. Toda comparación entre candidaturas debe leerse "
                  "junto a esta tabla.", class_="nota-grafico antes"),
        ui.tags.div(tabla_cobertura(r), class_="desplazable"),
        ui.tags.h2("Discursos analizados por mes"),
        columnas_meses(r["discursos"]),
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
    # Vista actual: ("seccion", clave), ("candidatura", id) o ("ficha", id). "Volver" usa el historial.
    vista = reactive.value(("seccion", "panorama"))
    historial = reactive.value([])

    @reactive.poll(lambda: ind.firma_datos() if PANEL_ACTIVO else None, 15)
    def firma():
        return ind.firma_datos() if PANEL_ACTIVO else None

    @reactive.effect
    @reactive.event(input.bar_ir)
    def _ir():
        destino = input.bar_ir()
        tipo, ident = destino["vista"], destino["id"]
        if tipo == "volver":
            pila = list(historial())
            vista.set(pila.pop() if pila else ("seccion", "panorama"))
            historial.set(pila)
            return
        if tipo == "seccion":
            historial.set([])
            vista.set(("seccion", ident))
            return
        historial.set(historial() + [vista()])
        vista.set((tipo, int(ident)))

    @reactive.effect
    @reactive.event(input.bar_metodologia)
    def _metodologia():
        ui.update_navset("navegacion", selected="metodologia")

    def leer(nombre, defecto=""):
        return (input[nombre]() if nombre in input else defecto) or defecto

    def elecciones_con_datos(f):
        discursos, _, _ = datos_base(f)
        con_datos = {d["eleccion_id"] for d in discursos}
        from nucleo import base_datos as bd
        return [e for e in bd.elecciones_activas() if e["id"] in con_datos]

    def filtros_actuales(f):
        elecciones = elecciones_con_datos(f)
        eleccion = leer("bar_eleccion")
        eleccion = int(eleccion) if eleccion else (elecciones[0]["id"] if elecciones else None)
        return (eleccion, bool(leer("bar_segunda", False)), leer("bar_etapa"), leer("bar_plataforma"),
                leer("bar_tipo"))

    @render.ui
    def bar_filtros():
        f = firma()
        if f is None:
            return None
        discursos, _, _ = datos_base(f)
        if not discursos:
            return None
        elecciones = elecciones_con_datos(f)
        presentes = lambda campo, catalogo: {k: v for k, v in catalogo.items()
                                             if any(d.get(campo) == k for d in discursos)}
        with reactive.isolate():
            eleccion, segunda, etapa, plataforma, tipo = filtros_actuales(f)
        selector_eleccion = ui.input_select("bar_eleccion", "Elección",
                                            {str(e["id"]): e["nombre"] for e in elecciones},
                                            selected=str(eleccion))
        return ui.tags.div(
            ui.tags.div(
                selector_eleccion,
                ui.input_select("bar_etapa", "Etapa", _opciones(presentes("etapa", cat.ETAPAS), "Todas"),
                                selected=etapa),
                ui.input_select("bar_plataforma", "Plataforma",
                                _opciones(presentes("plataforma", cat.PLATAFORMAS), "Todas"), selected=plataforma),
                ui.input_select("bar_tipo", "Tipo de intervención",
                                _opciones(presentes("tipo_intervencion", cat.TIPOS_INTERVENCION), "Todos"),
                                selected=tipo),
                class_="filtros-fila",
            ),
            ui.input_switch("bar_segunda", "Solo candidaturas que pasaron a segunda vuelta", value=segunda,
                            width="100%"),
            ui.output_ui("bar_resumen"),
            class_="filtros-barometro banda-filtros",
        )

    @render.ui
    def bar_resumen():
        f = firma()
        if f is None or vista()[0] != "seccion":
            return None
        r = resultados_actuales()
        if not r["discursos"]:
            return None
        return frase_cobertura(r["cobertura"])

    def resultados_actuales():
        f = firma()
        r = dict(resultados(f, *filtros_actuales(f)))
        r["firma"] = f
        return r

    @render.ui
    def bar_contenido():
        f = firma()
        if f is None:
            return vacio()
        r = resultados_actuales()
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
        seccion = ident if ident in dict(SECCIONES) else "panorama"
        if seccion == "panorama":
            ajuste = bool(leer("bar_ajuste", False))
            interruptor = ui.input_switch("bar_ajuste", "Ajustar el nivel típico por tipo de intervención",
                                          value=ajuste, width="100%")
            contenido = vista_panorama(r, ajuste, interruptor)
        elif seccion == "comparar":
            with reactive.isolate():
                ids = [c["candidatura_id"] for c in r["candidaturas"]]
                elegidas = [x for x in (leer("bar_comparar_sel", ()) or ()) if int(x) in ids]
            if not elegidas:
                elegidas = [str(i) for i in ids[:4]]
            seleccion = ui.input_selectize(
                "bar_comparar_sel", "Candidaturas que se comparan (hasta cuatro)",
                {str(c["candidatura_id"]): c["candidatura"] for c in r["candidaturas"]},
                selected=elegidas, multiple=True, options={"maxItems": 4, "plugins": ["remove_button"]},
                width="100%",
            )
            contenido = vista_comparar(r, seleccion)
        elif seccion == "donde":
            contenido = vista_donde(r)
        elif seccion == "episodios":
            contenido = vista_episodios(r)
        else:
            contenido = vista_cobertura(r)
        return ui.TagList(menu_secciones(seccion), contenido)

    @render.ui
    def bar_comparar():
        if firma() is None:
            return None
        r = resultados_actuales()
        ids = [int(x) for x in (leer("bar_comparar_sel", ()) or ())]
        if not ids:
            ids = [c["candidatura_id"] for c in r["candidaturas"][:4]]
        elegidas = [c for c in r["candidaturas"] if c["candidatura_id"] in ids][:4]
        if not elegidas:
            return ui.tags.p("Elija al menos una candidatura.", class_="ayuda")
        series = [(c["candidatura"], COLORES[i], c["discursos"]) for i, c in enumerate(elegidas)]
        desde, hasta = ventana([d for c in elegidas for d in c["discursos"]])
        return ui.TagList(
            leyenda_series(series),
            ui.tags.h3("Nivel típico por mes", class_="titulo-grafico"),
            grafico_lineas(series, desde, hasta),
            ui.tags.p("Cada punto es el nivel típico de la candidatura en ese mes. Las líneas verticales marcan las "
                      "jornadas electorales.", class_="nota-grafico"),
            ui.tags.h3("Nivel típico por etapa electoral", class_="titulo-grafico"),
            grafico_etapas(series),
        )
