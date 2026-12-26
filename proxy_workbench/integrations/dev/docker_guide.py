"""Read-only Docker daemon proxy and container-via-VPN Compose snippets."""
import sys

from proxy_workbench.base.i18n import tr
from . import clients


def _validate_port(port):
    return clients._port(port)


def daemon_snippet(port, *, platform=None):
    """Return read-only instructions to route `docker pull` through the local proxy."""
    port = _validate_port(port)
    plat = sys.platform if platform is None else platform
    url = f'http://127.0.0.1:{port}'
    no_proxy = clients.EXCLUSIONS
    lines = [
        tr(
            '=== Служба Docker (docker pull) ===',
            '=== Docker daemon (docker pull) ===',
        ),
        tr(
            'Proxy Workbench не меняет системные файлы и не просит прав администратора. '
            'Ниже только готовые строки для ручной настройки.',
            'Proxy Workbench never edits system files and never asks for administrator rights. '
            'The lines below are for manual setup only.',
        ),
        '',
    ]
    if plat.startswith('linux'):
        lines.extend([
            tr('Linux (systemd): создайте файл /etc/systemd/system/docker.service.d/http-proxy.conf:',
               'Linux (systemd): create /etc/systemd/system/docker.service.d/http-proxy.conf:'),
        ])
    else:
        lines.extend([
            tr('Docker Desktop (macOS / Windows): откройте Settings, Resources, Proxies '
               'и укажите адрес ниже (чтобы вернуть как было, выключите переключатель):',
               'Docker Desktop (macOS / Windows): open Settings, Resources, Proxies '
               'and enter the address below (turn the toggle off to undo):'),
            f'  Web Server (HTTP):        {url}',
            f'  Secure Web Server (HTTPS): {url}',
            f'  Bypass proxy settings:    {no_proxy}',
            '',
            tr('Linux (systemd, для справки): /etc/systemd/system/docker.service.d/http-proxy.conf:',
               'Linux (systemd, for reference): /etc/systemd/system/docker.service.d/http-proxy.conf:'),
        ])
    lines.extend([
        '[Service]',
        f'Environment="HTTP_PROXY={url}"',
        f'Environment="HTTPS_PROXY={url}"',
        f'Environment="NO_PROXY={no_proxy}"',
        '',
        tr('Применить:', 'Apply:'),
        '  sudo mkdir -p /etc/systemd/system/docker.service.d',
        '  sudo systemctl daemon-reload && sudo systemctl restart docker',
        '',
        tr('Проверить:', 'Check:'),
        "  docker info --format '{{.HTTPProxy}} {{.HTTPSProxy}}'",
        '',
        tr('Вернуть как было:', 'Undo:'),
        '  sudo rm -f /etc/systemd/system/docker.service.d/http-proxy.conf',
        '  sudo systemctl daemon-reload && sudo systemctl restart docker',
    ])
    return '\n'.join(lines) + '\n'


def compose_snippet(port, *, platform=None):
    """Return Compose fragments for running a container behind VPN or the host proxy."""
    port = _validate_port(port)
    plat = sys.platform if platform is None else platform
    no_proxy = clients.EXCLUSIONS
    host = 'host.docker.internal'
    lines = [
        tr(
            '=== Контейнер выходит в сеть через VPN (Docker Compose) ===',
            '=== Container routes through VPN (Docker Compose) ===',
        ),
        tr(
            'Полный файл: examples/docker-vpn/compose.container-via-vpn.yml. '
            'Задайте PROXY_WORKBENCH_VPN_PASSWORD и PW_VPN_KEY в .env рядом с файлом '
            '(пароль не храните в YAML). Сеть internal: true не выпускает контейнер мимо VPN.',
            'Full file: examples/docker-vpn/compose.container-via-vpn.yml. '
            'Set PROXY_WORKBENCH_VPN_PASSWORD and PW_VPN_KEY in .env beside the file '
            '(keep passwords out of YAML). The internal: true network keeps the container from bypassing VPN.',
        ),
        '',
        'services:',
        '  app:',
        '    image: alpine:3.20',
        '    depends_on:',
        '      vpn:',
        '        condition: service_healthy',
        '    networks: [vpn-net]',
        '    environment:',
        '      HTTP_PROXY: http://workbench:${PROXY_WORKBENCH_VPN_PASSWORD:?set in .env}@vpn:7890',
        '      HTTPS_PROXY: http://workbench:${PROXY_WORKBENCH_VPN_PASSWORD:?set in .env}@vpn:7890',
        f'      NO_PROXY: {no_proxy},vpn',
        '',
        'networks:',
        '  vpn-net:',
        '    internal: true',
        '',
        tr(
            '=== Вариант с локальным прокси на этом компьютере ===',
            '=== Option with the local proxy on this computer ===',
        ),
        tr(
            'Файл-переопределение: examples/docker-vpn/compose.host-proxy-override.yml.',
            'Override file: examples/docker-vpn/compose.host-proxy-override.yml.',
        ),
        '',
        'services:',
        '  app:',
        '    extra_hosts:',
        '      - "host.docker.internal:host-gateway"',
        '    environment:',
        f'      HTTP_PROXY: http://{host}:{port}',
        f'      HTTPS_PROXY: http://{host}:{port}',
        f'      NO_PROXY: {no_proxy},{host}',
        '',
    ]
    if plat.startswith('linux'):
        lines.append(tr(
            'Примечание для Linux: убедитесь, что локальный порт принимает соединения от шлюза моста Docker '
            'или используйте отдельный контейнер vpn из примера выше.',
            'Linux note: make sure the local port accepts traffic from the Docker bridge gateway, '
            'or use the separate vpn container from the example above.',
        ))
    lines.extend([
        tr('Вернуть как было:', 'Undo:'),
        '  docker compose -f compose.container-via-vpn.yml down',
        tr('  (или запускайте Compose без файла compose.host-proxy-override.yml).',
           '  (or run Compose without compose.host-proxy-override.yml).'),
    ])
    return '\n'.join(lines) + '\n'


def render(port, *, section='all', platform=None):
    """Render daemon, compose, or both read-only Docker guides."""
    if section not in ('all', 'daemon', 'compose'):
        raise ValueError('section must be all, daemon, or compose')
    parts = []
    if section in ('all', 'daemon'):
        parts.append(daemon_snippet(port, platform=platform))
    if section in ('all', 'compose'):
        parts.append(compose_snippet(port, platform=platform))
    return '\n'.join(parts)
