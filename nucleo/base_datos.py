"""Base de datos de la plataforma.

Las mismas tablas y funciones sirven para dos destinos:
- en el computador de desarrollo, una base SQLite local;
- en producción, la base Postgres de Supabase.

El destino se elige con la variable de entorno BAROMETRO_DB_URL. Si no está
definida, se usa la base local `datos_locales/barometro.db`, que no se sube
al repositorio.

Estructura:
    elecciones      cada elección (por ahora, Presidencial 2026)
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

def listar_usuarios():
    with motor.connect() as c:
        return c.execute(select(usuarios).where(usuarios.c.activo).order_by(usuarios.c.nombre_visible)).mappings().all()


def crear_usuario(correo, nombre_visible, rol="usuario"):
    with motor.begin() as c:
        r = c.execute(insert(usuarios).values(correo=correo, nombre_visible=nombre_visible, rol=rol, activo=True, creado_en=ahora()))
        return r.inserted_primary_key[0]


def obtener_usuario(usuario_id):
    with motor.connect() as c:
        return c.execute(select(usuarios).where(usuarios.c.id == usuario_id)).mappings().first()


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
            return c.execute(insert(discursos).values(**valores)).inserted_primary_key[0]
        valores["actualizado_en"] = ahora()
        c.execute(update(discursos).where(discursos.c.id == discurso_id).values(**valores))
        return discurso_id


def obtener_discurso(discurso_id):
    with motor.connect() as c:
        return c.execute(select(discursos).where(discursos.c.id == discurso_id)).mappings().first()


def listar_discursos(usuario_id):
    """Discursos con su candidatura y el estado de la codificación del usuario indicado."""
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
    consulta = (
        select(
            discursos.c.id, discursos.c.codigo, discursos.c.fecha, discursos.c.plataforma,
            discursos.c.tipo_intervencion, discursos.c.estado,
            candidaturas.c.nombres, candidaturas.c.apellidos,
            propia.c.mi_codificacion, baja.c.n_baja,
        )
        .join(candidaturas, candidaturas.c.id == discursos.c.candidatura_id)
        .outerjoin(propia, propia.c.discurso_id == discursos.c.id)
        .outerjoin(baja, baja.c.discurso_id == discursos.c.id)
        .order_by(discursos.c.creado_en.desc())
    )
    with motor.connect() as c:
        return c.execute(consulta).mappings().all()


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
