FROM python:3.12-slim AS python-base

ENV PYTHONUNBUFFERED=1 \
    PDM_CHECK_UPDATE=false \
    PATH=/app/.venv/bin:$PATH

WORKDIR /app

FROM python-base AS builder-base

RUN pip install -U pdm

COPY pyproject.toml pdm.lock ./
RUN --mount=type=cache,target=/root/.cache/pdm \
    pdm install --without dev


FROM python-base

ENV PYTHONPATH=/app

COPY --from=builder-base /app/.venv /app/.venv/
COPY . /app/

WORKDIR /app


CMD [ \
    "uvicorn", \
    "--host", "0.0.0.0", \
    "--port", "80", \
    "--log-level", "critical", \
    "ai_chat_backend:app" \
]
