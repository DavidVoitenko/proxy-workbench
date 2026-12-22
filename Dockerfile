# Headless CLI image. The browser GUI stays loopback-only and is not exposed here.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PROXY_WORKBENCH_DATA=/app/data

WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --requirement requirements.txt

COPY proxy_workbench/*.py proxy_workbench/*.json ./proxy_workbench/
# BEGIN generated: sync_scrapoxy_allowlists.py
COPY proxy_workbench/scrapoxy/__init__.py proxy_workbench/scrapoxy/group.py proxy_workbench/scrapoxy/inventory.py proxy_workbench/scrapoxy/migration.py proxy_workbench/scrapoxy/port.py proxy_workbench/scrapoxy/profiles.py proxy_workbench/scrapoxy/saved.py ./proxy_workbench/scrapoxy/
# END generated: sync_scrapoxy_allowlists.py
COPY proxy_workbench/data/*.json ./proxy_workbench/data/
COPY examples/gallery/*.json ./proxy_workbench/gallery/
COPY proxytool.py service.example.json ./
RUN groupadd --gid 10001 workbench \
    && useradd --create-home --uid 10001 --gid 10001 --shell /usr/sbin/nologin workbench \
    && install -d -m 0700 -o workbench -g workbench /app/data

USER 10001:10001
VOLUME ["/app/data"]
# Compose supplies role-specific healthchecks. Short CLI jobs have no listener.
# API (`serve`) and rotating proxy (`gateway`).
EXPOSE 8765 8899
ENTRYPOINT ["python", "proxytool.py"]
CMD ["--help"]
