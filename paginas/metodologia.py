"""Metodología: definición, enfoque, dimensiones, escala e indicadores.

Cada tema muestra una explicación corta y, debajo, un "Ver más" que
despliega el detalle: la fórmula y un ejemplo. Los textos provienen del
protocolo metodológico y del documento técnico de medición.
"""

from shiny import ui

DIMENSIONES = [
    (
        "R",
        "Reconocimiento político",
        "Cómo se representa al adversario y a otros participantes políticos: si se "
        "les reconoce como interlocutores y competidores legítimos o se les construye "
        "como sujetos que deben ser excluidos, eliminados o privados de legitimidad "
        "política.",
    ),
    (
        "D",
        "Integridad de la deliberación",
        "Si el discurso contribuye a deteriorar las condiciones para el desacuerdo, la "
        "argumentación y la discusión pública, por ejemplo mediante la descalificación "
        "sistemática del interlocutor o la presentación de la deliberación como "
        "ilegítima o imposible.",
    ),
    (
        "L",
        "Legitimidad institucional",
        "Cómo se representan las instituciones, reglas y procedimientos de la "
        "competencia democrática, distinguiendo la crítica institucional argumentada "
        "de las formas de deslegitimación que pueden erosionar las condiciones de "
        "competencia.",
    ),
    (
        "G",
        "Dignidad política",
        "Representaciones degradantes, deshumanizadoras o excluyentes de personas o "
        "grupos en cuanto participantes de la comunidad política, atendiendo a su "
        "función contextual y no a la presencia aislada de una palabra ofensiva.",
    ),
]

ESCALA = [
    ("0", "No se identifica evidencia suficiente de contribución a la erosión de la dimensión."),
    ("1", "Intensidad baja. Indicios limitados o indirectos, con alcance interpretativo restringido."),
    ("2", "Intensidad moderada. Evidencia reconocible y contextualizada, aunque no dominante ni inequívoca."),
    ("3", "Intensidad alta. Evidencia clara, reiterada o estructural en la pieza."),
    ("4", "Intensidad muy alta. Evidencia especialmente explícita o central en la pieza."),
]


# Utilidades de presentación ---------------------------------------------------

def ver_mas(*contenido):
    """Bloque desplegable. El rótulo cambia entre "Ver más" y "Ver menos" por CSS."""
    return ui.tags.details(
        ui.tags.summary(class_="ver-mas"),
        ui.tags.div(*contenido, class_="detalle"),
        class_="desplegable",
    )


def formula(texto):
    return ui.tags.p(ui.HTML(texto), class_="formula")


def tabla(encabezados, filas, clases=None):
    clases = clases or [""] * len(encabezados)
    return ui.tags.table(
        ui.tags.thead(ui.tags.tr(*[ui.tags.th(h, class_=c) for h, c in zip(encabezados, clases)])),
        ui.tags.tbody(
            *[ui.tags.tr(*[ui.tags.td(v, class_=c) for v, c in zip(fila, clases)]) for fila in filas]
        ),
        class_="tabla",
    )


def tema(titulo, *resumen_y_detalle):
    return ui.tags.div(ui.tags.h3(titulo), *resumen_y_detalle, class_="tema")


# Secciones ----------------------------------------------------------------

def _definicion():
    return [
        ui.tags.h2("Qué se entiende por violencia política discursiva"),
        ui.tags.p(
            "Una práctica social cuya eficacia simbólica y circulación contribuyen a "
            "transformar las representaciones mediante las cuales una comunidad reconoce "
            "al otro, comprende el conflicto, atribuye legitimidad a sus instituciones y "
            "determina los límites de lo políticamente aceptable."
        ),
        ui.tags.p(
            "Su carácter violento se establece por la función política que el discurso "
            "cumple frente a las condiciones de la competencia democrática, más allá del "
            "vocabulario empleado, de la intención atribuida a quien lo pronuncia o de la "
            "radicalidad de una posición. La confrontación, el desacuerdo y el "
            "antagonismo hacen parte habitual de la democracia y no bastan por sí mismos "
            "para calificar un discurso como violento."
        ),
    ]


