"""Transcripción desde un enlace, sin cuentas ni llaves.

Usa yt-dlp, un programa libre que lee los datos públicos de un video
(YouTube, TikTok, X, Facebook, Instagram y muchos más):

1. Datos del video: plataforma, cuenta, fecha de publicación y reproducciones.
2. Subtítulos, si el video los tiene (primero los puestos por la cuenta,
   luego los automáticos). Se convierten en texto con el minuto de cada frase.
3. Si no hay subtítulos, descarga solo el audio a una carpeta temporal para
   que el navegador de la persona lo transcriba con Whisper. El audio se borra
   después; nunca se guarda en la base de datos.

Las redes sociales pueden bloquear las descargas desde servidores en la nube.
En ese caso, la persona sube el archivo o pega la transcripción.
"""

import json
import re
import secrets
import tempfile
import time
from datetime import date, datetime
from pathlib import Path

import yt_dlp

# Carpeta temporal para los audios que transcribe el navegador. Se sirve en
# /audio_temporal con nombres imposibles de adivinar y se limpia sola.
CARPETA_AUDIO = Path(tempfile.gettempdir()) / "barometro_audio"
CARPETA_AUDIO.mkdir(exist_ok=True)
VIDA_AUDIO_SEGUNDOS = 2 * 3600
TAMANO_MAXIMO_AUDIO = 300 * 1024 * 1024  # 300 MB
DURACION_MAXIMA_SEGUNDOS = 3 * 3600  # 3 horas

# Extractor de yt-dlp -> clave de la lista de plataformas
PLATAFORMAS = {
    "youtube": "youtube", "tiktok": "tiktok", "twitter": "x", "instagram": "instagram",
    "facebook": "facebook", "kick": "kick",
}


class ErrorEnlace(Exception):
    """Error con un mensaje para mostrar a la persona, en lenguaje llano."""


def _opciones_base():
    return {"quiet": True, "no_warnings": True, "noplaylist": True, "socket_timeout": 30, "noprogress": True}


def _mensaje_error(error):
    texto = str(error).lower()
    if "login" in texto or "sign in" in texto or "cookies" in texto or "private" in texto:
        return ("La red social no permite leer este video sin iniciar sesión, o el video es privado. "
                "Suba el archivo de video o audio, o pegue la transcripción.")
    if "unsupported url" in texto:
        return "No se reconoce el enlace. Revise que sea el enlace directo al video."
    if "unavailable" in texto or "removed" in texto or "404" in texto:
        return "El video ya no está disponible en la plataforma. Suba el archivo si tiene una copia."
    return ("No fue posible leer el enlace desde el servidor. Puede que la red social bloquee la descarga. "
            "Suba el archivo de video o audio, o pegue la transcripción.")


def _validar(url):
    url = (url or "").strip()
    if not re.match(r"^https?://", url, re.I):
        raise ErrorEnlace("Escriba un enlace completo que empiece por https://")
    return url


# Datos y subtítulos --------------------------------------------------------------

def consultar_enlace(url):
    """Lee los datos del video y, si existen, sus subtítulos en español."""
    url = _validar(url)
    try:
        with yt_dlp.YoutubeDL({**_opciones_base(), "skip_download": True}) as ydl:
            info = ydl.extract_info(url, download=False)
            pista, origen = _elegir_subtitulos(info)
            texto = None
            if pista:
                contenido = ydl.urlopen(pista["url"]).read().decode("utf-8", errors="replace")
                texto = _subtitulos_a_texto(contenido, pista.get("ext"))
    except ErrorEnlace:
        raise
    except Exception as e:  # yt-dlp lanza muchos tipos de error
        raise ErrorEnlace(_mensaje_error(e)) from e

    fecha = None
    if info.get("upload_date"):
        fecha = datetime.strptime(info["upload_date"], "%Y%m%d").date()
    elif info.get("timestamp"):
        fecha = datetime.fromtimestamp(info["timestamp"]).date()
    return {
        "titulo": info.get("title"),
        "plataforma": PLATAFORMAS.get((info.get("extractor_key") or "").lower(), None),
        "cuenta": info.get("channel") or info.get("uploader") or info.get("uploader_id"),
        "fecha": fecha,
        "reproducciones": info.get("view_count"),
        "fecha_consulta": date.today(),
        "duracion": info.get("duration"),
        "transcripcion": texto or None,
        "origen_subtitulos": origen if texto else None,
    }


