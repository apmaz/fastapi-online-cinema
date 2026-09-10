#!/bin/sh

echo "Starting web server..."
exec uvicorn src.main:app \
    --host 0.0.0.0 \
    --port 8000 \
    --reload
