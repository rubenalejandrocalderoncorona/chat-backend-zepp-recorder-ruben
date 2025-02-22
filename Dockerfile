FROM python:3.12-slim AS python-base

ENV PYTHONUNBUFFERED=1 \
    PDM_CHECK_UPDATE=false \
    PATH=$PATH:/app/.venv/bin

WORKDIR /app

RUN apt-get update \
 && apt-get install -y libopus0


FROM python-base AS builder-base

RUN pip install -U pdm

COPY pyproject.toml pdm.lock ./
RUN pdm install --without dev


FROM python-base

ENV PYTHONPATH=/app

COPY --from=builder-base /app ./
COPY . ./

RUN python /app/utils/patch_opuslib_alpine.py

WORKDIR /app

CMD [ \
    "gunicorn", \
    "-b", "0.0.0.0:80", \
    "--worker-class", "gevent", \
    "ai_chat_backend:app" \
]
