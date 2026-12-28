FROM python:3.14-alpine AS python-base
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYSETUP_PATH="/opt/pysetup" \
    VENV_PATH="/opt/pysetup/.venv"
ENV PATH="$VENV_PATH/bin:$PATH"
RUN apk upgrade --no-cache \
    && rm -rf /usr/local/lib/python*/ensurepip \
              /usr/local/lib/python*/site-packages/pip* \
              /usr/local/lib/python*/site-packages/setuptools* \
              /usr/local/lib/python*/site-packages/wheel* \
              /usr/local/bin/pip*


FROM python-base AS builder-base
ARG UV_EXTRA_ARGS=""
RUN apk add --no-cache binutils
COPY --from=ghcr.io/astral-sh/uv:0.9.18 /uv /bin/uv
WORKDIR $PYSETUP_PATH

COPY uv.lock pyproject.toml ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --no-dev ${UV_EXTRA_ARGS}

# Strip debug symbols from native extensions & empty unused NiceGUI JS bundles
RUN set -eux; \
    find "$VENV_PATH" -name "*.so" -exec strip --strip-unneeded {} + || true; \
    for elem in plotly mermaid aggrid json_editor scene xterm leaflet uplot joystick; do \
        rm -rf $VENV_PATH/lib/python*/site-packages/nicegui/elements/$elem/dist/*; \
    done; \
    rm -rf $VENV_PATH/lib/python*/site-packages/nicegui/testing \
           $VENV_PATH/lib/python*/site-packages/pip* \
           $VENV_PATH/lib/python*/site-packages/setuptools* \
           $VENV_PATH/lib/python*/site-packages/wheel*


FROM python-base AS production
EXPOSE 8080
COPY --from=builder-base $VENV_PATH $VENV_PATH
WORKDIR /app
COPY --chown=nobody:0 start.sh healthcheck.py ./
COPY --chown=nobody:0 beaverhabits ./beaverhabits
COPY --chown=nobody:0 statics ./statics
RUN mkdir -p /app/.user && chown nobody:0 /app /app/.user && chmod -R g+w /app
USER nobody

HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
    CMD python healthcheck.py

CMD ["sh", "start.sh", "prd"]
