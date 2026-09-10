#!/bin/sh

set -e

ALEMBIC_CONFIG="/app/alembic.ini"

echo "Applying existing migrations..."
alembic -c "$ALEMBIC_CONFIG" upgrade head

echo "Generating new migration..."
alembic -c "$ALEMBIC_CONFIG" revision --autogenerate -m "auto migration"

echo "Applying new migration..."
alembic -c "$ALEMBIC_CONFIG" upgrade head
