"""Base de datos de la plataforma.

Las mismas tablas y funciones sirven para dos destinos:
- en el computador de desarrollo, una base SQLite local;
- en producción, la base Postgres de Supabase.

El destino se elige con la variable de entorno BAROMETRO_DB_URL. Si no está
definida, se usa la base local `datos_locales/barometro.db`, que no se sube
al repositorio.

Estructura:
    elecciones      cada elección (por ahora, Presidenciales 2026)
    candidaturas    candidaturas de cada elección, cargadas desde la Registraduría
    usuarios        personas que registran y codifican
    discursos       ficha de registro de cada discurso
    codificaciones  una por discurso y por usuario que lo codifica
    puntuaciones    una por codificación y dimensión (R, D, L, G)
    citas           fragmentos citados que sustentan cada puntuación
"""

import os
import re
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import (
    BigInteger, Boolean, Column, Date, DateTime, ForeignKey, Integer, MetaData,
    String, Table, Text, UniqueConstraint, create_engine, func, insert, select, update,
)

from nucleo.catalogos import VERSION_MATRIZ

DIR_LOCAL = Path(__file__).resolve().parent.parent / "datos_locales"

metadata = MetaData()

elecciones = Table(
    "elecciones", metadata,
    Column("id", Integer, primary_key=True),
    Column("nombre", String(120), nullable=False, unique=True),
    Column("tipo", String(60), nullable=False),
    Column("anio", Integer, nullable=False),
    Column("activa", Boolean, nullable=False, default=True),
)

candidaturas = Table(
    "candidaturas", metadata,
    Column("id", Integer, primary_key=True),
    Column("eleccion_id", ForeignKey("elecciones.id"), nullable=False),
    Column("codigo_partido", String(5), nullable=False),
    Column("partido", String(200), nullable=False),
    Column("codigo_candidato", String(3), nullable=False),
    Column("nombres", String(50), nullable=False),
    Column("apellidos", String(50), nullable=False),
    Column("genero", String(1)),
    Column("sigla", String(6), nullable=False),
    Column("segunda_vuelta", Boolean, nullable=False, default=False),
    Column("activa", Boolean, nullable=False, default=True),
    UniqueConstraint("eleccion_id", "codigo_partido", "codigo_candidato"),
    UniqueConstraint("eleccion_id", "sigla"),
)

usuarios = Table(
    "usuarios", metadata,
    Column("id", Integer, primary_key=True),
    Column("correo", String(200), nullable=False, unique=True),
    Column("nombre_visible", String(120), nullable=False),
    Column("rol", String(20), nullable=False, default="usuario"),  # usuario | administracion
    Column("activo", Boolean, nullable=False, default=True),
    Column("creado_en", DateTime(timezone=True), nullable=False),
)

discursos = Table(
    "discursos", metadata,
    Column("id", Integer, primary_key=True),
    Column("codigo", String(20), nullable=False, unique=True),
    Column("eleccion_id", ForeignKey("elecciones.id"), nullable=False),
    Column("candidatura_id", ForeignKey("candidaturas.id"), nullable=False),
    Column("intervencion_original_id", ForeignKey("discursos.id")),
    # Procedencia
    Column("fecha", Date),
    Column("etapa", String(30)),
    Column("tipo_intervencion", String(30)),
    Column("plataforma", String(30)),
    Column("url", Text),
    Column("fuente_cuenta", Text),
    Column("contexto", Text),
    Column("transcripcion", Text),
    # Circulación
    Column("metrica_tipo", String(30)),
    Column("metrica_valor", BigInteger),
    Column("metrica_exactitud", String(20)),
    Column("metrica_fecha_consulta", Date),
    # Selección
    Column("material", String(30)),
    Column("estado", String(20), nullable=False, default="pendiente"),
    Column("motivo_exclusion", String(40)),
    Column("justificacion_inclusion", Text),
    Column("comentarios", Text),
    # Control
    Column("creado_por", ForeignKey("usuarios.id"), nullable=False),
    Column("creado_en", DateTime(timezone=True), nullable=False),
    Column("actualizado_en", DateTime(timezone=True), nullable=False),
)

