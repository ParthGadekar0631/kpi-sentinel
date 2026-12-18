FROM ghcr.io/astral-sh/uv:0.8.6 AS uv
FROM python:3.13-slim
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
ENV PYTHONPATH=/app/src PATH=/app/.venv/bin:$PATH HOME=/tmp
COPY src src
COPY scripts scripts
COPY docs/schema.sql docs/schema.sql
COPY migrations migrations
COPY alembic.ini .
RUN mkdir -p data/private && chown 10001 data/private
USER 10001
COPY .streamlit .streamlit
