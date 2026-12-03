# Barómetro de violencia política discursiva

Plataforma del proyecto INO-EES-4376 de la Universidad Militar Nueva Granada. Está hecha en Shiny para Python.

## Ver la plataforma en el computador

**Forma fácil (Windows):** dar doble clic en `abrir_plataforma.bat`. Se abre una ventana negra, que es el servidor, y luego el navegador en http://127.0.0.1:8000. Para apagarla, se cierra la ventana negra.

**Desde la terminal:**

```
C:\Users\nande\entornos\barometro\Scripts\python.exe -m shiny run app.py --port 8000 --reload
```

Luego se abre http://127.0.0.1:8000 en el navegador. Con `--reload`, la página se actualiza sola cada vez que se guarda un cambio en el código.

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