codificaciones = Table(
    "codificaciones", metadata,
    Column("id", Integer, primary_key=True),
    Column("discurso_id", ForeignKey("discursos.id"), nullable=False),
    Column("codificador_id", ForeignKey("usuarios.id"), nullable=False),
    Column("version_matriz", String(10), nullable=False),
    Column("estado", String(20), nullable=False, default="borrador"),  # borrador | enviada
    Column("plano_texto", Text),
    Column("plano_discursivo", Text),
    Column("plano_social", Text),
    Column("confianza", String(10)),
    Column("motivo_confianza", Text),
    Column("comentarios", Text),
    Column("creada_en", DateTime(timezone=True), nullable=False),
    Column("actualizada_en", DateTime(timezone=True), nullable=False),
    Column("enviada_en", DateTime(timezone=True)),
    UniqueConstraint("discurso_id", "codificador_id"),
)

puntuaciones = Table(
    "puntuaciones", metadata,
    Column("id", Integer, primary_key=True),
    Column("codificacion_id", ForeignKey("codificaciones.id", ondelete="CASCADE"), nullable=False),
    Column("dimension", String(1), nullable=False),
    Column("puntaje", Integer),
    Column("justificacion", Text),
    UniqueConstraint("codificacion_id", "dimension"),
)

asignaciones = Table(
    "asignaciones", metadata,
    Column("id", Integer, primary_key=True),
    Column("discurso_id", ForeignKey("discursos.id", ondelete="CASCADE"), nullable=False),
    Column("usuario_id", ForeignKey("usuarios.id"), nullable=False),
    Column("asignado_por", ForeignKey("usuarios.id"), nullable=False),
    Column("asignado_en", DateTime(timezone=True), nullable=False),
    UniqueConstraint("discurso_id", "usuario_id"),
)

citas = Table(
    "citas", metadata,
    Column("id", Integer, primary_key=True),
    Column("puntuacion_id", ForeignKey("puntuaciones.id", ondelete="CASCADE"), nullable=False),
    Column("orden", Integer, nullable=False),
    Column("minuto", String(12)),
    Column("texto", Text, nullable=False),
)


# Conexión -----------------------------------------------------------------

def _url():
    url = os.environ.get("BAROMETRO_DB_URL")
    if url:
        return url
    DIR_LOCAL.mkdir(exist_ok=True)
    return f"sqlite:///{DIR_LOCAL / 'barometro.db'}"


motor = create_engine(_url(), future=True)


def crear_tablas():
    metadata.create_all(motor)


def ahora():
    return datetime.now(timezone.utc)


# Elecciones y candidaturas ----------------------------------------------------

def elecciones_activas():
    with motor.connect() as c:
        return c.execute(select(elecciones).where(elecciones.c.activa).order_by(elecciones.c.anio.desc())).mappings().all()


def candidaturas_de(eleccion_id):
    with motor.connect() as c:
        filas = c.execute(
            select(candidaturas).where(candidaturas.c.eleccion_id == eleccion_id, candidaturas.c.activa)
        ).mappings().all()
    return sorted(filas, key=lambda f: _clave_apellido(f["apellidos"]))


def _clave_apellido(apellidos):
    """Ordena "de la Espriella" por Espriella, sin distinguir mayúsculas ni tildes."""
    import unicodedata
    palabras = [p for p in apellidos.split() if p.lower() not in {"de", "del", "la", "las", "los", "y"}]
    texto = " ".join(palabras) or apellidos
    return "".join(ch for ch in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(ch) != "Mn")


def nombre_candidatura(fila):
    return f"{fila['nombres']} {fila['apellidos']}"


# Usuarios ------------------------------------------------------------------

CORREO_NO_IDENTIFICADO = "no-identificado@barometro.invalid"


def listar_usuarios():
    """Usuarios activos en orden alfabético (sin el codificador no identificado)."""
    with motor.connect() as c:
        filas = c.execute(
            select(usuarios).where(usuarios.c.activo, usuarios.c.correo != CORREO_NO_IDENTIFICADO)
        ).mappings().all()
    return sorted(filas, key=lambda u: _sin_tildes(u["nombre_visible"]))


def _sin_tildes(texto):
    import unicodedata
    return "".join(ch for ch in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(ch) != "Mn")


