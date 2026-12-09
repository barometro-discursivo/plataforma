"""Listas cerradas y guía de codificación.

Es la única fuente de estas definiciones: la página de metodología y el
panel del equipo las toman de aquí. Corresponden al documento técnico de
medición (versión 2) y a la guía de codificación del equipo.

Las claves (izquierda) se guardan en la base de datos y no deben cambiar.
Las etiquetas (derecha) son lo que ve el usuario y sí pueden ajustarse.
"""

VERSION_MATRIZ = "1.0"

# Dimensiones ---------------------------------------------------------------

DIMENSIONES = [
    {
        "codigo": "R",
        "nombre": "Reconocimiento político",
        "descripcion": (
            "Cómo se representa al adversario y a otros participantes políticos: si se "
            "les reconoce como interlocutores y competidores legítimos o se les construye "
            "como sujetos que deben ser excluidos, eliminados o privados de legitimidad "
            "política."
        ),
    },
    {
        "codigo": "D",
        "nombre": "Integridad de la deliberación",
        "descripcion": (
            "Si el discurso contribuye a deteriorar las condiciones para el desacuerdo, la "
            "argumentación y la discusión pública, por ejemplo mediante la descalificación "
            "sistemática del interlocutor o la presentación de la deliberación como "
            "ilegítima o imposible."
        ),
    },
    {
        "codigo": "L",
        "nombre": "Legitimidad institucional",
        "descripcion": (
            "Cómo se representan las instituciones, reglas y procedimientos de la "
            "competencia democrática, distinguiendo la crítica institucional argumentada "
            "de las formas de deslegitimación que pueden erosionar las condiciones de "
            "competencia."
        ),
    },
    {
        "codigo": "G",
        "nombre": "Dignidad política",
        "descripcion": (
            "Representaciones degradantes, deshumanizadoras o excluyentes de personas o "
            "grupos en cuanto participantes de la comunidad política, atendiendo a su "
            "función contextual y no a la presencia aislada de una palabra ofensiva."
        ),
    },
]

# Qué significa cada nivel en cada dimensión (tabla 6 del documento técnico)
DESCRIPTORES = {
    "R": [
        "No se observa negación del reconocimiento del adversario como actor político.",
        "Cuestionamiento puntual sin negar claramente la condición de interlocutor.",
        "Representación que reduce la legitimidad del adversario como competidor o interlocutor.",
        "Negación marcada de legitimidad política o de participación.",
        "Construcción sistemática del otro como ilegítimo o no merecedor de participación.",
    ],
    "D": [
        "No se observan prácticas que afecten las condiciones deliberativas.",
        "Recurso limitado que dificulta parcialmente el intercambio.",
        "Descalificación o cierre parcial del debate que desplaza argumentos.",
        "Descalificación intensa del disenso o exclusión de la deliberación.",
        "Ataque estructurante a la deliberación y al reconocimiento del pluralismo.",
    ],
    "L": [
        "No se observa erosión discursiva de la legitimidad institucional o de las reglas.",
        "Cuestionamiento acotado de una actuación o decisión institucional.",
        "Atribución de ilegitimidad institucional con potencial erosivo.",
        "Deslegitimación amplia de instituciones o reglas democráticas.",
        "Deslegitimación intensa y generalizada de instituciones o reglas democráticas.",
    ],
    "G": [
        "No se observa degradación o exclusión simbólica de sujetos o grupos.",
        "Expresión despectiva o estigmatizante leve o aislada.",
        "Representación degradante o estigmatizante apreciable.",
        "Degradación o exclusión simbólica intensa.",
        "Degradación extrema, deshumanización o exclusión simbólica radical.",
    ],
}

# Descriptor general de cada nivel (tabla 5 del documento técnico)
ESCALA = [
    "No se identifica evidencia suficiente de contribución a la erosión de la dimensión.",
    "Intensidad baja. Indicios limitados o indirectos, con alcance interpretativo restringido.",
    "Intensidad moderada. Evidencia reconocible y contextualizada, aunque no dominante ni inequívoca.",
    "Intensidad alta. Evidencia clara, reiterada o estructural en la pieza.",
    "Intensidad muy alta. Evidencia especialmente explícita o central en la pieza.",
]

# Registro del discurso -----------------------------------------------------

