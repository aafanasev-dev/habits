#!/usr/bin/env bash
# Build the Docker image and run the app. Stopping this script (Ctrl+C or kill) stops the container.
set -euo pipefail

IMAGE="${IMAGE:-habits:latest}"
NAME="${NAME:-habits}"
PORT="${PORT:-8000}"

cd "$(dirname "$0")"

if [[ ! -f .env ]]; then
  echo "No .env file found. Create one:  cp .env.example .env  and fill in the values." >&2
  exit 1
fi
if ! grep -q '^DATABASE_URL=' .env; then
  echo "No DATABASE_URL in .env. Set it to the PostgreSQL sni_url (see .env.example)." >&2
  exit 1
fi

echo "Building $IMAGE..."
docker build -t "$IMAGE" .

# Remove a leftover container from an earlier run.
docker rm -f "$NAME" >/dev/null 2>&1 || true

cleanup() {
  trap - EXIT INT TERM
  echo
  echo "Stopping $NAME..."
  docker stop "$NAME" >/dev/null 2>&1 || true
}
trap cleanup EXIT
trap 'exit 130' INT TERM

echo "Starting $NAME on http://localhost:$PORT (Ctrl+C to stop)"
docker run --rm --name "$NAME" \
  --user "$(id -u):$(id -g)" \
  -p "$PORT:8000" \
  --env-file .env \
  "$IMAGE" &

wait $!
