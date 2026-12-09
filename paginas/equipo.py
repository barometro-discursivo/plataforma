"""Panel del equipo: registrar y codificar discursos.

Vistas:
    lista       discursos registrados, con acciones
    registro    formulario por pasos para registrar o editar un discurso
    codificar   material a la izquierda y codificación paso a paso a la derecha
    ficha       consulta de un discurso y de su codificación

Acceso, mientras no esté conectado el inicio de sesión real (Supabase):
- Modo desarrollo (BAROMETRO_DESARROLLO=1): usuarios de prueba sin contraseña y
  una base local, solo en el computador de desarrollo.
- Modo de prueba (variables secretas BAROMETRO_PRUEBA_CORREO y
  BAROMETRO_PRUEBA_CLAVE): un único usuario con correo y contraseña, para que el
  equipo conozca la plataforma publicada. No permite crear usuarios. La base es
  temporal: en Posit se borra cuando la plataforma se reinicia. Si existe la
  variable secreta BAROMETRO_PRUEBA_EJEMPLOS (repartida en _2, _3...), carga los ejemplos del semillero.
- Sin ninguna de las dos: el panel muestra que el acceso se habilitará próximamente.
"""

import asyncio
import hmac
import os
import re
from datetime import date, datetime

from shiny import reactive, render, ui

from nucleo import base_datos as bd
from nucleo import catalogos as cat
from nucleo import transcripcion as tr
from nucleo.indices import es_episodio_grave, intensidad

MODO_DESARROLLO = os.environ.get("BAROMETRO_DESARROLLO") == "1"
CORREO_PRUEBA = (os.environ.get("BAROMETRO_PRUEBA_CORREO") or "").strip().lower()
CLAVE_PRUEBA = os.environ.get("BAROMETRO_PRUEBA_CLAVE") or ""
MODO_PRUEBA = not MODO_DESARROLLO and bool(CORREO_PRUEBA and CLAVE_PRUEBA)
PANEL_ACTIVO = MODO_DESARROLLO or MODO_PRUEBA or bool(os.environ.get("BAROMETRO_DB_URL"))

if PANEL_ACTIVO:
    bd.crear_tablas()
    bd.sembrar_candidaturas_si_vacia()
if MODO_PRUEBA:
    bd.asegurar_usuario(CORREO_PRUEBA, "Usuario de prueba", "administracion")
    # Ejemplos del semillero: llegan en una variable secreta, nunca por el repositorio público
    from nucleo import semillero
    if semillero.texto_de_entorno(os.environ) and bd.elecciones_activas():
        try:
            semillero.cargar(semillero.desde_variable(semillero.texto_de_entorno(os.environ)),
                             bd.elecciones_activas()[0]["id"])
        except Exception as e:  # una variable mal copiada no debe impedir que la plataforma abra
            print(f"No se pudieron cargar los ejemplos del semillero: {e}")

AVISO_PRUEBA = (
    "Versión de prueba para conocer la plataforma. No es la codificación real: lo que registre aquí es "
    "temporal y se borrará. Por ahora no se pueden crear usuarios."
)

PASOS_REGISTRO = ["Identificación", "Procedencia", "Material", "Circulación", "Selección", "Revisión"]
PASOS_CODIFICACION = ["Planos", "Reconocimiento", "Deliberación", "Legitimidad", "Dignidad", "Confianza", "Resumen"]
DIMS = [d["codigo"] for d in cat.DIMENSIONES]
NOMBRE_DIM = {d["codigo"]: d["nombre"] for d in cat.DIMENSIONES}


# Utilidades de interfaz ------------------------------------------------------

def etiqueta(catalogo, clave, defecto="Sin dato"):
    if not clave:
        return defecto
    valor = catalogo.get(clave, clave)
    return valor[0] if isinstance(valor, tuple) else valor


def barra_pasos(pasos, actual, accion, boton_siguiente):
    """Barra de pasos clicable. En el último paso oculta el botón Siguiente."""
    elementos = []
    for i, nombre in enumerate(pasos):
        clase = "paso"
        if i < actual:
            clase += " hecho"
        elif i == actual:
            clase += " actual"
        elementos.append(
            ui.tags.button(
                ui.tags.span(str(i + 1), class_="paso-numero"),
                ui.tags.span(nombre, class_="paso-nombre"),
                type="button",
                class_=clase,
                onclick=f"barometroAccion('{accion}', {i})",
                **{"aria-current": "step" if i == actual else "false"},
            )
        )
    ultimo = "hidden" if actual == len(pasos) - 1 else "visible"
    return ui.TagList(
        ui.tags.nav(*elementos, class_="barra-pasos", **{"aria-label": "Pasos"}),
        ui.tags.script(
            f"(function(){{var b=document.getElementById('{boton_siguiente}');"
            f"if(b){{b.style.visibility='{ultimo}';}}}})();"
        ),
    )


def grupo_eleccion(grupo, opciones, actual):
    """Botones de una sola elección. opciones: lista de (valor, etiqueta, descripcion)."""
    botones = []
    descripcion_actual = ""
    for valor, texto, descripcion in opciones:
        activo = actual is not None and str(actual) == str(valor)
        if activo:
            descripcion_actual = descripcion
        botones.append(
            ui.tags.button(
                texto,
                type="button",
                class_="opcion" + (" activo" if activo else ""),
                onclick="barometroElegir(this)",
                **{
                    "data-grupo": grupo,
                    "data-valor": str(valor),
                    "data-descripcion": descripcion,
                    "aria-pressed": "true" if activo else "false",
                },
            )
        )
    inicial = "" if actual is None else str(actual)
    return ui.TagList(
        ui.tags.div(*botones, class_="grupo-opciones", role="group"),
        ui.tags.p(descripcion_actual, id=f"{grupo}_descripcion", class_="descripcion-opcion"),
        ui.tags.script(f"Shiny.setInputValue('{grupo}', {inicial!r});"),
    )


def citas_a_texto(citas):
    return "\n".join(f"{c['minuto']} {c['texto']}" if c.get("minuto") else c["texto"] for c in citas)


def texto_a_citas(texto):
    resultado = []
    for linea in (texto or "").splitlines():
        linea = linea.strip()
        if not linea:
            continue
        m = re.match(r"^(\d{1,2}:\d{2}(?::\d{2})?)\s+(.+)$", linea)
        if m:
            resultado.append({"minuto": m.group(1), "texto": m.group(2)})
        else:
            resultado.append({"minuto": None, "texto": linea})
    return resultado


def vacio_a_none(valor):
    if valor is None:
        return None
    if isinstance(valor, str):
        valor = valor.strip()
        return valor or None
    return valor


def dato(titulo, valor):
    return ui.tags.div(ui.tags.dt(titulo), ui.tags.dd(valor if valor not in (None, "") else "Sin dato"))


INSTRUCCION_IA = (
    "Transcribe textualmente este video (o audio) en español, sin resumir ni corregir lo que dice la persona. Divide el texto en párrafos e indica al inicio de cada uno el minuto y segundo en que empieza, con el formato [mm:ss]. Si hablan varias personas, indica quién habla cuando sea posible."
)


def bloque_transcripcion():
    """Formas de obtener la transcripción: desde el enlace, desde un archivo o con la IA de cada persona."""
    return ui.tags.div(
        ui.tags.h3("Obtener la transcripción"),
        ui.tags.p(
            "Desde el enlace, la plataforma usa los subtítulos del video y, si no tiene, transcribe el audio en "
            "este navegador. Desde un archivo, el video o audio no sale de su computador. Si el cuadro ya tiene "
            "texto, se reemplaza.",
            class_="ayuda",
        ),
        ui.tags.div(
            ui.input_action_button("reg_tr_enlace", "Desde el enlace del discurso", class_="btn-secundario"),
            ui.tags.button("Desde un archivo de video o audio", type="button", class_="btn-secundario",
                           onclick="barometroTranscriptor.elegirArchivo('reg_transcripcion', 'tr_estado')"),
            class_="botones-transcripcion",
        ),
        ui.tags.p(id="tr_estado", class_="estado-transcripcion", role="status", aria_live="polite"),
        ui.tags.details(
            ui.tags.summary("Usar su propia IA (Gemini, ChatGPT u otra)"),
            ui.tags.p("Suba el video o el audio a la IA que usa normalmente, pegue esta instrucción y copie aquí "
                      "la transcripción que le entregue. Revísela: las IA a veces resumen u omiten partes."),
            ui.tags.pre(INSTRUCCION_IA, id="tr_instruccion", class_="instruccion-ia"),
            ui.tags.button("Copiar instrucción", type="button", class_="btn-secundario",
                           onclick="barometroTranscriptor.copiarInstruccion(this, 'tr_instruccion')"),
            class_="ayuda-ia",
        ),
        class_="bloque-transcripcion",
    )