def usuario_no_identificado():
    """Codificador para codificaciones de origen externo (por ejemplo, la matriz del semillero)
    cuyo autor no está registrado en la plataforma. Está inactivo: no inicia sesión ni recibe asignaciones."""
    with motor.begin() as c:
        uid = c.execute(select(usuarios.c.id).where(usuarios.c.correo == CORREO_NO_IDENTIFICADO)).scalar_one_or_none()
        if uid is None:
            uid = c.execute(insert(usuarios).values(
                correo=CORREO_NO_IDENTIFICADO, nombre_visible="Codificador no identificado",
                rol="usuario", activo=False, creado_en=ahora(),
            )).inserted_primary_key[0]
        return uid


def crear_usuario(correo, nombre_visible, rol="usuario"):
    with motor.begin() as c:
        r = c.execute(insert(usuarios).values(correo=correo, nombre_visible=nombre_visible, rol=rol, activo=True, creado_en=ahora()))
        return r.inserted_primary_key[0]


def obtener_usuario(usuario_id):
    with motor.connect() as c:
        return c.execute(select(usuarios).where(usuarios.c.id == usuario_id)).mappings().first()


def es_administracion(usuario_id):
    u = obtener_usuario(usuario_id)
    return bool(u and u["rol"] == "administracion")


def listar_todos_usuarios():
    """Todos los usuarios, activos o no, con su número de discursos asignados y de codificaciones enviadas."""
    asignados = (
        select(asignaciones.c.usuario_id, func.count().label("n_asignados"))
        .group_by(asignaciones.c.usuario_id).subquery()
    )
    enviadas = (
        select(codificaciones.c.codificador_id, func.count().label("n_enviadas"))
        .where(codificaciones.c.estado == "enviada")
        .group_by(codificaciones.c.codificador_id).subquery()
    )
    consulta = (
        select(usuarios, asignados.c.n_asignados, enviadas.c.n_enviadas)
        .outerjoin(asignados, asignados.c.usuario_id == usuarios.c.id)
        .outerjoin(enviadas, enviadas.c.codificador_id == usuarios.c.id)
    )
    with motor.connect() as c:
        filas = c.execute(consulta).mappings().all()
    return sorted(filas, key=lambda u: (not u["activo"], _sin_tildes(u["nombre_visible"])))


def cambiar_activo(usuario_id, activo):
    with motor.begin() as c:
        # El "Codificador no identificado" nunca se activa: nadie debe poder entrar con ese nombre
        c.execute(update(usuarios).where(usuarios.c.id == usuario_id,
                                         usuarios.c.correo != CORREO_NO_IDENTIFICADO).values(activo=activo))


# Asignaciones ----------------------------------------------------------------

def asignados_por_discurso():
    """{discurso_id: [{usuario_id, nombre, estado_codificacion, confianza}, ...]}"""
    consulta = (
        select(
            asignaciones.c.discurso_id, usuarios.c.id.label("usuario_id"), usuarios.c.nombre_visible,
            codificaciones.c.estado.label("estado_codificacion"), codificaciones.c.confianza,
        )
        .join(usuarios, usuarios.c.id == asignaciones.c.usuario_id)
        .outerjoin(
            codificaciones,
            (codificaciones.c.discurso_id == asignaciones.c.discurso_id)
            & (codificaciones.c.codificador_id == asignaciones.c.usuario_id),
        )
        .order_by(usuarios.c.nombre_visible)
    )
    resultado = {}
    with motor.connect() as c:
        for f in c.execute(consulta).mappings():
            resultado.setdefault(f["discurso_id"], []).append(dict(f))
    return resultado


def asignar(discurso_id, usuario_ids, asignado_por):
    """Deja como encargados exactamente a los usuarios indicados."""
    usuario_ids = set(usuario_ids)
    with motor.begin() as c:
        actuales = set(c.execute(
            select(asignaciones.c.usuario_id).where(asignaciones.c.discurso_id == discurso_id)
        ).scalars().all())
        # El codificador no identificado (codificaciones importadas) no se quita al reasignar
        protegido = c.execute(select(usuarios.c.id).where(usuarios.c.correo == CORREO_NO_IDENTIFICADO)).scalar_one_or_none()
        quitar = actuales - usuario_ids - {protegido}
        if quitar:
            c.execute(asignaciones.delete().where(
                asignaciones.c.discurso_id == discurso_id, asignaciones.c.usuario_id.in_(quitar)
            ))
        for uid in usuario_ids - actuales:
            c.execute(insert(asignaciones).values(
                discurso_id=discurso_id, usuario_id=uid, asignado_por=asignado_por, asignado_en=ahora()
            ))


