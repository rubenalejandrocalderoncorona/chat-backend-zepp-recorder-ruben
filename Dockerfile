FROM python:3.12-slim AS python-base

ENV PYTHONUNBUFFERED=1 \
    PDM_CHECK_UPDATE=false \
    PATH=/app/.venv/bin:$PATH

WORKDIR /app

RUN apt-get update \
 && apt-get install -y --no-install-recommends libopus0 ffmpeg


FROM python-base AS builder-base

RUN pip install -U pdm

COPY pyproject.toml pdm.lock ./
RUN --mount=type=cache,target=/root/.cache/pdm \
    pdm install --without dev


FROM python-base

ENV PYTHONPATH=/app

COPY --from=builder-base /app ./
COPY . ./

RUN python /app/utils/patch_opuslib_alpine.py \
 && mkdir -p ~/.local/share \
 && ln -sf /app/data/pywhispercpp ~/.local/share/pywhispercpp

WORKDIR /app

CMD [ \
    "gunicorn", \
    "-b", "0.0.0.0:8000", \
    "--worker-class", "gevent", \
    "ai_chat_backend:app" \
]
