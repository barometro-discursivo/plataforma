"""Barómetro de violencia política discursiva: aplicación principal.

Arma la navegación con una pestaña por página. Cada página vive en su
propio archivo dentro de `paginas/`, con una función `panel()` que
devuelve su interfaz y, cuando la necesita, una función `server()`.
"""

from pathlib import Path

from shiny import App, ui

from nucleo.transcripcion import CARPETA_AUDIO
from paginas import analiza, barometro, equipo, inicio, metodologia

DIR = Path(__file__).parent
TITULO = "Barómetro de violencia política discursiva"


def pie():
    return ui.tags.footer(
        ui.tags.div(
            ui.tags.p(TITULO, class_="pie-titulo"),
            ui.tags.p("Proyecto INO-EES-4376. Universidad Militar Nueva Granada."),
            ui.tags.p(
                "Los resultados describen los discursos analizados. No miden la "
                "personalidad, la intención ni la peligrosidad de ninguna candidatura."
            ),
            class_="contenedor",
        ),
        class_="pie",
    )


app_ui = ui.page_navbar(
    inicio.panel(),
    barometro.panel(),
    analiza.panel(),
    metodologia.panel(),
    equipo.panel(),
    title=ui.tags.span(TITULO, class_="marca"),
    id="navegacion",
    window_title=TITULO,
    lang="es",
    header=ui.head_content(
        ui.tags.link(rel="stylesheet", href="estilos.css"),
        ui.tags.script(src="transcriptor.js"),  # transcripción: panel y Analiza un discurso
    ),
    footer=pie(),
    navbar_options=ui.navbar_options(position="static-top", underline=False),
)


def server(input, output, session):
    inicio.server(input, output, session)
    barometro.server(input, output, session)
    analiza.server(input, output, session)
    equipo.server(input, output, session)


# /audio_temporal sirve los audios que el navegador transcribe; se borran solos (ver nucleo/transcripcion.py)
app = App(app_ui, server, static_assets={"/": DIR / "www", "/audio_temporal": CARPETA_AUDIO})