def _elegir_subtitulos(info):
    """Prefiere subtítulos en español puestos por la cuenta; luego los automáticos del idioma original."""
    def pista_de(lista):
        for fmt in ("json3", "vtt", "srt"):
            for p in lista:
                if p.get("ext") == fmt and p.get("url"):
                    return p
        return None

    for fuente, origen in ((info.get("subtitles") or {}, "manuales"), (info.get("automatic_captions") or {}, "automaticos")):
        idiomas = [k for k in fuente if k.split("-")[0] == "es"]
        # En los automáticos de YouTube, "es-orig" es el idioma original; "es" puede ser una traducción
        idiomas.sort(key=lambda k: (0 if k.endswith("-orig") else 1 if k == "es" else 2, k))
        for idioma in idiomas:
            pista = pista_de(fuente[idioma])
            if pista:
                return pista, origen
    return None, None


def marca_tiempo(segundos):
    segundos = int(segundos or 0)
    h, resto = divmod(segundos, 3600)
    m, s = divmod(resto, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def _agrupar(frases, cada=20):
    """Une frases cortas en párrafos de unos 20 segundos, cada uno con su minuto de inicio."""
    parrafos, inicio, actual = [], None, []
    for t, texto in frases:
        texto = re.sub(r"\s+", " ", texto).strip()
        texto = re.sub(r"(\[[^\]]+\])(\s*\1)+", r"\1", texto)  # "[música] [música]" -> "[música]"
        if not texto or (actual and actual[-1] == texto):
            continue
        if inicio is None:
            inicio = t
        actual.append(texto)
        if t - inicio >= cada and re.search(r"[.?!]$", texto) or t - inicio >= cada * 2:
            parrafos.append(f"[{marca_tiempo(inicio)}] {' '.join(actual)}")
            inicio, actual = None, []
    if actual:
        parrafos.append(f"[{marca_tiempo(inicio)}] {' '.join(actual)}")
    return "\n\n".join(parrafos)


def _subtitulos_a_texto(contenido, ext):
    if ext == "json3":
        datos = json.loads(contenido)
        frases = []
        for ev in datos.get("events", []):
            texto = "".join(s.get("utf8", "") for s in ev.get("segs") or [])
            if texto.strip():
                frases.append((ev.get("tStartMs", 0) / 1000, texto))
        return _agrupar(frases)
    # VTT o SRT: bloques con "inicio --> fin" y texto; los automáticos repiten líneas
    frases, anterior = [], None
    for bloque in re.split(r"\n\s*\n", contenido.replace("\r", "")):
        m = re.search(r"(\d+:)?(\d{1,2}):(\d{2})[.,]\d+\s*-->", bloque)
        if not m:
            continue
        h = int(m.group(1)[:-1]) if m.group(1) else 0
        t = h * 3600 + int(m.group(2)) * 60 + int(m.group(3))
        lineas = [re.sub(r"<[^>]+>", "", ln).strip() for ln in bloque.split("\n") if "-->" not in ln]
        for ln in lineas:
            if ln and not ln.isdigit() and ln != anterior:
                frases.append((t, ln))
                anterior = ln
    return _agrupar(frases)


# Audio para transcribir en el navegador ----------------------------------------

def limpiar_audios_viejos():
    ahora = time.time()
    for f in CARPETA_AUDIO.glob("*"):
        try:
            if ahora - f.stat().st_mtime > VIDA_AUDIO_SEGUNDOS:
                f.unlink()
        except OSError:
            pass


def descargar_audio(url, duracion=None, maximo_segundos=DURACION_MAXIMA_SEGUNDOS):
    """Descarga el audio (o el video más liviano, si no hay audio aparte) y devuelve el nombre del archivo."""
    url = _validar(url)
    if duracion and duracion > maximo_segundos:
        horas = maximo_segundos / 3600
        limite = f"{horas:g} horas" if horas >= 2 else ("1 hora" if horas == 1 else f"{maximo_segundos // 60} minutos")
        raise ErrorEnlace(f"El video dura más de {limite}. Use un fragmento o pegue la transcripción.")
    limpiar_audios_viejos()
    ficha = secrets.token_urlsafe(16)
    opciones = {
        **_opciones_base(),
        "format": "bestaudio[ext=m4a]/bestaudio/worst[acodec!=none]/worst",
        "outtmpl": str(CARPETA_AUDIO / f"{ficha}.%(ext)s"),
        "max_filesize": TAMANO_MAXIMO_AUDIO,
    }
    try:
        with yt_dlp.YoutubeDL(opciones) as ydl:
            ydl.download([url])
    except Exception as e:
        raise ErrorEnlace(_mensaje_error(e)) from e
    archivos = [f for f in CARPETA_AUDIO.glob(f"{ficha}.*") if not f.name.endswith(".part")]
    if not archivos:
        raise ErrorEnlace("El audio supera el tamaño permitido o no se pudo descargar. Suba un fragmento del archivo.")
    return archivos[0].name
