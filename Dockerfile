# Headless CLI image. The browser GUI stays loopback-only and is not exposed here.
FROM python:3.12-slim

LABEL org.opencontainers.image.title="Proxy Workbench" \
      org.opencontainers.image.description="Free VPN and free proxies, open source: finds public proxies, checks them against your sites and serves the working ones" \
      org.opencontainers.image.url="https://github.com/DavidVoitenko/proxy-workbench" \
      org.opencontainers.image.source="https://github.com/DavidVoitenko/proxy-workbench" \
      org.opencontainers.image.documentation="https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/automation/docker.md" \
      org.opencontainers.image.licenses="AGPL-3.0-only"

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

# .dockerignore admits only the modules and the public JSON of this folder.
COPY proxy_workbench/ ./proxy_workbench/
COPY examples/gallery/*.json ./proxy_workbench/gallery/
COPY proxytool.py examples/service.example.json ./
COPY LICENSE THIRD_PARTY_NOTICES.md ./
# The base image comes without the compiled files of Python, and nothing may be written at run time. Without them every
# start compiles again. They name the content of their source and no time, so a mounted or newer source still counts.
# pip has compiled its packages already.
RUN PYTHONHASHSEED=1 python -m compileall -q --invalidation-mode checked-hash -x site-packages \
        /app "$(python -c 'import sysconfig; print(sysconfig.get_path("stdlib"))')" \
    && groupadd --gid 10001 workbench \
    && useradd --create-home --uid 10001 --gid 10001 --shell /usr/sbin/nologin workbench \
    && install -d -m 0700 -o workbench -g workbench /app/data \
    && install -d -m 0700 -o root -g root /app/gateway

USER 10001:10001
VOLUME ["/app/data"]
# Compose supplies role-specific healthchecks. Short CLI jobs have no listener.
# API (`serve`), rotating proxy (`gateway`) and the VPN of compose.vpn.yml.
EXPOSE 8765 8899 7890
# Both kinds of commands: `run`, `serve`, `gateway`... and `unblock ...`.
ENTRYPOINT ["python", "-m", "proxy_workbench"]
CMD ["--help"]
