FROM python:3.11-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    sqlite3 \
    libsqlite3-dev \
    curl \
    openssh-client \
    fonts-dejavu-core \
    fonts-noto-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY cryptoscope/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN mkdir -p /scripts /data /opt/seed

COPY cryptoscope/data/all_markets_3yr.csv /opt/seed/all_markets_3yr.csv
COPY cryptoscope/data/hourly_6coins_2yr.csv /opt/seed/hourly_6coins_2yr.csv
COPY cryptoscope/data/tinkoff_ru_2yr.csv /opt/seed/tinkoff_ru_2yr.csv
COPY cryptoscope/data/long_term_7y/ /opt/seed/long_term_7y/
COPY cryptoscope/data/seo.db /opt/seed/seo.db
COPY cryptoscope/data/intl_pseo.db /opt/seed/intl_pseo.db

COPY cryptoscope/scripts/ /scripts/
RUN chmod +x /scripts/*.py

RUN python /scripts/build_db.py

COPY cryptoscope/app/ /app/app/

# Research tab data (resource_portfolio et al.) is read from /app/data at runtime.
# Local DB and raw event exports are excluded via .dockerignore.
COPY cryptoscope/data/ /app/data/

COPY cryptoscope/start.sh /start.sh
RUN chmod +x /start.sh

EXPOSE 3000

ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app
ENV PORT=3000
ENV MALLOC_ARENA_MAX=2
ENV OPENBLAS_NUM_THREADS=1
ENV OMP_NUM_THREADS=1
ENV MKL_NUM_THREADS=1
ENV NUMEXPR_NUM_THREADS=1

CMD ["/start.sh"]
