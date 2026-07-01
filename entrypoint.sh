#!/bin/sh
# Seed the DB and editable config into the data volume on first boot, then start
# Streamlit. Anything that already exists is left untouched, so your imports and
# rule edits persist across redeploys when /app/data is a mounted disk.
set -e

DATA_DIR="${FINANCER_DATA_DIR:-/app/data}"
CONFIG_DIR="${FINANCER_CONFIG_DIR:-/app/data/config}"
DB="${FINANCER_DB:-$DATA_DIR/finance.db}"

mkdir -p "$DATA_DIR" "$CONFIG_DIR"

if [ ! -f "$DB" ]; then
  echo "Seeding database -> $DB"
  cp /app/seed/finance.db "$DB"
fi

for f in categories.yaml banks.yaml sources.yaml; do
  if [ ! -f "$CONFIG_DIR/$f" ] && [ -f "/app/seed/config/$f" ]; then
    echo "Seeding config -> $CONFIG_DIR/$f"
    cp "/app/seed/config/$f" "$CONFIG_DIR/$f"
  fi
done

PORT="${PORT:-8501}"
echo "Starting personal-financer on 0.0.0.0:$PORT"
exec streamlit run app.py \
  --server.address=0.0.0.0 \
  --server.port="$PORT" \
  --server.headless=true
