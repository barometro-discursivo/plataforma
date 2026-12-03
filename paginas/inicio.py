"""Página de inicio: qué es el Barómetro y accesos a las demás secciones.

La explicación va a la izquierda y los accesos, como recuadros en los que
se puede hacer clic, a la derecha. En el celular los recuadros quedan debajo.
"""

from shiny import reactive, ui


def _acceso(id_boton, titulo, texto, llamado):
    contenido = ui.tags.span(
        ui.tags.span(titulo, class_="acceso-titulo"),
        ui.tags.span(texto, class_="acceso-texto"),
        ui.tags.span(llamado, class_="acceso-llamado"),
        class_="acceso-cuerpo",
    )
    return ui.input_action_link(id_boton, contenido, class_="acceso")


def panel():
    return ui.nav_panel(
        "Inicio",
        ui.tags.section(
            ui.tags.div(
                ui.tags.div(
                    ui.tags.h1("Barómetro de violencia política discursiva"),
                    ui.tags.p(
                        "Una herramienta para observar, con criterios explícitos y "
                        "evidencia trazable, las prácticas discursivas de las candidaturas "
                        "presidenciales de Colombia en el periodo electoral de 2026 que "
                        "pueden contribuir a deteriorar las condiciones de la competencia "
                        "democrática.",
                        class_="entradilla",
                    ),
                    ui.tags.p(
                        "La confrontación, el desacuerdo y el antagonismo hacen parte "
                        "habitual de la democracia y no bastan para calificar un discurso "
                        "como violento. El Barómetro examina la función política de cada "
                        "discurso: cómo representa a los adversarios, a la deliberación, a "
                        "las instituciones y a las personas y grupos que hacen parte de la "
                        "comunidad política."
                    ),
                    ui.tags.p(
                        "Cada resultado puede rastrearse hasta los fragmentos del discurso "
                        "que lo sustentan."
                    ),
                    ui.input_action_link(
                        "ir_metodologia_texto",
                        "Leer más sobre la metodología",
                        class_="leer-mas",
                    ),
                    class_="inicio-texto",
                ),
                ui.tags.div(
                    ui.tags.p("Secciones", class_="accesos-rotulo"),
                    _acceso(
                        "ir_barometro",
                        "Barómetro",
                        "Resultados por candidatura: nivel típico de intensidad, "
                        "episodios graves y perfil por dimensión.",
                        "Ver el barómetro",
                    ),
                    _acceso(
                        "ir_analiza",
                        "Analiza un discurso",
                        "Pega un enlace, sube un archivo o pega el texto, y obtén un "
                        "análisis exploratorio.",
                        "Analizar un discurso",
                    ),
                    _acceso(
                        "ir_metodologia",
                        "Metodología",
                        "La definición, las cuatro dimensiones, la escala y cómo se "
                        "construye cada indicador.",
                        "Conocer la metodología",
                    ),
                    class_="inicio-accesos",
                ),
                class_="inicio",
            ),
            class_="contenedor bloque",
        ),
        value="inicio",
    )


def server(input, output, session):
    destinos = {
        "ir_barometro": "barometro",
        "ir_analiza": "analiza",
        "ir_metodologia": "metodologia",
        "ir_metodologia_texto": "metodologia",
    }

    for id_boton, destino in destinos.items():

        def _crear(id_boton=id_boton, destino=destino):
            @reactive.effect
            @reactive.event(input[id_boton])
            def _ir():
                ui.update_navset("navegacion", selected=destino)

        _crear()
