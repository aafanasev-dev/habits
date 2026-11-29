#!/bin/sh
set -e
alembic upgrade head
# exec: uvicorn becomes PID 1 and receives SIGTERM from `docker stop`.
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips="*"
