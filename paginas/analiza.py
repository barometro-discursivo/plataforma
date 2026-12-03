"""Analiza un discurso: entrada por enlace, archivo o texto.

En el esqueleto el formulario está completo, pero el análisis todavía no
se ejecuta: al enviar, la página informa que el módulo está en construcción.
"""

from shiny import reactive, render, ui

FORMATOS = ".mp4,.mov,.webm,.mkv,.mp3,.m4a,.wav,.ogg"


def panel():
    return ui.nav_panel(
        "Analiza un discurso",
        ui.tags.section(
            ui.tags.h1("Analiza un discurso"),
            ui.tags.p(
                "Ingresa un discurso por una de las tres vías. La plataforma obtiene la "
                "transcripción y la analiza con las cuatro dimensiones del Barómetro.",
                class_="entradilla",
            ),
            ui.tags.p(
                "El análisis es exploratorio. No hace parte de los resultados del "
                "Barómetro, que solo incluyen discursos codificados por el equipo de "
                "investigación.",
                class_="aviso",
            ),
            ui.navset_pill(
                ui.nav_panel(
                    "Enlace",
                    ui.tags.div(
                        ui.input_text(
                            "an_enlace",
                            "Enlace del video o la publicación",
                            placeholder="https://",
                            width="100%",
                        ),
                        ui.tags.p(
                            "TikTok, YouTube, X, Instagram, Facebook u otro sitio "
                            "público.",
                            class_="ayuda",
                        ),
                        class_="entrada",
                    ),
                    value="enlace",
                ),
                ui.nav_panel(
                    "Archivo",
                    ui.tags.div(
                        ui.input_file(
                            "an_archivo",
                            "Archivo de video o audio",
                            accept=FORMATOS,
                            button_label="Elegir archivo",
                            placeholder="Ningún archivo seleccionado",
                            width="100%",
                        ),
                        ui.tags.p(
                            "Útil cuando el enlace no puede leerse desde la plataforma. "
                            "En el celular, guarda el video y súbelo aquí.",
                            class_="ayuda",
                        ),
                        class_="entrada",
                    ),
                    value="archivo",
                ),
                ui.nav_panel(
                    "Texto",
                    ui.tags.div(
                        ui.input_text_area(
                            "an_texto",
                            "Texto o transcripción del discurso",
                            rows=10,
                            width="100%",
                        ),
                        class_="entrada",
                    ),
                    value="texto",
                ),
                id="an_via",
            ),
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
    @render.ui
    @reactive.event(input.an_analizar)
    def an_resultado():
        via = input.an_via()
        if via == "enlace" and not input.an_enlace().strip():
            mensaje = "Pega el enlace del discurso para continuar."
        elif via == "archivo" and not input.an_archivo():
            mensaje = "Elige un archivo de video o audio para continuar."
        elif via == "texto" and not input.an_texto().strip():
            mensaje = "Pega el texto del discurso para continuar."
        else:
            mensaje = (
                "El módulo de análisis está en construcción. Pronto podrás ver aquí "
                "la transcripción, las puntuaciones por dimensión y los fragmentos "
                "que las sustentan."
            )
        return ui.tags.p(mensaje, class_="respuesta")
