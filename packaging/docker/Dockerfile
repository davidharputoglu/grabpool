# Image Docker de Grabpool : interface web locale + moteur de téléchargement.
# Multi-architecture : linux/amd64, linux/arm64, linux/arm/v7 (Raspberry Pi 3 et plus).
# Construire depuis la racine du dépôt :
#   docker build -f packaging/docker/Dockerfile -t grabpool:0.1 .

FROM python:3.12-slim-bookworm

LABEL org.opencontainers.image.title="Grabpool" \
      org.opencontainers.image.description="Téléchargeur libre : vidéos, musiques, galeries et fichiers directs" \
      org.opencontainers.image.version="0.1" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.authors="David HARPUTOGLU (aidé par IA) <kasparof57@gmail.com>"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    GRABPOOL_DATA_DIR=/data

RUN apt-get update \
    && apt-get install -y --no-install-recommends aria2 ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/grabpool
COPY app ./app
COPY LICENSE README.md ./

RUN pip install --no-cache-dir --upgrade "yt-dlp>=2025.1.1" "gallery-dl>=1.29" \
    && useradd --create-home --uid 1000 grabpool \
    && mkdir -p /data /data/downloads \
    && chown -R grabpool:grabpool /data /opt/grabpool

USER grabpool
VOLUME ["/data"]
EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/state', timeout=3)" || exit 1

ENTRYPOINT ["python", "-m", "app"]
CMD ["web", "--host", "0.0.0.0", "--port", "8765", "--no-open"]