def esta_asignado(discurso_id, usuario_id):
    with motor.connect() as c:
        return c.execute(
            select(asignaciones.c.id).where(
                asignaciones.c.discurso_id == discurso_id, asignaciones.c.usuario_id == usuario_id
            )
        ).first() is not None


# Discursos -----------------------------------------------------------------

CAMPOS_DISCURSO = [
    "eleccion_id", "candidatura_id", "intervencion_original_id", "fecha", "etapa",
    "tipo_intervencion", "plataforma", "url", "fuente_cuenta", "contexto", "transcripcion",
    "metrica_tipo", "metrica_valor", "metrica_exactitud", "metrica_fecha_consulta",
    "material", "estado", "motivo_exclusion", "justificacion_inclusion", "comentarios",
]


def _siguiente_codigo(c, candidatura_id):
    sigla = c.execute(select(candidaturas.c.sigla).where(candidaturas.c.id == candidatura_id)).scalar_one()
    existentes = c.execute(select(discursos.c.codigo).where(discursos.c.codigo.like(f"{sigla}-%"))).scalars().all()
    numeros = [int(m.group(1)) for x in existentes if (m := re.match(rf"{sigla}-(\d+)$", x))]
    return f"{sigla}-{(max(numeros) + 1 if numeros else 1):03d}"


def guardar_discurso(datos, usuario_id, discurso_id=None):
    """Crea o actualiza un discurso. Devuelve su id."""
    valores = {k: datos.get(k) for k in CAMPOS_DISCURSO}
    with motor.begin() as c:
        if discurso_id is None:
            valores.update(
                codigo=_siguiente_codigo(c, valores["candidatura_id"]),
                creado_por=usuario_id, creado_en=ahora(), actualizado_en=ahora(),
            )
            nuevo = c.execute(insert(discursos).values(**valores)).inserted_primary_key[0]
            # Quien registra un discurso queda asignado a él; la administración puede reasignarlo
            c.execute(insert(asignaciones).values(
                discurso_id=nuevo, usuario_id=usuario_id, asignado_por=usuario_id, asignado_en=ahora()
            ))
            return nuevo
        valores["actualizado_en"] = ahora()
        c.execute(update(discursos).where(discursos.c.id == discurso_id).values(**valores))
        return discurso_id


def eliminar_discurso(discurso_id):
    """Elimina un discurso con sus asignaciones, codificaciones, puntuaciones y citas."""
    with motor.begin() as c:
        cods = c.execute(select(codificaciones.c.id).where(codificaciones.c.discurso_id == discurso_id)).scalars().all()
        if cods:
            punts = c.execute(select(puntuaciones.c.id).where(puntuaciones.c.codificacion_id.in_(cods))).scalars().all()
            if punts:
                c.execute(citas.delete().where(citas.c.puntuacion_id.in_(punts)))
                c.execute(puntuaciones.delete().where(puntuaciones.c.id.in_(punts)))
            c.execute(codificaciones.delete().where(codificaciones.c.id.in_(cods)))
        c.execute(asignaciones.delete().where(asignaciones.c.discurso_id == discurso_id))
        # Las republicaciones que apuntaban a este discurso quedan sin vínculo
        c.execute(update(discursos).where(discursos.c.intervencion_original_id == discurso_id)
                  .values(intervencion_original_id=None))
        c.execute(discursos.delete().where(discursos.c.id == discurso_id))


def obtener_discurso(discurso_id):
    with motor.connect() as c:
        return c.execute(select(discursos).where(discursos.c.id == discurso_id)).mappings().first()


