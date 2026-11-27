# Imagen de producción de ChronusGameHub (Flask + Gunicorn).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# La aplicación no corre como root dentro del contenedor.
RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 8000

# Render inyecta PORT; localmente se usa 8000.
CMD ["sh", "-c", "gunicorn --bind 0.0.0.0:${PORT} --workers 2 --timeout 60 --access-logfile - app:app"]
