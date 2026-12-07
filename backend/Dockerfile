FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TOME_ROOT=/opt/t-engine4 \
    TOME_VERSION=1.7.6 \
    TOME_WORKERS=1 \
    PORT=8000 \
    DOLL_IMAGES_DIR=/app/backend/.runtime/images

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates luajit lua-lpeg \
    && rm -rf /var/lib/apt/lists/* \
    && luajit -e 'require "lpeg"' \
    && useradd --system --create-home --uid 10001 tome

WORKDIR /app/backend

COPY --chown=tome:tome . /app/backend
RUN mkdir -p /app/backend/.runtime/images \
    && chown -R tome:tome /app/backend/.runtime

USER tome

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=180s --retries=5 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)" || exit 1

CMD ["python3", "server.py"]
