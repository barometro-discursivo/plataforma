"""Barómetro: resultados por candidatura.

Mientras no haya discursos codificados por el equipo, la página muestra
un aviso. No se usan datos inventados.
"""

from shiny import ui


def panel():
    return ui.nav_panel(
        "Barómetro",
        ui.tags.section(
            ui.tags.h1("Barómetro"),
            ui.tags.p(
                "Resultados de los discursos de las candidaturas presidenciales "
                "analizados por el equipo de investigación.",
                class_="entradilla",
            ),
            ui.tags.div(
                ui.tags.h2("Aún no hay discursos analizados"),
                ui.tags.p(
                    "Los resultados aparecerán aquí a medida que el equipo registre y "
                    "codifique los discursos. Para cada candidatura se mostrarán:"
                ),
                ui.tags.ul(
                    ui.tags.li(
                        ui.tags.strong("Nivel típico. "),
                        "La intensidad habitual de sus discursos, con su intervalo de "
                        "confianza.",
                    ),
                    ui.tags.li(
                        ui.tags.strong("Episodios graves. "),
                        "Cuántos discursos alcanzan el nivel 3 o 4 en alguna dimensión, "
                        "con acceso a cada uno.",
                    ),
                    ui.tags.li(
                        ui.tags.strong("Gravedad típica. "),
                        "La intensidad ponderada por la audiencia que tuvo cada discurso.",
                    ),
                    ui.tags.li(
                        ui.tags.strong("Perfil por dimensión. "),
                        "En qué dimensiones se concentra la intensidad.",
                    ),
                ),
                ui.tags.p(
                    "Cada cifra irá acompañada del número de discursos analizados, su "
                    "distribución por plataforma y tipo de intervención, y la ventana "
                    "temporal cubierta."
                ),
                class_="vacio",
            ),
            class_="contenedor bloque",
        ),
        value="barometro",
    )
