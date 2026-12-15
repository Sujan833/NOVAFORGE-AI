# NovaForge builder: runs on any always-on host (a free Oracle Cloud VM, Railway, Fly.io, Render...).
#   docker build -t novaforge .
#   docker run -d --restart unless-stopped -p 80:8000 -v novaforge-data:/data --env-file backend/.env novaforge
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NOVAFORGE_NO_REEXEC=1 \
    NOVAFORGE_DATA_DIR=/data \
    HOST=0.0.0.0 \
    PORT=8000

WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend backend
COPY frontend frontend
RUN useradd --create-home novaforge && mkdir -p /data && chown -R novaforge /data /app
USER novaforge
VOLUME ["/data"]
WORKDIR /app/backend
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('PORT','8000'))" || exit 1
# One worker keeps the in-memory build jobs together; threads serve status polling while a build runs.
CMD ["sh", "-c", "gunicorn wsgi:app --bind 0.0.0.0:${PORT} --workers 1 --threads 8 --timeout 600"]
