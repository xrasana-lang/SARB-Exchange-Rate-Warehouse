FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /bin/uv

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

RUN useradd --create-home --uid 10001 app \
    && mkdir -p /data/prefect \
    && chown app:app /data/prefect

COPY src ./src
COPY --chown=app:app dbt ./dbt
COPY --chown=app:app sql ./sql

USER 10001

CMD ["/app/.venv/bin/python", "src/serve_sarb_flow.py"]