# Etapas y tipos de intervención: tomados del instrumento del equipo
ETAPAS = {
    "precandidatura": "Precandidatura o inscripción",
    "primera_vuelta": "Campaña de primera vuelta",
    "entre_vueltas": "Entre vueltas",
    "segunda_vuelta": "Campaña de segunda vuelta",
    "definicion": "Definición del presidente electo",
    "por_verificar": "Por verificar",
}

# Hitos del calendario electoral 2026, para marcarlos en las series de tiempo (sección 7.1)
HITOS_ELECTORALES = [
    ("2026-03-08", "Congreso y consultas"),
    ("2026-05-31", "Primera vuelta"),
    ("2026-06-21", "Segunda vuelta"),
]

TIPOS_INTERVENCION = {
    "discurso_publico": "Discurso público",
    "debate": "Debate",
    "entrevista": "Entrevista",
    "alocucion": "Alocución",
    "publicacion_red": "Publicación en red social",
    "video": "Video",
    "audio": "Audio",
    "comunicado": "Comunicado",
    "otro": "Otro",
}

PLATAFORMAS = {
    "tiktok": "TikTok",
    "youtube": "YouTube",
    "x": "X",
    "instagram": "Instagram",
    "facebook": "Facebook",
    "kick": "Kick",
    "television": "Televisión",
    "radio": "Radio",
    "prensa": "Prensa escrita o digital",
    "otra": "Otra",
}

TIPOS_METRICA = {
    "reproducciones": "Reproducciones acumuladas",
    "audiencia_simultanea": "Audiencia simultánea",
    "interacciones": "Interacciones",
    "audiencia_medio": "Audiencia estimada del medio",
    "no_disponible": "No disponible",
}

EXACTITUD = {
    "exacta": "Exacta (conteo de la plataforma)",
    "aproximada": "Aproximada (se registra el valor mínimo)",
}

MATERIAL = {
    "completo": "Discurso completo",
    "parcial": "Parcial",
    "fragmentos": "Fragmentos citados por una fuente secundaria",
    "solo_descripcion": "Solo descripción o metadatos",
}

ESTADOS = {
    "incluido": "Incluido",
    "pendiente": "Pendiente",
    "excluido": "Excluido",
    "ilustrativo": "Ilustrativo",
}

MOTIVOS_EXCLUSION = {
    "atribucion": "Atribución no verificable",
    "fuera_ventana": "Fuera de la ventana temporal",
    "sin_contenido_politico": "Sin contenido político o electoral",
    "material_insuficiente": "Material insuficiente",
    "sin_fuente_fecha": "Sin fuente o fecha identificadas",
    "duplicado": "Duplicado",
    "autenticidad": "Autenticidad no verificable",
    "circulacion": "Circulación por debajo del criterio",
}

# Roles de las personas del equipo
ROLES = {
    "usuario": "Codificador",
    "administracion": "Administración",
}

ESTADOS_CODIFICACION = {
    None: "Sin codificar",
    "borrador": "Borrador",
    "enviada": "Codificado",
}

# Explicación breve de cada estado del discurso, para el formulario de registro
EXPLICACION_ESTADOS = {
    "incluido": "Cumple todos los criterios de selección. Entra a los resultados del Barómetro.",
    "pendiente": "Falta verificar algo: la autoría, la publicación original, la cifra de circulación o el material.",
    "excluido": "No cumple algún criterio. Indique el motivo.",
    "ilustrativo": "Se codifica como ejemplo para aprender y para la guía, aunque no cumpla los criterios.",
}

# Codificación ---------------------------------------------------------------

CONFIANZA = {
    "alta": (
        "Alta",
        "Material completo y evidencia clara. Otro codificador asignaría con toda "
        "probabilidad las mismas puntuaciones.",
    ),
    "media": (
        "Media",
        "Material completo, pero al menos una puntuación depende de la interpretación "
        "del contexto o de un fragmento ambiguo.",
    ),
    "baja": (
        "Baja",
        "Material parcial o fragmentario, o interpretación muy incierta.",
    ),
}


def opciones(catalogo, vacia="Seleccione una opción"):
    """Convierte un catálogo en las opciones de una lista desplegable, con una opción vacía al inicio."""
    return {"": vacia, **catalogo}
