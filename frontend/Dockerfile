FROM node:22-bookworm-slim AS build

WORKDIR /repo

COPY frontend/package.json frontend/package-lock.json ./frontend/
RUN cd frontend && npm ci

COPY frontend/ ./frontend/
# TypeScript checks tests that import shared backend fixtures.
COPY backend/fixtures/ ./backend/fixtures/
COPY backend/data/ ./backend/data/

ARG VITE_BASE_PATH=/
ARG VITE_API_BASE=
ARG VITE_IMAGE_BASE=
ENV VITE_BASE_PATH=${VITE_BASE_PATH} \
    VITE_API_BASE=${VITE_API_BASE} \
    VITE_IMAGE_BASE=${VITE_IMAGE_BASE}

WORKDIR /repo/frontend
# Skip the Python prebuild guard: the Docker context excludes gfx-* images.
RUN ./node_modules/.bin/tsc -p tsconfig.json --noEmit \
    && ./node_modules/.bin/vite build

FROM nginx:1.27-alpine

COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /repo/frontend/dist /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD wget -qO- http://127.0.0.1/healthz >/dev/null || exit 1
