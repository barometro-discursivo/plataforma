# Barómetro de violencia política discursiva

Plataforma del proyecto INO-EES-4376 de la Universidad Militar Nueva Granada. Está hecha en Shiny para Python.

## Ver la plataforma en el computador

**Forma fácil (Windows):** dar doble clic en `abrir_plataforma.bat`. Se abre una ventana negra, que es el servidor, y luego el navegador en http://127.0.0.1:8000. Para apagarla, se cierra la ventana negra.

**Desde la terminal:**

```
%USERPROFILE%\entornos\barometro\Scripts\python.exe -m shiny run app.py --port 8000 --reload
```

Luego se abre http://127.0.0.1:8000 en el navegador. Con `--reload`, la página se actualiza sola cada vez que se guarda un cambio en el código.

## Panel del equipo en modo desarrollo

`abrir_plataforma.bat` activa el modo desarrollo (`BAROMETRO_DESARROLLO=1`). En ese modo, la sección Equipo funciona con una base de datos local (`datos_locales/barometro.db`, que no se sube al repositorio) y con usuarios de prueba sin contraseña.

Las candidaturas se cargan desde los archivos básicos de la Registraduría (`CANDIDATOS.TXT` y `PARTIDOS.TXT`):

```
python scripts/cargar_candidaturas.py --eleccion "Presidencial 2026" --tipo Presidencial --anio 2026 --carpeta "<archivos básicos de primera vuelta>" --carpeta-segunda "<archivos básicos de segunda vuelta>"
```

Los discursos que el semillero codificó en Excel se cargan una sola vez con:

```
python scripts/importar_matriz_semillero.py --archivo "<ruta al Excel>" --eleccion "Presidencial 2026"
```

Como la matriz no dice quién codificó, esas codificaciones quedan a nombre del "Codificador no identificado", un usuario inactivo con el que nadie puede entrar. Los discursos sin puntuaciones quedan sin encargado para que la administración los asigne. El script se puede correr varias veces: omite los discursos ya importados.

## Transcripción

En el registro del discurso (paso Material) hay tres formas de obtener la transcripción, sin cuentas ni llaves:

1. **Desde el enlace.** El servidor usa `yt-dlp` para leer los datos del video (plataforma, cuenta, fecha, reproducciones) y sus subtítulos. Si no tiene subtítulos, descarga el audio a una carpeta temporal (`/audio_temporal`, se borra sola a las 2 horas) y el navegador lo transcribe.
2. **Desde un archivo.** El navegador transcribe el video o audio sin enviarlo al servidor.
3. **Con la IA de cada persona.** Se copia la instrucción sugerida y se pega el resultado.

La transcripción en el navegador usa Whisper large-v3-turbo con la librería transformers.js (`www/transcriptor_worker.js`). La primera vez el navegador descarga el modelo, unos 700 MB, desde Hugging Face y lo guarda. Con una tarjeta gráfica compatible (WebGPU, en Chrome o Edge recientes) transcribe unas tres veces más rápido que la duración del audio. Sin ella usa el procesador y es mucho más lento.

**Mantenimiento:** las redes sociales cambian con frecuencia y `yt-dlp` publica actualizaciones para seguirlas. Por eso `requirements.txt` pide una versión mínima y no una fija. Si la lectura de enlaces deja de funcionar, lo primero es actualizarlo: `pip install -U yt-dlp`.

## Modo de prueba en la plataforma publicada

Mientras no esté conectado el inicio de sesión definitivo (Supabase), el panel de codificación puede abrirse con un único usuario para que el equipo conozca la plataforma. Se activa con dos variables secretas en Posit (Settings > Variables, marcadas como secretas):

- `BAROMETRO_PRUEBA_CORREO`: correo del usuario de prueba.
- `BAROMETRO_PRUEBA_CLAVE`: su contraseña.

En este modo no se pueden crear usuarios y la base es temporal: Posit la borra cuando la plataforma se reinicia o se vuelve a publicar. Las candidaturas se cargan solas desde `datos_base/candidaturas.csv`. Si las variables no existen, el panel muestra que el acceso se habilitará próximamente.

Para mostrar los ejemplos del semillero en la versión de prueba se agregan variables secretas `BAROMETRO_PRUEBA_EJEMPLOS`, `BAROMETRO_PRUEBA_EJEMPLOS_2`, `BAROMETRO_PRUEBA_EJEMPLOS_3`, etc. (Posit no acepta textos de más de unos 2.000 caracteres por variable, así que el contenido se reparte). Sus nombres y valores se generan en el computador del proyecto con:

```
python scripts/importar_matriz_semillero.py --archivo "<ruta de la matriz>.xlsx" --variable
```

Los ejemplos se cargan solos cada vez que la plataforma arranca. Van en una variable secreta y no en el repositorio, porque las codificaciones del equipo son confidenciales.

## Instalar en otro computador

1. Instalar Python 3.13.
2. Crear un entorno: `python -m venv entorno`.
3. Instalar los paquetes: `entorno\Scripts\python.exe -m pip install -r requirements.txt`.
4. Ejecutar: `entorno\Scripts\python.exe -m shiny run app.py`.

`requirements.txt` fija la versión exacta de cada paquete y `.python-version` la de Python. Así la plataforma se instala igual hoy que dentro de varios años.

## Instalar en un servidor (área de sistemas)

**Opción 1. Con Docker (recomendada).** El `Dockerfile` empaqueta la plataforma con todo lo que necesita:

```
docker build -t barometro .
docker run -d -p 8000:8000 --name barometro barometro
```

La plataforma queda en el puerto 8000. Para publicarla con un dominio de la Universidad y HTTPS, se pone detrás del proxy inverso que use el área de sistemas (por ejemplo nginx). La plataforma usa WebSockets, así que el proxy debe permitirlos.

**Opción 2. Sin Docker, en un servidor Linux con Python 3.13:**

```
python3.13 -m venv entorno
entorno/bin/pip install -r requirements.txt
entorno/bin/python -m shiny run app.py --host 0.0.0.0 --port 8000
```

Para que se mantenga encendida, se registra como servicio del sistema (por ejemplo con systemd).

**Opción 3. En Posit Connect** (Cloud o servidor propio de la Universidad): se publica directamente desde el repositorio de GitHub.

**Configuración.** Cuando la plataforma use base de datos o servicios externos, las llaves se configuran como variables de entorno del servidor. Nunca van en el código.

## Estructura

```
app.py              archivo principal: arma la navegación
nucleo/             catálogos (listas cerradas y guía de codificación), base de datos e índices
scripts/            carga de candidaturas (archivos de la Registraduría) y de la matriz del semillero
paginas/            una página por archivo
  inicio.py
  barometro.py
  analiza.py
  metodologia.py
  equipo.py
www/estilos.css     diseño: colores, tipografía y espaciado (la identidad se cambia aquí)
requirements.txt    paquetes que necesita la plataforma, con versión exacta
.python-version     versión de Python
Dockerfile          receta para instalarla en un servidor con Docker
abrir_plataforma.bat  solo para abrirla en el computador de desarrollo
```

## Publicación

Se publica en Posit Connect Cloud desde el repositorio de GitHub. Ningún dato del equipo ni ninguna llave van en el código: se configuran como variables secretas en Posit.