def listar_discursos(usuario_id, alcance="mios"):
    """Discursos con su candidatura, su estado y sus encargados.

    alcance: "mios" (asignados al usuario), "otros" (no asignados al usuario) o "todos".
    Cada fila trae "encargados" (lista de usuarios asignados con el estado de su
    codificación), "mi_codificacion" y "n_baja" (codificaciones enviadas con confianza baja).
    """
    propia = (
        select(codificaciones.c.discurso_id, codificaciones.c.estado.label("mi_codificacion"),
               codificaciones.c.confianza.label("mi_confianza"))
        .where(codificaciones.c.codificador_id == usuario_id)
        .subquery()
    )
    baja = (
        select(codificaciones.c.discurso_id, func.count().label("n_baja"))
        .where(codificaciones.c.confianza == "baja", codificaciones.c.estado == "enviada")
        .group_by(codificaciones.c.discurso_id)
        .subquery()
    )
    enviadas = (
        select(codificaciones.c.discurso_id, func.count().label("n_enviadas"))
        .where(codificaciones.c.estado == "enviada")
        .group_by(codificaciones.c.discurso_id)
        .subquery()
    )
    consulta = (
        select(
            discursos.c.id, discursos.c.codigo, discursos.c.fecha, discursos.c.plataforma,
            discursos.c.tipo_intervencion, discursos.c.estado, discursos.c.creado_por,
            candidaturas.c.nombres, candidaturas.c.apellidos,
            propia.c.mi_codificacion, propia.c.mi_confianza, baja.c.n_baja, enviadas.c.n_enviadas,
        )
        .join(candidaturas, candidaturas.c.id == discursos.c.candidatura_id)
        .outerjoin(propia, propia.c.discurso_id == discursos.c.id)
        .outerjoin(baja, baja.c.discurso_id == discursos.c.id)
        .outerjoin(enviadas, enviadas.c.discurso_id == discursos.c.id)
        .order_by(discursos.c.creado_en.desc())
    )
    with motor.connect() as c:
        filas = [dict(f) for f in c.execute(consulta).mappings()]
    encargados = asignados_por_discurso()
    resultado = []
    for f in filas:
        f["encargados"] = encargados.get(f["id"], [])
        asignado = any(e["usuario_id"] == usuario_id for e in f["encargados"])
        if alcance == "mios" and not asignado:
            continue
        if alcance == "otros" and asignado:
            continue
        resultado.append(f)
    return resultado


def codigos_de_discursos(excluir=None):
    """Lista simple de discursos (id, código, candidatura) para elegir una intervención original."""
    with motor.connect() as c:
        filas = c.execute(
            select(discursos.c.id, discursos.c.codigo, candidaturas.c.nombres, candidaturas.c.apellidos)
            .join(candidaturas, candidaturas.c.id == discursos.c.candidatura_id)
            .order_by(discursos.c.codigo)
        ).mappings().all()
    return [f for f in filas if f["id"] != excluir]


# Codificaciones --------------------------------------------------------------

def obtener_codificacion(discurso_id, usuario_id):
    """Codificación del usuario para un discurso, con sus puntuaciones y citas, o None."""
    with motor.connect() as c:
        cod = c.execute(
            select(codificaciones).where(
                codificaciones.c.discurso_id == discurso_id, codificaciones.c.codificador_id == usuario_id
            )
        ).mappings().first()
        if cod is None:
            return None
        resultado = dict(cod)
        resultado["puntuaciones"] = {}
        for p in c.execute(select(puntuaciones).where(puntuaciones.c.codificacion_id == cod["id"])).mappings():
            lista = c.execute(
                select(citas).where(citas.c.puntuacion_id == p["id"]).order_by(citas.c.orden)
            ).mappings().all()
            resultado["puntuaciones"][p["dimension"]] = {
                "puntaje": p["puntaje"], "justificacion": p["justificacion"], "citas": [dict(x) for x in lista],
            }
        return resultado


def codificaciones_enviadas(discurso_id):
    """Codificaciones enviadas de un discurso, con el nombre de quien codificó."""
    with motor.connect() as c:
        filas = c.execute(
            select(codificaciones.c.codificador_id, usuarios.c.nombre_visible)
            .join(usuarios, usuarios.c.id == codificaciones.c.codificador_id)
            .where(codificaciones.c.discurso_id == discurso_id, codificaciones.c.estado == "enviada")
            .order_by(codificaciones.c.enviada_en)
        ).mappings().all()
    resultado = []
    for f in filas:
        cod = obtener_codificacion(discurso_id, f["codificador_id"])
        cod["nombre_codificador"] = f["nombre_visible"]
        resultado.append(cod)
    return resultado


