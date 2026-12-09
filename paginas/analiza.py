"""Analiza un discurso: obtener la transcripción y, más adelante, analizarla.

Paso 1. La transcripción se obtiene desde un enlace (subtítulos del video o,
si no tiene, el audio transcrito en el navegador), desde un archivo (se
transcribe en el navegador sin subirlo) o pegando el texto.
Paso 2. El análisis con las cuatro dimensiones está en construcción.
"""

import asyncio

from shiny import reactive, render, ui

from nucleo import catalogos as cat
from nucleo import transcripcion as tr

# En la página pública se limita la duración, para no saturar el servidor gratuito
MAXIMO_SEGUNDOS_PUBLICO = 3600

INSTRUCCION_IA = (
    "Transcribe textualmente este video (o audio) en español, sin resumir ni corregir lo que dice la persona. "
    "Divide el texto en párrafos e indica al inicio de cada uno el minuto y segundo en que empieza, "
    "con el formato [mm:ss]. Si hablan varias personas, indica quién habla cuando sea posible."
)


def panel():
    return ui.nav_panel(
        "Analiza un discurso",
        ui.tags.section(
            ui.tags.h1("Analiza un discurso"),
            ui.tags.p(
                "Obtén la transcripción de un discurso a partir de un enlace o de un archivo, o pega el texto. "
                "Luego podrás analizarlo con las cuatro dimensiones del Barómetro.",
                class_="entradilla",
            ),
            ui.tags.p(
                "El análisis es exploratorio. No hace parte de los resultados del Barómetro, que solo incluyen "
                "discursos codificados por el equipo de investigación.",
                class_="aviso",
            ),
            ui.tags.h2("1. Transcripción"),
            ui.tags.div(
                ui.input_text("an_enlace", "Enlace del video o la publicación", placeholder="https://", width="100%"),
                ui.tags.p("TikTok, YouTube, X, Instagram, Facebook u otro sitio público. Videos de hasta una hora.",
                          class_="ayuda"),
                ui.tags.div(
                    ui.input_action_button("an_tr_enlace", "Obtener la transcripción", class_="btn-principal"),
                    ui.tags.button("Usar un archivo de video o audio", type="button", class_="btn-secundario",
                                   onclick="barometroTranscriptor.elegirArchivo('an_transcripcion', 'an_tr_estado')"),
                    class_="botones-transcripcion",
                ),
                ui.tags.p(id="an_tr_estado", class_="estado-transcripcion", role="status", aria_live="polite"),
                ui.output_ui("an_datos"),
                ui.tags.p(
                    "Si el enlace no se puede leer, usa un archivo: se transcribe en tu navegador y no se envía a "
                    "ningún servidor. La primera vez, el navegador descarga el modelo de transcripción (unos 700 MB).",
                    class_="ayuda",
                ),
                ui.tags.details(
                    ui.tags.summary("Usar tu propia IA (Gemini, ChatGPT u otra)"),
                    ui.tags.p("Sube el video o el audio a la IA que usas normalmente, pega esta instrucción y copia "
                              "abajo la transcripción que te entregue. Revísala: las IA a veces resumen u omiten partes."),
                    ui.tags.pre(INSTRUCCION_IA, id="an_instruccion", class_="instruccion-ia"),
                    ui.tags.button("Copiar instrucción", type="button", class_="btn-secundario",
                                   onclick="barometroTranscriptor.copiarInstruccion(this, 'an_instruccion')"),
                    class_="ayuda-ia",
                ),
                class_="bloque-transcripcion",
            ),
            ui.input_text_area(
                "an_transcripcion", "Transcripción (puedes pegarla o corregirla aquí)", rows=14, width="100%",
                placeholder="Aquí aparecerá la transcripción. También puedes pegar el texto del discurso.",
            ),
            ui.tags.h2("2. Contexto y análisis"),
            ui.input_text_area(
                "an_contexto",
                "Contexto (opcional)",
                placeholder="Dónde y cuándo se dijo, ante qué público, qué ocurría en ese momento.",
                rows=3,
                width="100%",
            ),
            ui.input_action_button("an_analizar", "Analizar", class_="btn-principal"),
            ui.output_ui("an_resultado"),
            class_="contenedor bloque estrecho",
        ),
        value="analiza",
    )


def server(input, output, session):
    datos_video = reactive.value(None)

    async def aviso(texto, tipo=""):
        await session.send_custom_message(
            "tr_estado", {"texto": texto, "tipo": tipo, "destino": "an_transcripcion", "estado": "an_tr_estado"})

    @reactive.effect
    @reactive.event(input.an_tr_enlace)
    async def _obtener():
        url = (input.an_enlace() or "").strip()
        if not url:
            await aviso("Pega el enlace del discurso para continuar.", "aviso")
            return
        datos_video.set(None)
        await aviso("Consultando el enlace...")
        try:
            info = await asyncio.to_thread(tr.consultar_enlace, url)
        except tr.ErrorEnlace as e:
            await aviso(str(e), "error")
            return
        datos_video.set(info)
        if info["transcripcion"]:
            ui.update_text_area("an_transcripcion", value=info["transcripcion"])
            origen = "puestos por la cuenta" if info["origen_subtitulos"] == "manuales" else "automáticos de la plataforma"
            await aviso(f"Transcripción tomada de los subtítulos {origen}. Revísala antes de analizar.", "exito")
            return
        await aviso("El video no tiene subtítulos. Descargando el audio para transcribirlo en tu navegador...")
        try:
            archivo = await asyncio.to_thread(tr.descargar_audio, url, info["duracion"], MAXIMO_SEGUNDOS_PUBLICO)
        except tr.ErrorEnlace as e:
            await aviso(str(e), "error")
            return
        await session.send_custom_message(
            "tr_audio", {"url": f"audio_temporal/{archivo}", "destino": "an_transcripcion", "estado": "an_tr_estado"})

    @render.ui
    def an_datos():
        info = datos_video()
        if not info:
            return None
        filas = [
            ("Título", info["titulo"]),
            ("Plataforma", cat.PLATAFORMAS.get(info["plataforma"], "Otra") if info["plataforma"] else None),
            ("Cuenta", info["cuenta"]),
            ("Publicado", info["fecha"].strftime("%d/%m/%Y") if info["fecha"] else None),
            ("Reproducciones", f"{info['reproducciones']:,}".replace(",", ".") + f" (consultadas el "
             f"{info['fecha_consulta'].strftime('%d/%m/%Y')})" if info["reproducciones"] is not None else None),
            ("Duración", tr.marca_tiempo(info["duracion"]) if info["duracion"] else None),
        ]
        return ui.tags.dl(
            *[ui.tags.div(ui.tags.dt(t), ui.tags.dd(v)) for t, v in filas if v],
            class_="resumen datos-video",
        )

    @render.ui
    @reactive.event(input.an_analizar)
    def an_resultado():
        if not (input.an_transcripcion() or "").strip():
            mensaje = "Primero obtén o pega la transcripción del discurso."
        else:
            mensaje = (
                "El módulo de análisis está en construcción. Pronto podrás ver aquí las puntuaciones por "
                "dimensión y los fragmentos que las sustentan."
            )
        return ui.tags.p(mensaje, class_="respuesta")
