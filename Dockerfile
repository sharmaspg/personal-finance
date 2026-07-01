# ---- personal-financer: single container (app + seeded DB + rules) ----
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    # All mutable state lives here; mount a persistent disk at /app/data in the
    # cloud and the DB + edited rules survive redeploys.
    FINANCER_DATA_DIR=/app/data \
    FINANCER_CONFIG_DIR=/app/data/config \
    FINANCER_DB=/app/data/finance.db

WORKDIR /app

# Dependencies first for better layer caching.
COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

# Application code, theme and demo data.
COPY app.py entrypoint.sh ./
COPY financer/ ./financer/
COPY pages/ ./pages/
COPY .streamlit/ ./.streamlit/
COPY sample_data/ ./sample_data/

# Baked seeds: the entrypoint copies these into /app/data on first boot only,
# so a freshly-mounted persistent volume is initialised with your data + rules,
# and later imports/edits are never overwritten.
COPY data/finance.db ./seed/finance.db
COPY config/ ./seed/config/

# Guard against CRLF if the script was authored on Windows.
RUN sed -i 's/\r$//' entrypoint.sh

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8501')+'/_stcore/health')" || exit 1

ENTRYPOINT ["sh", "entrypoint.sh"]
