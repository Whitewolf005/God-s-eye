#!/usr/bin/env bash
set -euo pipefail
if ! command -v ffmpeg >/dev/null; then
  echo "FFmpeg not installed. On macOS: brew install ffmpeg" >&2
  exit 1
fi
# Two continuous 640x360, 10 fps H.264 live test signals.
# Start MediaMTX first (docker compose up -d mediamtx).
ffmpeg -hide_banner -loglevel warning -re \
  -f lavfi -i 'testsrc2=size=640x360:rate=10' \
  -an -c:v libx264 -preset ultrafast -tune zerolatency \
  -pix_fmt yuv420p -profile:v baseline -g 10 \
  -b:v 450k -maxrate 650k -bufsize 900k \
  -rtsp_transport tcp -f rtsp rtsp://127.0.0.1:8554/demo-entrance &
pid1=$!
ffmpeg -hide_banner -loglevel warning -re \
  -f lavfi -i 'testsrc2=size=640x360:rate=10' -vf 'hue=h=60' \
  -an -c:v libx264 -preset ultrafast -tune zerolatency \
  -pix_fmt yuv420p -profile:v baseline -g 10 \
  -b:v 450k -maxrate 650k -bufsize 900k \
  -rtsp_transport tcp -f rtsp rtsp://127.0.0.1:8554/demo-loading &
pid2=$!
trap 'kill "$pid1" "$pid2" 2>/dev/null || true' EXIT INT TERM
printf 'Publishing demo-entrance and demo-loading to MediaMTX. Ctrl+C to stop.\n'
wait