def _enfoque():
    return [
        ui.tags.h2("Cómo se analiza un discurso"),
        ui.tags.p(
            "Cada discurso se examina en tres planos: lo que dice, cómo se produjo y "
            "circuló, y qué hace en su contexto político. La unidad de análisis es la "
            "intervención completa, y sus republicaciones en otros canales se vinculan a "
            "la pieza original."
        ),
        ver_mas(
            tabla(
                ["Plano", "Qué se observa", "Cómo entra en la medición"],
                [
                    (
                        "Texto",
                        "Palabras, formas de nombrar, metáforas, presupuestos, oposiciones y argumentos.",
                        "Produce las puntuaciones. Cada puntuación se apoya en fragmentos citados.",
                    ),
                    (
                        "Práctica discursiva",
                        "Quién habla, cuándo, en qué formato, por qué canal y ante qué audiencia.",
                        "Se registra como procedencia y circulación. Permite desagregar resultados y medir la audiencia.",
                    ),
                    (
                        "Práctica social",
                        "La relación del discurso con el contexto político e institucional.",
                        "Condiciona la puntuación: la misma frase puede valer distinto según el momento y las circunstancias.",
                    ),
                ],
            ),
            ui.tags.p(
                "Un discurso entra al análisis cuando puede atribuirse de forma verificable "
                "a una candidatura oficial, fue difundido dentro del periodo electoral, "
                "conserva material suficiente para analizarlo y tuvo circulación masiva "
                "dentro de su plataforma. La selección no depende de que el discurso "
                "parezca violento."
            ),
        ),
    ]


def _dimensiones():
    filas = [
        ui.tags.tr(
            ui.tags.td(ui.tags.span(codigo, class_=f"codigo dim-{codigo.lower()}")),
            ui.tags.td(ui.tags.strong(nombre)),
            ui.tags.td(texto),
        )
        for codigo, nombre, texto in DIMENSIONES
    ]
    return [
        ui.tags.h2("Las cuatro dimensiones"),
        ui.tags.p("Cada discurso se evalúa en cuatro dimensiones, de forma independiente."),
        ui.tags.table(
            ui.tags.thead(
                ui.tags.tr(ui.tags.th("Código"), ui.tags.th("Dimensión"), ui.tags.th("Qué examina"))
            ),
            ui.tags.tbody(*filas),
            class_="tabla",
        ),
    ]


def _escala():
    return [
        ui.tags.h2("La escala"),
        ui.tags.p(
            "Cada dimensión recibe una puntuación de 0 a 4. El 0 indica que la pieza no "
            "ofrece evidencia suficiente, no que la práctica esté ausente en la candidatura."
        ),
        tabla(
            ["Puntuación", "Descriptor"],
            [(v, t) for v, t in ESCALA],
            ["num-centro", ""],
        ),
        ver_mas(
            ui.tags.p("La codificación sigue estas reglas:"),
            ui.tags.ul(
                ui.tags.li("Cada dimensión se puntúa de forma independiente de las demás."),
                ui.tags.li(
                    "Toda puntuación mayor que cero se acompaña de al menos un fragmento "
                    "citado, con el minuto cuando es audio o video, y de una justificación breve."
                ),
                ui.tags.li(
                    "Una palabra aislada no determina la puntuación. Se valora la función "
                    "del fragmento dentro del discurso y su contexto."
                ),
                ui.tags.li("Las cifras de reproducción no se consideran al puntuar."),
                ui.tags.li(
                    "Una parte de los discursos la codifican dos personas por separado. Sus "
                    "diferencias se resuelven en conjunto y se usa la puntuación acordada."
                ),
            ),
        ),
    ]


