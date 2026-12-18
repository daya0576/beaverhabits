FROM python:3.14-slim AS python-base
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYSETUP_PATH="/opt/pysetup" \
    VENV_PATH="/opt/pysetup/.venv"
ENV PATH="$VENV_PATH/bin:$PATH"


FROM python-base AS builder-base
ARG UV_EXTRA_ARGS=""
RUN apt-get update && apt-get install --no-install-recommends -y \
        binutils \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*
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
RUN mkdir -p /app/.user && chown nobody:0 /app /app/.user && chmod g+w /app /app/.user
COPY --chown=nobody:0 --chmod=g+w start.sh healthcheck.py ./
COPY --chown=nobody:0 --chmod=g+w beaverhabits ./beaverhabits
COPY --chown=nobody:0 --chmod=g+w statics ./statics
USER nobody

HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
    CMD python healthcheck.py

CMD ["sh", "start.sh", "prd"]
