#!/bin/bash
set -euo pipefail
./window "$DISPLAY" &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
for i in {1..50}; do
  kill -0 "$pid"
  if xdotool search --onlyvisible --pid "$pid" --name 'Hello, Nui' >/dev/null 2>&1 || xdotool search --onlyvisible --name 'Hello, Nui' >/dev/null; then
    sleep 1
    kill -0 "$pid"
    exit 0
  fi
  sleep .2
done
exit 1
