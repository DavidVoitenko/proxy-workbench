# Headless CLI image. The browser GUI stays loopback-only and is not exposed here.
FROM python:3.12-slim

LABEL org.opencontainers.image.title="Proxy Workbench" \
      org.opencontainers.image.description="Free VPN and free proxies, open source: finds public proxies, checks them against your sites and serves the working ones" \
      org.opencontainers.image.url="https://github.com/DavidVoitenko/proxy-workbench" \
      org.opencontainers.image.source="https://github.com/DavidVoitenko/proxy-workbench" \
      org.opencontainers.image.documentation="https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/automation/docker.md" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PROXY_WORKBENCH_CONTAINER=1 \
    PROXY_WORKBENCH_DATA=/app/data

WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --requirement requirements.txt

COPY proxy_workbench/*.py proxy_workbench/*.json ./proxy_workbench/
COPY proxy_workbench/data/*.json ./proxy_workbench/data/
COPY proxy_workbench/unblock/*.py proxy_workbench/unblock/*.json ./proxy_workbench/unblock/
COPY examples/gallery/*.json ./proxy_workbench/gallery/
COPY proxytool.py examples/service.example.json ./
COPY LICENSE THIRD_PARTY_NOTICES.md ./
RUN groupadd --gid 10001 workbench \
    && useradd --create-home --uid 10001 --gid 10001 --shell /usr/sbin/nologin workbench \
    && install -d -m 0700 -o workbench -g workbench /app/data

USER 10001:10001
VOLUME ["/app/data"]
# Compose supplies role-specific healthchecks. Short CLI jobs have no listener.
# API (`serve`), rotating proxy (`gateway`) and the VPN of compose.vpn.yml.
EXPOSE 8765 8899 7890
# Both kinds of commands: `run`, `serve`, `gateway`... and `unblock ...`.
ENTRYPOINT ["python", "-m", "proxy_workbench"]
CMD ["--help"]
