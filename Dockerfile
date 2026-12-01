# Signals explorer: the leadership page and the Excel export, served from the latest model run.
# The image holds code only. Scores, names and models are read from Postgres at start-up and kept
# in memory; nothing personal is baked into the image or written to disk (DPDP Act 2023).
FROM python:3.13-slim

# LightGBM needs OpenMP at run time
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MPLBACKEND=Agg \
    EXPLORER_HOST=0.0.0.0 EXPLORER_PORT=8765 MPLCONFIGDIR=/tmp/mpl

WORKDIR /srv
COPY requirements-server.txt .
RUN pip install --no-cache-dir -r requirements-server.txt

COPY propensity/ propensity/
COPY app/ app/

RUN useradd --system --uid 10001 explorer
USER explorer

EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --start-period=10m \
  CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"EXPLORER_PORT\"]}/health',timeout=4)"

CMD ["python", "app/server.py"]