# Panel ------------------------------------------------------------------

def panel():
    return ui.nav_panel(
        "Panel de codificación",
        ui.head_content(ui.tags.script(src="panel.js")),
        ui.tags.section(ui.output_ui("eq_contenido"), class_="contenedor ancho bloque"),
        value="equipo",
    )


def server(input, output, session):
    usuario_id = reactive.value(None)
    vista = reactive.value("lista")
    discurso_id = reactive.value(None)
    paso_registro = reactive.value(0)
    paso_cod = reactive.value(0)
    version = reactive.value(0)
    mensaje = reactive.value(None)
    ultimo_guardado = reactive.value(None)
    lista_origen = reactive.value("lista")
    orden = reactive.value(("codigo", False))  # columna y si va de mayor a menor

    def leer(nombre, defecto=None):
        try:
            return input[nombre]()
        except Exception:  # el campo aún no existe en la pantalla
            return defecto

    def ir(nueva_vista, did=None):
        if nueva_vista in ("lista", "mios", "otros", "usuarios"):
            lista_origen.set(nueva_vista)
        mensaje.set(None)
        ultimo_guardado.set(None)
        discurso_id.set(did)
        paso_registro.set(0)
        paso_cod.set(0)
        vista.set(nueva_vista)

    # Contenido principal ------------------------------------------------

    @render.ui
    def eq_contenido():
        if not PANEL_ACTIVO:
            return ui.TagList(
                ui.tags.h1("Panel de codificación"),
                ui.tags.p(
                    "Espacio del equipo de investigación para registrar y codificar discursos. "
                    "El acceso se habilitará próximamente.",
                    class_="entradilla",
                ),
            )
        if usuario_id() is None:
            return pantalla_acceso()
        v = vista()
        if v == "registro":
            return pantalla_registro()
        if v == "codificar":
            return pantalla_codificar()
        if v == "ficha":
            return pantalla_ficha()
        if v == "asignar" and es_admin():
            return pantalla_asignar()
        if v == "usuarios" and es_admin():
            return pantalla_usuarios()
        if v == "otros":
            return pantalla_lista("otros")
        if v == "mios":
            return pantalla_lista("mios")
        return pantalla_lista("todos" if es_admin() else "mios")

    def es_admin():
        return usuario_id() is not None and bd.es_administracion(usuario_id())

    def menu_panel():
        if es_admin():
            opciones = [("lista", "Todos los discursos"), ("mios", "Mis discursos"), ("usuarios", "Usuarios")]
        else:
            opciones = [("lista", "Mis discursos"), ("otros", "Otros discursos (solo consulta)")]
        actual = vista()
        return ui.tags.nav(
            *[
                ui.tags.button(
                    texto, type="button",
                    class_="menu-panel" + (" activo" if v == actual else ""),
                    onclick=f"barometroAccion('eq_menu', '{v}')",
                )
                for v, texto in opciones
            ],
            class_="menu-panel-barra",
        )

    def encabezado(titulo, *acciones, volver=None):
        """Encabezado de cada pantalla. Con volver, muestra un botón visible para regresar a la lista."""
        u = bd.obtener_usuario(usuario_id())
        nombre = (u["nombre_visible"] + (" (administración)" if u["rol"] == "administracion" else "")) if u else ""
        izquierda = [ui.tags.h1(titulo)]
        if volver:
            izquierda.insert(0, ui.input_action_button("eq_volver", volver, class_="btn-secundario btn-volver"))
        return ui.TagList(
            ui.tags.div(
                ui.tags.div(*izquierda, class_="encabezado-titulo"),
                ui.tags.div(
                    *acciones,
                    ui.tags.span(nombre, class_="usuario-actual"),
                    ui.input_action_link("eq_salir", "Salir", class_="enlace-discreto"),
                    class_="encabezado-acciones",
                ),
                class_="encabezado-panel",
            ),
            ui.tags.p(AVISO_PRUEBA, class_="aviso aviso-prueba") if MODO_PRUEBA else None,
            None if volver else menu_panel(),
        )

    @reactive.effect
    @reactive.event(input.eq_menu)
    def _menu():
        version.set(version() + 1)
        ir(input.eq_menu()["valor"])

    # Acceso (modo desarrollo) -------------------------------------------

    def pantalla_acceso():
        if MODO_PRUEBA:
            return ui.TagList(
                ui.tags.h1("Panel de codificación"),
                ui.tags.p(AVISO_PRUEBA, class_="aviso"),
                ui.tags.div(
                    ui.input_text("eq_correo", "Correo", width="100%", autocomplete="username"),
                    ui.input_password("eq_clave", "Contraseña", width="100%"),
                    ui.input_action_button("eq_ingresar", "Entrar", class_="btn-principal"),
                    ui.output_ui("eq_msg_acceso"),
                    class_="angosto",
                ),
            )
        usuarios_ = bd.listar_usuarios()
        opciones = {str(u["id"]): f"{u['nombre_visible']} ({u['correo']})" for u in usuarios_}
        entrar = (
            ui.TagList(
                ui.input_select("eq_usuario", "Entrar como", opciones, width="100%"),
                ui.input_action_button("eq_entrar", "Entrar", class_="btn-principal"),
            )
            if opciones
            else ui.tags.p("Todavía no hay usuarios de prueba. Cree uno abajo.")
        )
        return ui.TagList(
            ui.tags.h1("Panel de codificación"),
            ui.tags.p(
                "Modo de desarrollo: base de datos local y usuarios de prueba, sin contraseña. "
                "En la plataforma publicada, el acceso será con correo y contraseña.",
                class_="aviso",
            ),
            ui.tags.div(
                entrar,
                ui.tags.h3("Crear usuario de prueba", class_="separado"),
                ui.input_text("eq_nuevo_nombre", "Nombre visible", width="100%"),
                ui.input_text("eq_nuevo_correo", "Correo", width="100%"),
                ui.input_checkbox("eq_nuevo_admin", "Con permisos de administración"),
                ui.input_action_button("eq_crear_usuario", "Crear usuario", class_="btn-secundario"),
                ui.output_ui("eq_msg_acceso"),
                class_="angosto",
            ),
        )

    @render.ui
    def eq_msg_acceso():
        return ui.tags.p(mensaje(), class_="respuesta") if mensaje() else None

    @reactive.effect
    @reactive.event(input.eq_ingresar)
    async def _ingresar():
        if not MODO_PRUEBA:
            return
        correo = (leer("eq_correo") or "").strip().lower()
        clave = leer("eq_clave") or ""
        correcto = hmac.compare_digest(correo.encode(), CORREO_PRUEBA.encode()) and \
            hmac.compare_digest(clave.encode(), CLAVE_PRUEBA.encode())
        if not correcto:
            await asyncio.sleep(1.5)  # frena los intentos repetidos
            mensaje.set("El correo o la contraseña no son correctos.")
            return
        usuario_id.set(bd.asegurar_usuario(CORREO_PRUEBA, "Usuario de prueba", "administracion"))
        ir("lista")

    @reactive.effect
    @reactive.event(input.eq_entrar)
    def _entrar():
        if not MODO_DESARROLLO:
            return
        if leer("eq_usuario"):
            usuario_id.set(int(input.eq_usuario()))
            ir("lista")

    @reactive.effect
    @reactive.event(input.eq_crear_usuario)
    def _crear_usuario():
        if not MODO_DESARROLLO:
            return
        nombre = vacio_a_none(leer("eq_nuevo_nombre"))
        correo = vacio_a_none(leer("eq_nuevo_correo"))
        if not nombre or not correo or "@" not in correo:
            mensaje.set("Escriba un nombre y un correo válido.")
            return
        try:
            nuevo = bd.crear_usuario(correo, nombre, "administracion" if leer("eq_nuevo_admin") else "usuario")
        except Exception:
            mensaje.set("Ya existe un usuario con ese correo.")
            return
        usuario_id.set(nuevo)
        ir("lista")

    @reactive.effect
    @reactive.event(input.eq_salir)
    def _salir():
        usuario_id.set(None)
        ir("lista")

    # Listas de discursos ---------------------------------------------------

    def pantalla_lista(alcance):
        titulos = {"todos": "Todos los discursos", "mios": "Mis discursos", "otros": "Otros discursos"}
        notas = {
            "todos": "Todos los discursos registrados, con sus encargados y el estado de cada codificación.",
            "mios": "Discursos asignados a usted. Su codificación es individual: nadie más la ve mientras codifica.",
            "otros": "Discursos que no tiene asignados, para consultarlos como ejemplos. No se pueden modificar.",
        }
        filtros = None
        if alcance == "todos":
            usuarios_ = bd.listar_usuarios()
            filtros = ui.tags.div(
                ui.input_select("eq_f_encargado", "Encargado",
                                {"": "Todos", "ninguno": "Sin encargado", **{str(u["id"]): u["nombre_visible"] for u in usuarios_}}),
                ui.input_select("eq_f_codificacion", "Codificación",
                                {"": "Todas", "pendientes": "Con codificaciones pendientes",
                                 "completas": "Todas codificadas", "baja": "Con confianza baja"}),
                class_="filtros",
            )
        acciones = [ui.input_action_button("eq_nuevo", "Registrar discurso", class_="btn-principal")] if alcance != "otros" else []
        return ui.TagList(
            encabezado(titulos[alcance], *acciones),
            ui.tags.p(notas[alcance], class_="nota-lista"),
            filtros,
            ui.output_ui("eq_tabla"),
        )

    @render.ui
    def eq_tabla():
        version()
        v = vista()
        if v not in ("lista", "mios", "otros"):
            return None
        alcance = v if v in ("mios", "otros") else ("todos" if es_admin() else "mios")
        filas = bd.listar_discursos(usuario_id(), alcance)
        if alcance == "todos":
            filas = filtrar_admin(filas, leer("eq_f_encargado", ""), leer("eq_f_codificacion", ""))
        if not filas:
            vacio = {
                "todos": "No hay discursos que coincidan.",
                "mios": "No tiene discursos asignados. Puede registrar uno nuevo.",
                "otros": "No hay otros discursos registrados.",
            }[alcance]
            return ui.tags.p(vacio, class_="vacio-lista")
        columnas = {
            "todos": [("Código", "codigo"), ("Candidatura", "candidatura"), ("Fecha", "fecha"),
                      ("Selección", "estado"), ("Encargados y codificación", "encargados"), ("", None)],
            "mios": [("Código", "codigo"), ("Candidatura", "candidatura"), ("Fecha", "fecha"),
                     ("Plataforma", "plataforma"), ("Selección", "estado"), ("Mi codificación", "mi_codificacion"),
                     ("", None)],
            "otros": [("Código", "codigo"), ("Candidatura", "candidatura"), ("Fecha", "fecha"),
                      ("Plataforma", "plataforma"), ("Selección", "estado"),
                      ("Codificaciones terminadas", "n_enviadas"), ("", None)],
        }[alcance]
        clave_orden, descendente = orden()
        if clave_orden not in [c for _, c in columnas if c]:
            clave_orden, descendente = "codigo", False
        filas = ordenar(filas, clave_orden, descendente)

        def encabezado_columna(titulo, clave):
            if clave is None:
                return ui.tags.th(titulo)
            activa = clave == clave_orden
            flecha = ("▼" if descendente else "▲") if activa else "↕"
            return ui.tags.th(
                ui.tags.button(
                    titulo, ui.tags.span(flecha, class_="flecha-orden", aria_hidden="true"),
                    type="button", class_="orden-columna" + (" activa" if activa else ""),
                    onclick=f"barometroAccion('eq_ordenar', '{clave}')",
                    title="Ordenar por esta columna",
                ),
                aria_sort=("descending" if descendente else "ascending") if activa else "none",
            )

        return ui.TagList(
            ui.tags.p(f"{len(filas)} discursos. Haga clic en el título de una columna para ordenar.",
                      class_="nota-lista"),
            ui.tags.table(
                ui.tags.thead(ui.tags.tr(*[encabezado_columna(t, c) for t, c in columnas])),
                ui.tags.tbody(*[fila_lista(f, alcance) for f in filas]),
                class_="tabla tabla-lista",
            ),
        )

    def ordenar(filas, clave, descendente):
        """Ordena la lista por una columna. Los textos van en orden alfabético sin distinguir tildes
        ni mayúsculas; las filas sin dato quedan siempre al final."""
        def valor(f):
            if clave == "codigo":
                return bd._sin_tildes(f["codigo"])
            if clave == "candidatura":
                return (bd._clave_apellido(f["apellidos"]), bd._sin_tildes(f["nombres"]))
            if clave == "fecha":
                return f["fecha"]
            if clave == "plataforma":
                return bd._sin_tildes(etiqueta(cat.PLATAFORMAS, f["plataforma"], "")) or None
            if clave == "estado":
                return bd._sin_tildes(etiqueta(cat.ESTADOS, f["estado"], "")) or None
            if clave == "encargados":
                nombres = sorted(bd._sin_tildes(e["nombre_visible"]) for e in f["encargados"])
                return nombres[0] if nombres else None
            if clave == "mi_codificacion":
                return bd._sin_tildes(estado_codificacion(f["mi_codificacion"]))
            if clave == "n_enviadas":
                return f["n_enviadas"] or 0
            return None

        con_dato = [f for f in filas if valor(f) is not None]
        sin_dato = [f for f in filas if valor(f) is None]
        # Desempate por código, para que el orden sea siempre el mismo
        con_dato.sort(key=lambda f: f["codigo"])
        con_dato.sort(key=valor, reverse=descendente)
        return con_dato + sorted(sin_dato, key=lambda f: f["codigo"])

    @reactive.effect
    @reactive.event(input.eq_ordenar)
    def _ordenar():
        clave = input.eq_ordenar()["valor"]
        actual, descendente = orden()
        orden.set((clave, not descendente) if clave == actual else (clave, False))

    def filtrar_admin(filas, encargado, codificacion):
        resultado = []
        for f in filas:
            enc = f["encargados"]
            if encargado == "ninguno" and enc:
                continue
            if encargado not in ("", "ninguno") and not any(str(e["usuario_id"]) == encargado for e in enc):
                continue
            if codificacion == "pendientes" and not any(e["estado_codificacion"] != "enviada" for e in enc):
                continue
            if codificacion == "completas" and (not enc or any(e["estado_codificacion"] != "enviada" for e in enc)):
                continue
            if codificacion == "baja" and not f["n_baja"]:
                continue
            resultado.append(f)
        return resultado

    def boton(texto, accion, did, principal=False, peligro=False):
        clase = "btn-tabla" + (" principal" if principal else "") + (" peligro" if peligro else "")
        return ui.tags.button(texto, type="button", class_=clase, onclick=f"barometroAccion('{accion}', {did})")

    def estado_codificacion(estado):
        return cat.ESTADOS_CODIFICACION.get(estado, "Sin codificar")

    def fila_lista(f, alcance):
        celdas = [
            ui.tags.td(ui.tags.strong(f["codigo"])),
            ui.tags.td(f"{f['nombres']} {f['apellidos']}"),
            ui.tags.td(f["fecha"].strftime("%d/%m/%Y") if f["fecha"] else "Sin fecha"),
        ]
        estado = ui.tags.td(ui.tags.span(etiqueta(cat.ESTADOS, f["estado"]), class_=f"estado estado-{f['estado']}"))
        # La marca de recodificar la ve la administración (cualquier confianza baja) y cada usuario
        # solo sobre su propia codificación, para no revelar codificaciones ajenas.
        if alcance == "todos":
            sugerido = bool(f["n_baja"])
        elif alcance == "mios":
            sugerido = f["mi_codificacion"] == "enviada" and f["mi_confianza"] == "baja"
        else:
            sugerido = False
        marca = ui.tags.span("Sugerido para recodificar", class_="marca-revision") if sugerido else None
        if alcance == "todos":
            encargados = [
                ui.tags.span(
                    ui.tags.span(e["nombre_visible"], class_="encargado-nombre"),
                    ui.tags.span(estado_codificacion(e["estado_codificacion"]),
                                 class_=f"cod-estado cod-{e['estado_codificacion'] or 'pendiente'}"),
                    class_="encargado",
                )
                for e in f["encargados"]
            ] or [ui.tags.span("Sin encargado", class_="sin-encargado")]
            asignado = any(e["usuario_id"] == usuario_id() for e in f["encargados"])
            celdas += [
                estado,
                ui.tags.td(*encargados, marca),
                ui.tags.td(
                    boton("Asignar", "eq_accion_asignar", f["id"], principal=True),
                    boton("Ficha", "eq_accion_ficha", f["id"]),
                    boton("Editar registro", "eq_accion_editar", f["id"]),
                    boton("Codificar", "eq_accion_codificar", f["id"]) if asignado else None,
                    boton("Eliminar", "eq_accion_eliminar", f["id"], peligro=True),
                    class_="acciones",
                ),
            ]
        elif alcance == "mios":
            mi = f["mi_codificacion"]
            texto = "Continuar" if mi == "borrador" else ("Revisar" if mi == "enviada" else "Codificar")
            celdas += [
                ui.tags.td(etiqueta(cat.PLATAFORMAS, f["plataforma"])),
                estado,
                ui.tags.td(estado_codificacion(mi), marca),
                ui.tags.td(
                    boton(texto, "eq_accion_codificar", f["id"], principal=True),
                    boton("Ficha", "eq_accion_ficha", f["id"]),
                    boton("Editar registro", "eq_accion_editar", f["id"]),
                    boton("Eliminar", "eq_accion_eliminar", f["id"], peligro=True)
                    if (es_admin() or f["creado_por"] == usuario_id()) else None,
                    class_="acciones",
                ),
            ]
        else:
            celdas += [
                ui.tags.td(etiqueta(cat.PLATAFORMAS, f["plataforma"])),
                estado,
                ui.tags.td(str(f["n_enviadas"] or 0)),
                ui.tags.td(boton("Ver ficha", "eq_accion_ficha", f["id"], principal=True), class_="acciones"),
            ]
        return ui.tags.tr(*celdas)

    @reactive.effect
    @reactive.event(input.eq_nuevo)
    def _nuevo():
        ir("registro", None)

    @reactive.effect
    @reactive.event(input.eq_accion_codificar)
    def _a_codificar():
        did = int(input.eq_accion_codificar()["valor"])
        if not bd.esta_asignado(did, usuario_id()):
            ui.notification_show("Este discurso no está asignado a usted.", type="warning")
            return
        ir("codificar", did)

    @reactive.effect
    @reactive.event(input.eq_accion_ficha)
    def _a_ficha():
        ir("ficha", int(input.eq_accion_ficha()["valor"]))

    @reactive.effect
    @reactive.event(input.eq_accion_editar)
    def _a_editar():
        did = int(input.eq_accion_editar()["valor"])
        if not (es_admin() or bd.esta_asignado(did, usuario_id())):
            ui.notification_show("Solo puede editar discursos asignados a usted.", type="warning")
            return
        ir("registro", did)

    por_eliminar = reactive.value(None)

    @reactive.effect
    @reactive.event(input.eq_accion_eliminar)
    def _pedir_eliminar():
        did = int(input.eq_accion_eliminar()["valor"])
        d = bd.obtener_discurso(did)
        if d is None or not (es_admin() or d["creado_por"] == usuario_id()):
            ui.notification_show("Solo la administración o quien registró el discurso puede eliminarlo.", type="warning")
            return
        n_cod = len(bd.codificaciones_enviadas(did))
        aviso = (f" Tiene {n_cod} codificación terminada, que también se eliminará." if n_cod == 1 else
                 f" Tiene {n_cod} codificaciones terminadas, que también se eliminarán." if n_cod else "")
        por_eliminar.set(did)
        ui.modal_show(ui.modal(
            ui.tags.p(f"¿Está seguro de eliminar el discurso {d['codigo']}?{aviso} Esta acción no se puede deshacer."),
            title="Eliminar discurso",
            footer=ui.TagList(
                ui.modal_button("Cancelar", class_="btn-secundario"),
                ui.input_action_button("eq_confirmar_eliminar", "Eliminar", class_="btn-peligro"),
            ),
            easy_close=True,
        ))

    @reactive.effect
    @reactive.event(input.eq_confirmar_eliminar)
    def _eliminar():
        did = por_eliminar()
        ui.modal_remove()
        if did is None:
            return
        d = bd.obtener_discurso(did)
        if d is not None and (es_admin() or d["creado_por"] == usuario_id()):
            bd.eliminar_discurso(did)
            ui.notification_show(f"Discurso {d['codigo']} eliminado.", duration=3)
        por_eliminar.set(None)
        version.set(version() + 1)

    @reactive.effect
    @reactive.event(input.eq_accion_asignar)
    def _a_asignar():
        if es_admin():
            ir("asignar", int(input.eq_accion_asignar()["valor"]))

    @reactive.effect
    @reactive.event(input.eq_volver)
    def _volver():
        if vista() == "codificar":
            guardar_borrador()
        version.set(version() + 1)
        ir(lista_origen())

    # Asignación (administración) -------------------------------------------

    def pantalla_asignar():
        did = discurso_id()
        d = dict(bd.obtener_discurso(did))
        cand = next((c for c in bd.candidaturas_de(d["eleccion_id"]) if c["id"] == d["candidatura_id"]), None)
        actuales = [str(e["usuario_id"]) for e in bd.asignados_por_discurso().get(did, [])]
        usuarios_ = bd.listar_usuarios()
        return ui.TagList(
            encabezado(f"Asignar {d['codigo']}", volver="Volver a la lista"),
            ui.tags.div(
                ui.tags.p(
                    f"{bd.nombre_candidatura(cand) if cand else ''}. "
                    + (d["fecha"].strftime("%d/%m/%Y") if d.get("fecha") else "Sin fecha")
                    + f". {etiqueta(cat.PLATAFORMAS, d.get('plataforma'))}.",
                    class_="entradilla",
                ),
                ui.input_checkbox_group(
                    "asig_usuarios", "Encargados de codificar este discurso",
                    {str(u["id"]): u["nombre_visible"] for u in usuarios_}, selected=actuales,
                ),
                ui.tags.p(
                    "Al asignar el discurso a dos o más personas, cada una lo codifica por separado y "
                    "se puede medir el acuerdo entre ellas.",
                    class_="ayuda",
                ),
                ui.input_action_button("asig_guardar", "Guardar asignación", class_="btn-principal"),
                class_="formulario-pasos",
            ),
        )

    @reactive.effect
    @reactive.event(input.asig_guardar)
    def _asig_guardar():
        if not es_admin():
            return
        bd.asignar(discurso_id(), [int(x) for x in (leer("asig_usuarios") or [])], usuario_id())
        version.set(version() + 1)
        ir("lista")
        ui.notification_show("Asignación guardada.", duration=3)

    # Usuarios (administración) ------------------------------------------------

    def pantalla_usuarios():
        version()
        filas = bd.listar_todos_usuarios()
        tabla = ui.tags.table(
            ui.tags.thead(ui.tags.tr(*[ui.tags.th(t) for t in
                ["Nombre", "Correo", "Rol", "Estado", "Discursos asignados", "Discursos codificados", ""]])),
            ui.tags.tbody(*[
                ui.tags.tr(
                    ui.tags.td(ui.tags.strong(u["nombre_visible"])),
                    ui.tags.td(u["correo"]),
                    ui.tags.td(cat.ROLES.get(u["rol"], u["rol"])),
                    ui.tags.td("Activo" if u["activo"] else "Inactivo"),
                    ui.tags.td(str(u["n_asignados"] or 0)),
                    ui.tags.td(str(u["n_enviadas"] or 0)),
                    ui.tags.td(
                        None if u["id"] == usuario_id() or u["correo"] == bd.CORREO_NO_IDENTIFICADO else boton(
                            "Desactivar" if u["activo"] else "Activar", "eq_accion_activo", u["id"]),
                        class_="acciones",
                    ),
                )
                for u in filas
            ]),
            class_="tabla tabla-lista",
        )
        if MODO_PRUEBA:
            return ui.TagList(
                encabezado("Usuarios"),
                tabla,
                ui.tags.p("En la versión de prueba no se pueden crear usuarios. Se habilitará con el inicio de "
                          "sesión definitivo.", class_="nota-lista"),
            )
        return ui.TagList(
            encabezado("Usuarios"),
            tabla,
            ui.tags.div(
                ui.tags.h2("Crear usuario"),
                ui.input_text("usu_nombre", "Nombre", width="100%"),
                ui.input_text("usu_correo", "Correo", width="100%"),
                ui.input_select("usu_rol", "Rol", cat.ROLES, width="100%"),
                ui.tags.p(
                    "En la versión publicada, la persona recibirá un correo para crear su contraseña.",
                    class_="ayuda",
                ),
                ui.input_action_button("usu_crear", "Crear usuario", class_="btn-principal"),
                ui.output_ui("usu_mensaje"),
                class_="angosto separado",
            ),
        )

    @render.ui
    def usu_mensaje():
        return ui.tags.p(mensaje(), class_="aviso-error") if mensaje() and vista() == "usuarios" else None

    @reactive.effect
    @reactive.event(input.usu_crear)
    def _usu_crear():
        if not es_admin() or MODO_PRUEBA:
            return
        nombre = vacio_a_none(leer("usu_nombre"))
        correo = vacio_a_none(leer("usu_correo"))
        if not nombre or not correo or "@" not in correo:
            mensaje.set("Escriba un nombre y un correo válido.")
            return
        try:
            bd.crear_usuario(correo, nombre, leer("usu_rol") or "usuario")
        except Exception:
            mensaje.set("Ya existe un usuario con ese correo.")
            return
        version.set(version() + 1)
        ir("usuarios")
        ui.notification_show(f"Usuario {nombre} creado.", duration=3)

    @reactive.effect
    @reactive.event(input.eq_accion_activo)
    def _usu_activo():
        if not es_admin():
            return
        uid = int(input.eq_accion_activo()["valor"])
        u = bd.obtener_usuario(uid)
        if u and uid != usuario_id():
            bd.cambiar_activo(uid, not u["activo"])
            version.set(version() + 1)

    # Registro ----------------------------------------------------------

    def pantalla_registro():
        did = discurso_id()
        d = dict(bd.obtener_discurso(did)) if did else {}
        elecciones = bd.elecciones_activas()
        eleccion_id = d.get("eleccion_id") or (elecciones[0]["id"] if elecciones else None)
        cands = bd.candidaturas_de(eleccion_id) if eleccion_id else []
        opciones_cand = {"": "Seleccione la candidatura"}
        opciones_cand.update({str(c["id"]): f"{bd.nombre_candidatura(c)} ({c['partido']})" for c in cands})
        otros = bd.codigos_de_discursos(excluir=did)
        opciones_original = {"": "Esta es la intervención original"}
        opciones_original.update({str(f["id"]): f"{f['codigo']}, {f['nombres']} {f['apellidos']}" for f in otros})

        def val(clave, defecto=""):
            v = d.get(clave)
            return defecto if v is None else v

        paso_identificacion = ui.TagList(
            ui.tags.h2("Identificación"),
            ui.tags.p("Indique quién pronunció el discurso. Si es una republicación de un discurso ya registrado, "
                      "vincúlelo: las copias no cuentan como discursos nuevos.", class_="ayuda-paso"),
            ui.input_select("reg_eleccion", "Elección", {str(e["id"]): e["nombre"] for e in elecciones},
                            selected=str(eleccion_id) if eleccion_id else None, width="100%"),
            ui.input_select("reg_candidatura", "Candidatura", opciones_cand,
                            selected=str(val("candidatura_id")), width="100%"),
            ui.input_select("reg_original", "¿Es una republicación de otro discurso ya registrado?",
                            opciones_original, selected=str(val("intervencion_original_id")), width="100%"),
            ui.tags.p(
                "El código del discurso se asigna automáticamente al guardar"
                + (f". Código actual: {d['codigo']}." if d.get("codigo") else "."),
                class_="ayuda",
            ),
        )
        paso_procedencia = ui.TagList(
            ui.tags.h2("Procedencia"),
            ui.tags.p("Dónde, cuándo y en qué formato se dijo el discurso.", class_="ayuda-paso"),
            ui.tags.div(
                ui.input_date("reg_fecha", "Fecha de emisión o publicación",
                              value=d.get("fecha") or date.today(), language="es", format="dd/mm/yyyy"),
                ui.input_checkbox("reg_sin_fecha", "No se conoce la fecha exacta", value=bool(did and not d.get("fecha"))),
                class_="fila-campos",
            ),
            ui.input_select("reg_etapa", "Etapa electoral", cat.opciones(cat.ETAPAS), selected=val("etapa"), width="100%"),
            ui.input_select("reg_tipo", "Tipo de intervención", cat.opciones(cat.TIPOS_INTERVENCION),
                            selected=val("tipo_intervencion"), width="100%"),
            ui.input_select("reg_plataforma", "Plataforma o medio", cat.opciones(cat.PLATAFORMAS),
                            selected=val("plataforma"), width="100%"),
            ui.input_text("reg_url", "URL o fuente verificable", value=val("url"), placeholder="https://", width="100%"),
            ui.input_text("reg_cuenta", "Fuente original o cuenta emisora", value=val("fuente_cuenta"), width="100%"),
            ui.input_text_area("reg_contexto", "Contexto breve", value=val("contexto"), rows=3, width="100%"),
        )
        paso_material = ui.TagList(
            ui.tags.h2("Material"),
            ui.tags.p("Con qué se cuenta para analizarlo: el discurso completo, una parte, fragmentos citados por "
                      "la prensa o solo una descripción. Si solo hay descripción, el discurso no se codifica.",
                      class_="ayuda-paso"),
            ui.input_select("reg_material", "Material analizado", cat.opciones(cat.MATERIAL),
                            selected=val("material"), width="100%"),
            bloque_transcripcion(),
            ui.input_text_area(
                "reg_transcripcion", "Transcripción o fragmentos", value=val("transcripcion"), rows=14, width="100%",
                placeholder="Pegue aquí la transcripción. Si es audio o video, conviene incluir los minutos, por ejemplo: 04:12 texto...",
            ),
        )
        paso_circulacion = ui.TagList(
            ui.tags.h2("Circulación"),
            ui.tags.p("Cuánta gente vio o escuchó el discurso. Esta cifra sirve para decidir si el discurso entra "
                      "al análisis y para medir su audiencia; no cambia sus puntuaciones.", class_="ayuda-paso"),
            ui.input_select("reg_metrica_tipo", "Tipo de métrica", cat.opciones(cat.TIPOS_METRICA),
                            selected=val("metrica_tipo"), width="100%"),
            ui.panel_conditional(
                "input.reg_metrica_tipo !== '' && input.reg_metrica_tipo !== 'no_disponible'",
                ui.input_text("reg_metrica_valor", "Valor",
                              value=str(d["metrica_valor"]) if d.get("metrica_valor") is not None else "",
                              placeholder="Por ejemplo, 177915", width="100%"),
                ui.input_radio_buttons("reg_metrica_exactitud", "Exactitud", cat.EXACTITUD,
                                       selected=val("metrica_exactitud", "exacta")),
                ui.tags.p("Si la cifra es del tipo \"más de 500.000\", registre 500.000 y marque Aproximada.", class_="ayuda"),
                ui.input_date("reg_metrica_fecha", "Fecha de consulta",
                              value=d.get("metrica_fecha_consulta") or date.today(), language="es", format="dd/mm/yyyy"),
            ),
        )
        paso_seleccion = ui.TagList(
            ui.tags.h2("Selección"),
            ui.tags.p("Indique si el discurso cumple los criterios para entrar a los resultados del Barómetro. "
                      "Es distinto de la codificación: un discurso puede estar codificado y tener la selección pendiente.",
                      class_="ayuda-paso"),
            ui.tags.dl(
                *[ui.tags.div(ui.tags.dt(cat.ESTADOS[k]), ui.tags.dd(v)) for k, v in cat.EXPLICACION_ESTADOS.items()],
                class_="explicacion-estados",
            ),
            ui.input_select("reg_estado", "Estado de selección", cat.opciones(cat.ESTADOS), selected=val("estado", "pendiente"), width="100%"),
            ui.panel_conditional(
                "input.reg_estado === 'excluido'",
                ui.input_select("reg_motivo", "Motivo de exclusión", cat.opciones(cat.MOTIVOS_EXCLUSION),
                                selected=val("motivo_exclusion"), width="100%"),
            ),
            ui.input_text_area("reg_justificacion", "Justificación de inclusión o exclusión",
                               value=val("justificacion_inclusion"), rows=3, width="100%"),
            ui.input_text_area("reg_comentarios", "Comentarios (opcional)", value=val("comentarios"), rows=3, width="100%"),
        )
        paso_revision = ui.TagList(
            ui.tags.h2("Revisión"),
            ui.tags.p("Revise los datos antes de guardar. Puede volver a cualquier paso con la barra de arriba.",
                      class_="ayuda-paso"),
            ui.output_ui("reg_resumen"),
            ui.input_action_button("reg_guardar", "Guardar discurso", class_="btn-principal"),
        )
        pasos = [paso_identificacion, paso_procedencia, paso_material, paso_circulacion, paso_seleccion, paso_revision]
        return ui.TagList(
            encabezado(f"Editar {d['codigo']}" if did else "Registrar discurso",
                       volver="Volver a la lista"),
            ui.output_ui("reg_barra"),
            ui.tags.div(
                ui.navset_hidden(*[ui.nav_panel(str(i), p, value=str(i)) for i, p in enumerate(pasos)], id="reg_pasos"),
                ui.output_ui("reg_aviso"),
                ui.tags.div(
                    ui.input_action_button("reg_anterior", "Anterior", class_="btn-secundario"),
                    ui.input_action_button("reg_siguiente", "Siguiente", class_="btn-principal"),
                    class_="botones-paso",
                ),
                class_="formulario-pasos",
            ),
        )

    @render.ui
    def reg_barra():
        return barra_pasos(PASOS_REGISTRO, paso_registro(), "reg_ir", "reg_siguiente")

    @render.ui
    def reg_aviso():
        return ui.tags.p(mensaje(), class_="aviso-error") if mensaje() and vista() == "registro" else None

    @reactive.effect
    @reactive.event(input.reg_eleccion)
    def _cambia_eleccion():
        if vista() != "registro" or not leer("reg_eleccion"):
            return
        cands = bd.candidaturas_de(int(input.reg_eleccion()))
        opciones = {"": "Seleccione la candidatura"}
        opciones.update({str(c["id"]): f"{bd.nombre_candidatura(c)} ({c['partido']})" for c in cands})
        actual = leer("reg_candidatura", "")
        ui.update_select("reg_candidatura", choices=opciones, selected=actual if actual in opciones else "")

    def validar_registro(paso):
        if paso == 0 and not leer("reg_candidatura"):
            return "Seleccione la candidatura."
        if paso == 1:
            faltan = [n for k, n in [("reg_etapa", "etapa"), ("reg_tipo", "tipo de intervención"),
                                     ("reg_plataforma", "plataforma")] if not leer(k)]
            if faltan:
                return "Falta: " + ", ".join(faltan) + "."
            if not vacio_a_none(leer("reg_url")) and not vacio_a_none(leer("reg_cuenta")):
                return "Indique al menos la URL o la fuente o cuenta emisora."
        if paso == 2 and not leer("reg_material"):
            return "Seleccione el material analizado."
        if paso == 3:
            tipo = leer("reg_metrica_tipo")
            if not tipo:
                return "Seleccione el tipo de métrica (o No disponible)."
            if tipo != "no_disponible":
                valor = re.sub(r"[^\d]", "", leer("reg_metrica_valor") or "")
                if not valor:
                    return "Escriba el valor de la métrica, solo con números."
        if paso == 4:
            if not leer("reg_estado"):
                return "Seleccione el estado."
            if leer("reg_estado") == "excluido" and not leer("reg_motivo"):
                return "Seleccione el motivo de exclusión."
        return None

    def mover_registro(destino):
        actual = paso_registro()
        if destino > actual:
            for p in range(actual, destino):
                error = validar_registro(p)
                if error:
                    mensaje.set(error)
                    ui.update_navset("reg_pasos", selected=str(p))
                    paso_registro.set(p)
                    return
        mensaje.set(None)
        destino = max(0, min(destino, len(PASOS_REGISTRO) - 1))
        paso_registro.set(destino)
        ui.update_navset("reg_pasos", selected=str(destino))

    @reactive.effect
    @reactive.event(input.reg_siguiente)
    def _reg_sig():
        mover_registro(paso_registro() + 1)

    @reactive.effect
    @reactive.event(input.reg_anterior)
    def _reg_ant():
        mover_registro(paso_registro() - 1)

    @reactive.effect
    @reactive.event(input.reg_ir)
    def _reg_ir():
        mover_registro(int(input.reg_ir()["valor"]))

    def datos_registro():
        tipo = leer("reg_metrica_tipo") or None
        con_metrica = tipo and tipo != "no_disponible"
        valor = re.sub(r"[^\d]", "", leer("reg_metrica_valor") or "")
        estado = leer("reg_estado") or "pendiente"
        return {
            "eleccion_id": int(leer("reg_eleccion")),
            "candidatura_id": int(leer("reg_candidatura")),
            "intervencion_original_id": int(leer("reg_original")) if leer("reg_original") else None,
            "fecha": None if leer("reg_sin_fecha") else leer("reg_fecha"),
            "etapa": leer("reg_etapa") or None,
            "tipo_intervencion": leer("reg_tipo") or None,
            "plataforma": leer("reg_plataforma") or None,
            "url": vacio_a_none(leer("reg_url")),
            "fuente_cuenta": vacio_a_none(leer("reg_cuenta")),
            "contexto": vacio_a_none(leer("reg_contexto")),
            "transcripcion": vacio_a_none(leer("reg_transcripcion")),
            "metrica_tipo": tipo,
            "metrica_valor": int(valor) if con_metrica and valor else None,
            "metrica_exactitud": leer("reg_metrica_exactitud") if con_metrica else None,
            "metrica_fecha_consulta": leer("reg_metrica_fecha") if con_metrica else None,
            "material": leer("reg_material") or None,
            "estado": estado,
            "motivo_exclusion": leer("reg_motivo") if estado == "excluido" else None,
            "justificacion_inclusion": vacio_a_none(leer("reg_justificacion")),
            "comentarios": vacio_a_none(leer("reg_comentarios")),
        }

    @render.ui
    def reg_resumen():
        if paso_registro() != len(PASOS_REGISTRO) - 1:
            return None
        d = datos_registro()
        cand = next((c for c in bd.candidaturas_de(d["eleccion_id"]) if c["id"] == d["candidatura_id"]), None)
        metrica = "No disponible"
        if d["metrica_valor"] is not None:
            metrica = f"{d['metrica_valor']:,}".replace(",", ".") + " " + etiqueta(cat.TIPOS_METRICA, d["metrica_tipo"]).lower()
            if d["metrica_exactitud"] == "aproximada":
                metrica = "Más de " + metrica
        return ui.tags.dl(
            dato("Candidatura", bd.nombre_candidatura(cand) if cand else None),
            dato("Fecha", d["fecha"].strftime("%d/%m/%Y") if d["fecha"] else "Sin fecha exacta"),
            dato("Etapa", etiqueta(cat.ETAPAS, d["etapa"])),
            dato("Tipo de intervención", etiqueta(cat.TIPOS_INTERVENCION, d["tipo_intervencion"])),
            dato("Plataforma", etiqueta(cat.PLATAFORMAS, d["plataforma"])),
            dato("URL", d["url"]),
            dato("Material", etiqueta(cat.MATERIAL, d["material"])),
            dato("Transcripción", f"{len(d['transcripcion'])} caracteres" if d["transcripcion"] else "Sin transcripción"),
            dato("Circulación", metrica),
            dato("Selección", etiqueta(cat.ESTADOS, d["estado"])
                 + (f", {etiqueta(cat.MOTIVOS_EXCLUSION, d['motivo_exclusion']).lower()}" if d["motivo_exclusion"] else "")),
            class_="resumen",
        )

    # Transcripción desde el enlace -------------------------------------------

    async def aviso_tr(texto, tipo=""):
        await session.send_custom_message("tr_estado", {"texto": texto, "tipo": tipo,
                                                        "destino": "reg_transcripcion", "estado": "tr_estado"})

    @reactive.effect
    @reactive.event(input.reg_tr_enlace)
    async def _tr_enlace():
        url = vacio_a_none(leer("reg_url"))
        if not url:
            await aviso_tr("Primero escriba el enlace del discurso en el paso Procedencia.", "aviso")
            return
        await aviso_tr("Consultando el enlace...")
        try:
            info = await asyncio.to_thread(tr.consultar_enlace, url)
        except tr.ErrorEnlace as e:
            await aviso_tr(str(e), "error")
            return

        # Datos del video: solo llenan los campos que están vacíos
        llenados = []
        if info["plataforma"] and not leer("reg_plataforma"):
            ui.update_select("reg_plataforma", selected=info["plataforma"])
            llenados.append("plataforma")
        if info["cuenta"] and not vacio_a_none(leer("reg_cuenta")):
            ui.update_text("reg_cuenta", value=info["cuenta"])
            llenados.append("cuenta")
        fecha_actual = leer("reg_fecha")
        if info["fecha"] and (discurso_id() is None or fecha_actual in (None, date.today())):
            ui.update_date("reg_fecha", value=info["fecha"])
            ui.update_checkbox("reg_sin_fecha", value=False)
            llenados.append("fecha")
        if info["reproducciones"] is not None and not leer("reg_metrica_tipo"):
            ui.update_select("reg_metrica_tipo", selected="reproducciones")
            ui.update_text("reg_metrica_valor", value=str(info["reproducciones"]))
            ui.update_radio_buttons("reg_metrica_exactitud", selected="exacta")
            ui.update_date("reg_metrica_fecha", value=info["fecha_consulta"])
            llenados.append(f"reproducciones ({info['reproducciones']:,})".replace(",", "."))
        datos = f" Se completaron: {', '.join(llenados)}." if llenados else ""

        if info["transcripcion"]:
            ui.update_text_area("reg_transcripcion", value=info["transcripcion"])
            origen = "puestos por la cuenta" if info["origen_subtitulos"] == "manuales" else "automáticos de la plataforma"
            await aviso_tr(f"Transcripción tomada de los subtítulos {origen}. Revísela y corrija nombres o palabras "
                           f"mal entendidas.{datos}", "exito")
            return

        await aviso_tr(f"El video no tiene subtítulos. Descargando el audio para transcribirlo en este navegador "
                       f"(puede tardar unos minutos).{datos}")
        try:
            archivo = await asyncio.to_thread(tr.descargar_audio, url, info["duracion"])
        except tr.ErrorEnlace as e:
            await aviso_tr(str(e), "error")
            return
        await session.send_custom_message("tr_audio", {"url": f"audio_temporal/{archivo}",
                                                       "destino": "reg_transcripcion", "estado": "tr_estado"})

    @reactive.effect
    @reactive.event(input.reg_guardar)
    def _reg_guardar():
        for p in range(len(PASOS_REGISTRO) - 1):
            error = validar_registro(p)
            if error:
                mensaje.set(error)
                paso_registro.set(p)
                ui.update_navset("reg_pasos", selected=str(p))
                return
        bd.guardar_discurso(datos_registro(), usuario_id(), discurso_id())
        version.set(version() + 1)
        ir("lista")
        ui.notification_show("Discurso guardado.", duration=3)

    # Codificación ------------------------------------------------------

    def columna_material(d):
        cand = next((c for c in bd.candidaturas_de(d["eleccion_id"]) if c["id"] == d["candidatura_id"]), None)
        enlace = ui.tags.a("Abrir la fuente", href=d["url"], target="_blank", rel="noopener") if d.get("url") else None
        return ui.tags.aside(
            ui.tags.p(d["codigo"], class_="material-codigo"),
            ui.tags.h2(bd.nombre_candidatura(cand) if cand else ""),
            ui.tags.p(
                " · ".join(x for x in [
                    d["fecha"].strftime("%d/%m/%Y") if d.get("fecha") else "Sin fecha",
                    etiqueta(cat.PLATAFORMAS, d.get("plataforma")),
                    etiqueta(cat.TIPOS_INTERVENCION, d.get("tipo_intervencion")),
                ]),
                class_="material-datos",
            ),
            enlace,
            ui.tags.p(etiqueta(cat.MATERIAL, d.get("material")), class_="material-tipo"),
            ui.tags.h3("Contexto") if d.get("contexto") else None,
            ui.tags.p(d.get("contexto")) if d.get("contexto") else None,
            ui.tags.h3("Transcripción"),
            ui.tags.div(
                d.get("transcripcion") or "Este discurso no tiene transcripción registrada. Puede agregarla en Editar registro.",
                class_="transcripcion",
            ),
            class_="columna-material",
        )

    def pantalla_codificar():
        did = discurso_id()
        d = dict(bd.obtener_discurso(did))
        cod = bd.obtener_codificacion(did, usuario_id()) or {}
        pts = cod.get("puntuaciones", {})

        def campo(clave):
            return cod.get(clave) or ""

        pasos = [ui.TagList(
            ui.tags.h2("Los tres planos"),
            ui.tags.p("Separe la evidencia textual, el contexto comprobable y la interpretación.", class_="ayuda"),
            ui.input_text_area("cod_plano_texto", "Texto: fragmentos y recursos discursivos",
                               value=campo("plano_texto"), rows=4, width="100%"),
            ui.input_text_area("cod_plano_discursivo", "Práctica discursiva: producción, formato y circulación",
                               value=campo("plano_discursivo"), rows=4, width="100%"),
            ui.input_text_area("cod_plano_social", "Práctica social: contexto político y relaciones de poder",
                               value=campo("plano_social"), rows=4, width="100%"),
        )]
        for dim in cat.DIMENSIONES:
            c = dim["codigo"]
            p = pts.get(c, {})
            opciones = [(n, str(n), f"{n}: {desc}") for n, desc in enumerate(cat.DESCRIPTORES[c])]
            pasos.append(ui.TagList(
                ui.tags.h2(ui.tags.span(c, class_=f"codigo dim-{c.lower()}"), " ", dim["nombre"], class_="dimension-titulo"),
                ui.tags.p(dim["descripcion"], class_="ayuda"),
                ui.tags.p("Puntuación", class_="etiqueta-campo"),
                grupo_eleccion(f"cod_p_{c}", opciones, p.get("puntaje")),
                ui.input_text_area(f"cod_j_{c}", "Justificación", value=p.get("justificacion") or "", rows=4, width="100%"),
                ui.input_text_area(
                    f"cod_c_{c}", "Citas que sustentan la puntuación", value=citas_a_texto(p.get("citas", [])),
                    rows=4, width="100%",
                    placeholder="Una cita por línea. Si es audio o video, empiece con el minuto: 04:12 texto citado",
                ),
            ))
        conf = [(k, v[0], v[1]) for k, v in cat.CONFIANZA.items()]
        pasos.append(ui.TagList(
            ui.tags.h2("Confianza de la codificación"),
            ui.tags.p("¿Qué tan seguro está de las puntuaciones asignadas?", class_="ayuda"),
            grupo_eleccion("cod_confianza", conf, cod.get("confianza")),
            ui.input_text_area("cod_motivo_confianza", "Motivo (obligatorio si la confianza es media o baja)",
                               value=campo("motivo_confianza"), rows=3, width="100%"),
            ui.input_text_area("cod_comentarios", "Comentarios (opcional)", value=campo("comentarios"), rows=3, width="100%"),
        ))
        pasos.append(ui.TagList(
            ui.tags.h2("Resumen"),
            ui.output_ui("cod_resumen"),
            ui.input_action_button("cod_enviar", "Marcar como codificado", class_="btn-principal"),
            ui.tags.p("Después de marcarlo como codificado, puede volver a abrirlo para corregir su codificación.", class_="ayuda"),
        ))
        return ui.TagList(
            encabezado(f"Codificar {d['codigo']}",
                       volver="Guardar y volver a la lista"),
            ui.tags.div(
                columna_material(d),
                ui.tags.div(
                    ui.output_ui("cod_barra"),
                    ui.navset_hidden(*[ui.nav_panel(str(i), p, value=str(i)) for i, p in enumerate(pasos)], id="cod_pasos"),
                    ui.output_ui("cod_aviso"),
                    ui.tags.div(
                        ui.input_action_button("cod_anterior", "Anterior", class_="btn-secundario"),
                        ui.input_action_button("cod_siguiente", "Siguiente", class_="btn-principal"),
                        class_="botones-paso",
                    ),
                    ui.output_ui("cod_guardado"),
                    class_="columna-codificacion",
                ),
                class_="dos-columnas",
            ),
        )

    @render.ui
    def cod_barra():
        return barra_pasos(PASOS_CODIFICACION, paso_cod(), "cod_ir", "cod_siguiente")

    @render.ui
    def cod_aviso():
        return ui.tags.p(mensaje(), class_="aviso-error") if mensaje() and vista() == "codificar" else None

    @render.ui
    def cod_guardado():
        return ui.tags.p(f"Borrador guardado a las {ultimo_guardado()}.", class_="ayuda") if ultimo_guardado() else None

    def datos_codificacion():
        puntuaciones = {}
        for c in DIMS:
            valor = leer(f"cod_p_{c}")
            puntuaciones[c] = {
                "puntaje": int(valor) if valor not in (None, "") else None,
                "justificacion": vacio_a_none(leer(f"cod_j_{c}")),
                "citas": texto_a_citas(leer(f"cod_c_{c}")),
            }
        return {
            "plano_texto": vacio_a_none(leer("cod_plano_texto")),
            "plano_discursivo": vacio_a_none(leer("cod_plano_discursivo")),
            "plano_social": vacio_a_none(leer("cod_plano_social")),
            "confianza": vacio_a_none(leer("cod_confianza")),
            "motivo_confianza": vacio_a_none(leer("cod_motivo_confianza")),
            "comentarios": vacio_a_none(leer("cod_comentarios")),
            "puntuaciones": puntuaciones,
        }

    def validar_codificacion(paso, datos):
        if 1 <= paso <= 4:
            c = DIMS[paso - 1]
            p = datos["puntuaciones"][c]
            if p["puntaje"] is None:
                return f"Asigne una puntuación en {NOMBRE_DIM[c]}."
            if p["puntaje"] > 0 and not p["justificacion"]:
                return "Toda puntuación mayor que 0 necesita una justificación."
            if p["puntaje"] > 0 and not p["citas"]:
                return "Toda puntuación mayor que 0 necesita al menos una cita."
        if paso == 5:
            if not datos["confianza"]:
                return "Indique la confianza de la codificación."
            if datos["confianza"] in ("media", "baja") and not datos["motivo_confianza"]:
                return "Explique el motivo de la confianza media o baja."
        return None

    def guardar_borrador():
        if vista() != "codificar" or discurso_id() is None:
            return
        bd.guardar_codificacion(discurso_id(), usuario_id(), datos_codificacion())
        ultimo_guardado.set(datetime.now().strftime("%H:%M"))

    def mover_codificacion(destino):
        datos = datos_codificacion()
        actual = paso_cod()
        if destino > actual:
            for p in range(actual, destino):
                error = validar_codificacion(p, datos)
                if error:
                    mensaje.set(error)
                    guardar_borrador()
                    if p != actual:
                        paso_cod.set(p)
                        ui.update_navset("cod_pasos", selected=str(p))
                    return
        mensaje.set(None)
        guardar_borrador()
        destino = max(0, min(destino, len(PASOS_CODIFICACION) - 1))
        paso_cod.set(destino)
        ui.update_navset("cod_pasos", selected=str(destino))

    @reactive.effect
    @reactive.event(input.cod_siguiente)
    def _cod_sig():
        mover_codificacion(paso_cod() + 1)

    @reactive.effect
    @reactive.event(input.cod_anterior)
    def _cod_ant():
        mover_codificacion(paso_cod() - 1)

    @reactive.effect
    @reactive.event(input.cod_ir)
    def _cod_ir():
        mover_codificacion(int(input.cod_ir()["valor"]))

    @render.ui
    def cod_resumen():
        if paso_cod() != len(PASOS_CODIFICACION) - 1:
            return None
        datos = datos_codificacion()
        filas = []
        for c in DIMS:
            p = datos["puntuaciones"][c]
            filas.append(ui.tags.tr(
                ui.tags.td(ui.tags.span(c, class_=f"codigo dim-{c.lower()}"), " ", NOMBRE_DIM[c]),
                ui.tags.td(str(p["puntaje"]) if p["puntaje"] is not None else "Sin puntuar", class_="num-centro"),
                ui.tags.td(p["justificacion"] or ""),
                ui.tags.td(str(len(p["citas"])), class_="num-centro"),
            ))
        return ui.TagList(
            ui.tags.table(
                ui.tags.thead(ui.tags.tr(ui.tags.th("Dimensión"), ui.tags.th("Puntuación"),
                                         ui.tags.th("Justificación"), ui.tags.th("Citas"))),
                ui.tags.tbody(*filas),
                class_="tabla",
            ),
            ui.tags.dl(
                dato("Confianza", etiqueta(cat.CONFIANZA, datos["confianza"])),
                dato("Motivo", datos["motivo_confianza"]),
                dato("Comentarios", datos["comentarios"]),
                class_="resumen",
            ),
        )

    @reactive.effect
    @reactive.event(input.cod_enviar)
    def _cod_enviar():
        datos = datos_codificacion()
        for p in range(len(PASOS_CODIFICACION) - 1):
            error = validar_codificacion(p, datos)
            if error:
                mensaje.set(error)
                paso_cod.set(p)
                ui.update_navset("cod_pasos", selected=str(p))
                return
        bd.guardar_codificacion(discurso_id(), usuario_id(), datos, enviar=True)
        version.set(version() + 1)
        ir("lista")
        ui.notification_show("Discurso marcado como codificado.", duration=3)

    # Ficha -------------------------------------------------------------

    def bloque_codificacion(cod):
        """Puntuaciones, justificaciones y citas de una codificación. La intensidad solo si está enviada."""
        pts = {c: (cod["puntuaciones"].get(c) or {}).get("puntaje") for c in DIMS}
        filas = []
        for c in DIMS:
            p = cod["puntuaciones"].get(c) or {}
            citas_html = [ui.tags.li((f"{x['minuto']} " if x.get("minuto") else "") + x["texto"]) for x in p.get("citas", [])]
            filas.append(ui.tags.div(
                ui.tags.h3(ui.tags.span(c, class_=f"codigo dim-{c.lower()}"), " ", NOMBRE_DIM[c],
                           ui.tags.span(f"{p.get('puntaje') if p.get('puntaje') is not None else 'Sin puntuar'}",
                                        class_="puntaje-ficha"),
                           class_="dimension-titulo"),
                ui.tags.p(p.get("justificacion") or ""),
                ui.tags.ul(*citas_html, class_="citas") if citas_html else None,
                class_="tema",
            ))
        resumen_indice = None
        if cod["estado"] == "enviada" and intensidad(pts) is not None:
            resumen_indice = ui.tags.p(
                f"Intensidad del discurso: {intensidad(pts):.2f}".replace(".", ",")
                + (". Episodio grave." if es_episodio_grave(pts) else "."),
                class_="destacado-ficha",
            )
        return ui.TagList(
            ui.tags.p(f"Estado: {estado_codificacion(cod['estado']).lower()}.", class_="ayuda"),
            resumen_indice,
            ui.tags.dl(
                dato("Texto", cod.get("plano_texto")),
                dato("Práctica discursiva", cod.get("plano_discursivo")),
                dato("Práctica social", cod.get("plano_social")),
                class_="resumen",
            ),
            *filas,
            ui.tags.dl(dato("Confianza", etiqueta(cat.CONFIANZA, cod.get("confianza"))),
                       dato("Motivo", cod.get("motivo_confianza")),
                       dato("Comentarios", cod.get("comentarios")), class_="resumen"),
        )

    def pantalla_ficha():
        did = discurso_id()
        d = dict(bd.obtener_discurso(did))
        cand = next((c for c in bd.candidaturas_de(d["eleccion_id"]) if c["id"] == d["candidatura_id"]), None)
        cod = bd.obtener_codificacion(did, usuario_id())
        metrica = etiqueta(cat.TIPOS_METRICA, d.get("metrica_tipo"))
        if d.get("metrica_valor") is not None:
            prefijo = "Más de " if d.get("metrica_exactitud") == "aproximada" else ""
            metrica = f"{prefijo}{d['metrica_valor']:,}".replace(",", ".") + " " + metrica.lower()
        registro = ui.tags.dl(
            dato("Candidatura", f"{bd.nombre_candidatura(cand)} ({cand['partido']})" if cand else None),
            dato("Fecha", d["fecha"].strftime("%d/%m/%Y") if d.get("fecha") else "Sin fecha exacta"),
            dato("Etapa", etiqueta(cat.ETAPAS, d.get("etapa"))),
            dato("Tipo de intervención", etiqueta(cat.TIPOS_INTERVENCION, d.get("tipo_intervencion"))),
            dato("Plataforma", etiqueta(cat.PLATAFORMAS, d.get("plataforma"))),
            dato("URL", ui.tags.a(d["url"], href=d["url"], target="_blank", rel="noopener") if d.get("url") else None),
            dato("Fuente o cuenta", d.get("fuente_cuenta")),
            dato("Material", etiqueta(cat.MATERIAL, d.get("material"))),
            dato("Circulación", metrica),
            dato("Selección", etiqueta(cat.ESTADOS, d.get("estado"))),
            dato("Justificación", d.get("justificacion_inclusion")),
            dato("Comentarios", d.get("comentarios")),
            class_="resumen",
        )
        transcripcion = ui.TagList(
            ui.tags.h3("Transcripción"),
            ui.tags.div(d.get("transcripcion") or "Sin transcripción registrada.", class_="transcripcion"),
        )
        asignado = bd.esta_asignado(did, usuario_id())
        if es_admin():
            # La administración ve todas las codificaciones enviadas, con el nombre de quien codificó
            titulo = "Codificaciones terminadas"
            enviadas = bd.codificaciones_enviadas(did)
            bloque_cod = ui.TagList(*[
                ui.tags.div(ui.tags.h3(c["nombre_codificador"], class_="codificador"), bloque_codificacion(c),
                            class_="codificacion-ficha")
                for c in enviadas
            ]) if enviadas else ui.tags.p("Todavía no hay codificaciones terminadas.", class_="ayuda")
        elif asignado:
            titulo = "Su codificación"
            bloque_cod = bloque_codificacion(cod) if cod else ui.tags.p(
                "Usted todavía no ha codificado este discurso.", class_="ayuda")
        else:
            # Discurso no asignado: solo consulta de codificaciones enviadas, sin nombres
            titulo = "Codificaciones terminadas"
            enviadas = bd.codificaciones_enviadas(did)
            bloque_cod = ui.TagList(*[
                ui.tags.div(ui.tags.h3(f"Codificación {i}", class_="codificador"), bloque_codificacion(c),
                            class_="codificacion-ficha")
                for i, c in enumerate(enviadas, start=1)
            ]) if enviadas else ui.tags.p("Todavía no hay codificaciones terminadas de este discurso.", class_="ayuda")
        return ui.TagList(
            encabezado(f"Ficha {d['codigo']}", volver="Volver a la lista"),
            ui.tags.div(
                ui.tags.div(ui.tags.h2("Registro"), registro, transcripcion, class_="ficha-bloque"),
                ui.tags.div(ui.tags.h2(titulo), bloque_cod, class_="ficha-bloque"),
                class_="dos-columnas ficha",
            ),
        )
