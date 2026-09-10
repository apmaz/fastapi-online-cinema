#!/bin/sh

echo "Seeding user groups..."
python -m src.database.seeds.run_postgres_seed