def guardar_codificacion(discurso_id, usuario_id, datos, enviar=False):
    """Guarda (como borrador o enviada) la codificación del usuario.

    datos: planos, confianza, motivo_confianza, comentarios y
    puntuaciones = {"R": {"puntaje", "justificacion", "citas": [{"minuto", "texto"}]}, ...}
    """
    with motor.begin() as c:
        existente = c.execute(
            select(codificaciones.c.id).where(
                codificaciones.c.discurso_id == discurso_id, codificaciones.c.codificador_id == usuario_id
            )
        ).scalar_one_or_none()
        valores = {
            "plano_texto": datos.get("plano_texto"),
            "plano_discursivo": datos.get("plano_discursivo"),
            "plano_social": datos.get("plano_social"),
            "confianza": datos.get("confianza"),
            "motivo_confianza": datos.get("motivo_confianza"),
            "comentarios": datos.get("comentarios"),
            "actualizada_en": ahora(),
        }
        if enviar:
            valores.update(estado="enviada", enviada_en=ahora())
        if existente is None:
            valores.update(
                discurso_id=discurso_id, codificador_id=usuario_id, version_matriz=VERSION_MATRIZ,
                creada_en=ahora(), estado=valores.get("estado", "borrador"),
            )
            cod_id = c.execute(insert(codificaciones).values(**valores)).inserted_primary_key[0]
        else:
            cod_id = existente
            c.execute(update(codificaciones).where(codificaciones.c.id == cod_id).values(**valores))

        # Las puntuaciones y citas se reescriben completas en cada guardado
        ids_previos = c.execute(select(puntuaciones.c.id).where(puntuaciones.c.codificacion_id == cod_id)).scalars().all()
        if ids_previos:
            c.execute(citas.delete().where(citas.c.puntuacion_id.in_(ids_previos)))
            c.execute(puntuaciones.delete().where(puntuaciones.c.codificacion_id == cod_id))
        for dimension, p in (datos.get("puntuaciones") or {}).items():
            pid = c.execute(
                insert(puntuaciones).values(
                    codificacion_id=cod_id, dimension=dimension,
                    puntaje=p.get("puntaje"), justificacion=p.get("justificacion"),
                )
            ).inserted_primary_key[0]
            for orden, cita in enumerate(p.get("citas") or [], start=1):
                c.execute(insert(citas).values(puntuacion_id=pid, orden=orden, minuto=cita.get("minuto"), texto=cita["texto"]))
        return cod_id


# Datos de base -------------------------------------------------------------

ARCHIVO_CANDIDATURAS = Path(__file__).resolve().parent.parent / "datos_base" / "candidaturas.csv"


def sembrar_candidaturas_si_vacia():
    """Carga las candidaturas de datos_base/candidaturas.csv cuando la base no tiene ninguna elección.

    Sirve para una base nueva (por ejemplo, la de la versión publicada). El archivo se genera a partir
    de los archivos de la Registraduría (ver scripts/cargar_candidaturas.py) y no incluye la cédula.
    """
    import csv
    with motor.connect() as c:
        if c.execute(select(func.count()).select_from(elecciones)).scalar():
            return
    if not ARCHIVO_CANDIDATURAS.exists():
        return
    with open(ARCHIVO_CANDIDATURAS, encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    with motor.begin() as c:
        ids = {}
        for r in filas:
            if r["eleccion"] not in ids:
                ids[r["eleccion"]] = c.execute(insert(elecciones).values(
                    nombre=r["eleccion"], tipo=r["tipo"], anio=int(r["anio"]), activa=True)).inserted_primary_key[0]
            c.execute(insert(candidaturas).values(
                eleccion_id=ids[r["eleccion"]], codigo_partido=r["codigo_partido"], partido=r["partido"],
                codigo_candidato=r["codigo_candidato"], nombres=r["nombres"], apellidos=r["apellidos"],
                genero=r["genero"] or None, sigla=r["sigla"], segunda_vuelta=r["segunda_vuelta"] == "True",
                activa=True))


def asegurar_usuario(correo, nombre_visible, rol):
    """Devuelve el id del usuario con ese correo; si no existe, lo crea."""
    with motor.connect() as c:
        u = c.execute(select(usuarios.c.id).where(usuarios.c.correo == correo)).first()
    return u[0] if u else crear_usuario(correo, nombre_visible, rol)