def _indicadores():
    return [
        ui.tags.h2("Los indicadores"),
        ui.tags.p(
            "Las puntuaciones se resumen en indicadores por discurso y por candidatura. "
            "Cada uno responde una pregunta distinta y se leen en conjunto."
        ),
        tema(
            "Intensidad del discurso",
            ui.tags.p(
                "Resume las cuatro puntuaciones en un valor de 0 a 4. Da mayor peso a las "
                "expresiones de alta intensidad: un discurso con una expresión muy explícita "
                "en una sola dimensión obtiene un valor mayor que otro con indicios leves "
                "repartidos en las cuatro."
            ),
            ver_mas(
                ui.tags.p("Se calcula con la media cuadrática de las cuatro puntuaciones:"),
                formula("Intensidad = √ ( (R² + D² + L² + G²) / 4 )"),
                tabla(
                    ["Perfil (R, D, L, G)", "Suma de puntos", "Intensidad"],
                    [
                        ("(4, 0, 0, 0)", "4", "2,00"),
                        ("(2, 2, 0, 0)", "4", "1,41"),
                        ("(1, 1, 1, 1)", "4", "1,00"),
                        ("(4, 4, 4, 4)", "16", "4,00"),
                    ],
                    ["", "num-centro", "num-centro"],
                ),
                ui.tags.p(
                    "Los tres primeros perfiles suman los mismos cuatro puntos. El índice "
                    "distingue el discurso concentrado (2,00) del difuso (1,00). Cuando las "
                    "cuatro dimensiones tienen la misma puntuación, el índice coincide con "
                    "el promedio simple."
                ),
            ),
        ),
        tema(
            "Gravedad del discurso",
            ui.tags.p(
                "Agrava la intensidad según la audiencia que tuvo el discurso dentro de su "
                "plataforma. Un discurso sin evidencia sigue en cero, cualquiera que haya "
                "sido su audiencia."
            ),
            ver_mas(
                ui.tags.p(
                    "La audiencia se mide como la posición del discurso entre los de su "
                    "misma plataforma, porque las reproducciones de una red de videos cortos "
                    "y las de un canal de video largo no son comparables. Si un video tiene "
                    "más reproducciones que 184 de los 200 analizados en su plataforma, su "
                    "audiencia es 184 / 200 = 0,92."
                ),
                formula("Gravedad = Intensidad × (1 + 0,5 × Audiencia)"),
                ui.tags.p(
                    "El agravante máximo es de 50%, así que la intensidad sigue siendo el "
                    "componente principal. Un discurso de intensidad 4,00 alcanza una "
                    "gravedad de 5,96 si tuvo una de las mayores audiencias de su "
                    "plataforma, y de 4,40 si tuvo una audiencia baja."
                ),
            ),
        ),
        tema(
            "Nivel típico",
            ui.tags.p(
                "El promedio de la intensidad de los discursos de una candidatura. Describe "
                "su tono habitual."
            ),
            ver_mas(
                ui.tags.p(
                    "Se acompaña de un intervalo de confianza de 95%, que indica qué tan "
                    "preciso es el valor. Se obtiene repitiendo miles de veces el cálculo "
                    "sobre muestras de los mismos discursos. Con pocos discursos, el "
                    "intervalo es amplio y el valor debe leerse con cautela."
                ),
            ),
        ),
        tema(
            "Episodios graves",
            ui.tags.p(
                "El número y la proporción de discursos que alcanzan el nivel 3 o 4 en al "
                "menos una dimensión. No se diluyen por el volumen de discursos de baja "
                "intensidad."
            ),
            ver_mas(
                ui.tags.p(
                    "La candidatura A tiene 50 discursos: 45 sin evidencia y 5 con "
                    "puntuación máxima en las cuatro dimensiones. La candidatura B tiene 10 "
                    "discursos, todos con puntuación 1 en las cuatro."
                ),
                tabla(
                    ["Indicador", "Candidatura A", "Candidatura B"],
                    [
                        ("Nivel típico", "0,40", "1,00"),
                        ("Episodios graves", "5, todos de nivel 4", "0"),
                    ],
                    ["", "num-centro", "num-centro"],
                ),
                ui.tags.p(
                    "El nivel típico de A es más bajo porque la mayoría de sus discursos no "
                    "presenta evidencia, pero A tuvo cinco episodios de máxima intensidad y B "
                    "ninguno. Por eso los dos indicadores se leen juntos."
                ),
            ),
        ),
        tema(
            "Gravedad típica",
            ui.tags.p(
                "El promedio de la gravedad de los discursos de una candidatura. Se lee "
                "junto al nivel típico."
            ),
            ver_mas(
                ui.tags.p(
                    "Cuando la gravedad típica supera claramente al nivel típico, los "
                    "discursos más intensos de la candidatura fueron también los de mayor "
                    "audiencia. Dos candidaturas con el mismo nivel típico pueden tener "
                    "gravedades típicas distintas según dónde se concentró su intensidad."
                ),
            ),
        ),
        tema(
            "Perfil por dimensión",
            ui.tags.p(
                "Los mismos indicadores calculados en cada dimensión. Muestra en qué tipo "
                "de práctica se concentra la intensidad de una candidatura."
            ),
        ),
    ]


