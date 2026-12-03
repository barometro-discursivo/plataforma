# Barómetro de violencia política discursiva: imagen para servidor.
#
# Construir:  docker build -t barometro .
# Ejecutar:   docker run -p 8000:8000 barometro
# Luego abrir http://<servidor>:8000

FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Paquetes de Python, con las versiones exactas de requirements.txt
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Código de la plataforma
COPY . .

EXPOSE 8000

CMD ["python", "-m", "shiny", "run", "app.py", "--host", "0.0.0.0", "--port", "8000"]
