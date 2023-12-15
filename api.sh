#!/usr/bin/env bash
export PYTHONPATH=/app

cd /app
gunicorn -b 0.0.0.0:80 --worker-class gevent app:app