def _confiabilidad():
    return [
        ui.tags.h2("Confiabilidad"),
        ui.tags.p(
            "Una cuarta parte de los discursos la codifican dos personas por separado, "
            "para medir qué tan consistente es la aplicación de la escala."
        ),
        ver_mas(
            ui.tags.p(
                "Para cada dimensión se reporta el porcentaje de discursos en que los dos "
                "codificadores coinciden exactamente, el porcentaje en que difieren en un "
                "punto o menos y el alfa de Krippendorff. Este coeficiente compara el "
                "acuerdo observado con el que se obtendría al azar: vale 1 con acuerdo "
                "perfecto y 0 cuando el acuerdo no supera al del azar."
            ),
            tabla(
                ["Alfa de Krippendorff", "Lectura"],
                [
                    ("0,80 o más", "Confiabilidad adecuada"),
                    ("Entre 0,667 y 0,80", "Se reporta con advertencia de confiabilidad moderada"),
                    ("Menos de 0,667", "Se revisan los criterios de la dimensión y se vuelve a codificar"),
                ],
            ),
        ),
    ]


def _lectura():
    return [
        ui.tags.h2("Cómo leer los resultados"),
        ui.tags.ul(
            ui.tags.li(
                "Los indicadores describen los discursos analizados. No miden la "
                "personalidad, la intención ni la peligrosidad de una candidatura."
            ),
            ui.tags.li("No hay categorías de alerta ni etiquetas de riesgo."),
            ui.tags.li(
                "Toda cifra por candidatura va con su número de discursos y su intervalo de "
                "confianza."
            ),
            ui.tags.li(
                "Las comparaciones entre candidaturas muestran cuántos discursos tiene cada "
                "una, de qué plataformas y de qué tipo."
            ),
            ui.tags.li("Toda cifra puede rastrearse hasta los fragmentos citados que la sustentan."),
        ),
    ]


def panel():
    return ui.nav_panel(
        "Metodología",
        ui.tags.section(
            ui.tags.h1("Metodología"),
            ui.tags.p(
                "Cómo mide el Barómetro. Cada tema tiene una explicación corta y, debajo, "
                "un detalle que se despliega con Ver más.",
                class_="entradilla",
            ),
            *_definicion(),
            *_enfoque(),
            *_dimensiones(),
            *_escala(),
            *_indicadores(),
            *_confiabilidad(),
            *_lectura(),
            class_="contenedor bloque estrecho",
        ),
        value="metodologia",
    )
