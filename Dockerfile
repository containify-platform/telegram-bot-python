FROM python:3.14-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --compile-bytecode --python /usr/local/bin/python

FROM python:3.14-slim
WORKDIR /app
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
COPY --from=build /app/.venv ./.venv
COPY bot ./bot
RUN useradd --uid 1000 --no-create-home bot
USER bot
EXPOSE 3000
CMD ["python", "-m", "bot"]
