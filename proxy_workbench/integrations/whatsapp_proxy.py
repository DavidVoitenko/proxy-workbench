"""Plan, run and stop the official WhatsApp chat proxy on a private Linux Docker host."""
from __future__ import annotations

import argparse
import hashlib
from html import escape
from ipaddress import IPv4Address, IPv4Network
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlencode

from proxy_workbench.base import local_files as corporate_bundle, project_sign
from .telegram import profile as telegram_profile


# Docker Hub facebook/whatsapp_proxy, 2026-12-17. Pin the platform manifest
# for the operator and its config digest (local image ID) for the engine.
_PINS = {
    'arm64': ('01845f135ec3f325b17e545d8bb12908aed16b951a98eb5ccc7506e7036f86d0',
              '59a38945ef69bb9bfd01d8b12b5943111ecddecac6b256101825b6b62f1ce0e9'),
    'amd64': ('24bdeacb77373ca7a736cdb56225d973320dc74341be5c279ecf6fa49c7d41ee',
              '2824ceafb7f1a4cb28dd08dfc8e18de914de75de489a9c30334ec490732dc301'),
}
_REPO = 'facebook/whatsapp_proxy'
_LABEL = 'org.proxyworkbench.whatsapp.plan'
_PORTS = (443, 587)
_PRIVATE = tuple(IPv4Network(value) for value in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))
_ID = re.compile('[a-f0-9]{64}')


class Error(ValueError):
    """Fixed codes only. No raw Docker output crosses the command boundary."""


def _arch():
    host = platform.machine().lower()
    return {'aarch64': 'arm64', 'x86_64': 'amd64'}.get(host, host)


def _plan(host, arch):
    try:
        addr = IPv4Address(host)
    except ValueError:
        raise Error('private_address_required') from None
    if str(addr) != host or not any(addr in net and addr not in (net.network_address, net.broadcast_address)
                                    for net in _PRIVATE):
        raise Error('private_address_required')
    if arch not in _PINS:
        raise Error('unsupported_architecture')
    manifest, image = _PINS[arch]
    plan = dict(host=host, architecture=arch, image=_REPO + '@sha256:' + manifest,
                image_id='sha256:' + image, chat_port=443, media_port=587,
                publishes_stats=False, restart='no', network='bridge', nofile=65536, schema=1)
    digest = hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return dict(plan, plan_id=digest, name='pwb-whatsapp-' + digest[:20])


def _docker(*args):
    # Avoid ambient contexts, config, credential helpers and proxy settings.
    binary = next((p for p in ('/usr/bin/docker', '/usr/local/bin/docker') if Path(p).is_file()), None)
    if not binary:
        raise Error('docker_missing')
    try:
        with tempfile.TemporaryDirectory() as empty:
            result = subprocess.run([binary, '--host', 'unix:///var/run/docker.sock',
                                     '--config', empty, *args], cwd=empty,
                                    env={'HOME': empty, 'PATH': '/usr/bin:/bin:/usr/local/bin'},
                                    # A download depends on the line, every other answer is local.
                                    timeout=1800 if args[:2] == ('image', 'pull') else 30, stdin=subprocess.DEVNULL, capture_output=True)
    except subprocess.TimeoutExpired:
        raise Error('outcome_unknown') from None
    except OSError:
        raise Error('docker_unavailable') from None
    if result.returncode:
        raise Error('docker_failed')
    return result.stdout.strip()


def _inspect(kind, key):
    try:
        row, = json.loads(_docker(kind, 'inspect', key))
        if not isinstance(row, dict):
            raise ValueError
        return row
    except Error:
        raise
    except (ValueError, TypeError, RecursionError):
        raise Error('invalid_docker_response') from None


def _ports(plan):
    return {f'{p}/tcp': [dict(HostIp=plan['host'], HostPort=str(p))] for p in _PORTS}


def _state(plan, expected=None):
    row = _inspect('container', expected or plan['name'])
    identity = row.get('Id')
    config, options, state = row['Config'], row['HostConfig'], row['State']
    if (not isinstance(identity, str) or not _ID.fullmatch(identity)
            or expected is not None and identity != expected
            or row['Name'] != '/' + plan['name'] or row['Image'] != plan['image_id']
            or config['Labels'].get(_LABEL) != plan['plan_id']
            or config['User'] != 'haproxy' or config['Entrypoint'] != ['docker-entrypoint.sh']
            or config['Cmd'] != ['/usr/local/bin/start.sh'] or options['NetworkMode'] != 'bridge'
            or options['Privileged'] or options.get('PublishAllPorts') or row.get('Mounts')
            or options['PortBindings'] != _ports(plan) or options['RestartPolicy']['Name'] != 'no'):
        raise Error('container_changed')
    running = state.get('Running') is True and state.get('Status') == 'running'
    if running:
        actual = {k: v for k, v in row['NetworkSettings']['Ports'].items() if v}
        if actual != _ports(plan):
            raise Error('bindings_changed')
    health = (state.get('Health') or {}).get('Status')
    if health not in ('healthy', 'starting', 'unhealthy'):
        health = 'unknown'
    return dict(container=identity, running=running, health=health, ready=running and health == 'healthy')


def _start(plan, output=None):
    image = _inspect('image', plan['image_id'])
    if (image.get('Id') != plan['image_id'] or image.get('Os') != 'linux'
            or image.get('Architecture') != plan['architecture']):
        raise Error('image_mismatch')
    ports = [part for port in _PORTS for part in ('--publish', f"{plan['host']}:{port}:{port}/tcp")]
    raw = _docker('container', 'create', '--pull=never', '--name', plan['name'],
                  '--label', _LABEL + '=' + plan['plan_id'], '--restart=no', '--network=bridge',
                  # The pinned HAProxy needs 55,028 descriptors. Docker
                  # daemons can otherwise default to a hard limit of 4,096.
                  '--ulimit', f"nofile={plan['nofile']}:{plan['nofile']}",
                  '--security-opt=no-new-privileges', '--cap-drop=ALL', '--log-driver=none',
                  *ports, plan['image_id'])
    identity = raw.decode('ascii', 'replace')
    if not _ID.fullmatch(identity):
        raise Error('outcome_unknown')
    try:
        if _state(plan, identity)['running']:
            raise Error('container_changed')
        _docker('container', 'start', identity)
        deadline = time.monotonic() + 60
        while True:
            current = _state(plan, identity)
            if not current['running']:
                raise Error('startup_failed')
            if output is None:
                return current
            if current['ready']:
                return {**current, **_write_guide(plan, output)}
            if time.monotonic() >= deadline:
                raise Error('not_ready')
            time.sleep(1)
    except (Error, KeyError, TypeError, AttributeError, KeyboardInterrupt):
        # The ID came from our successful create, never from an existing name.
        # Leave a timed-out start visible to the operator if cleanup fails.
        try:
            _docker('container', 'rm', '--force', identity)
        except Error:
            raise Error('cleanup_unconfirmed') from None
        raise


def _link(host):
    return 'https://wa.me/proxy?' + urlencode(dict(host=host, chatPort=443, mediaPort=587, chatTLS='true'))


def _page(host):
    link = _link(host)
    script, digest = telegram_profile.qr_script('whatsapp')
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'">
<title>WhatsApp · Proxy Workbench</title></head>
<body><main><h1>WhatsApp · Proxy Workbench</h1>
<p>Keep this page private. Use a phone on the trusted network.
No VPN client is needed. WhatsApp calls do not use this proxy.</p>
<div id="qr">Enable JavaScript to display the QR code.</div>
<p><a id="whatsapp" rel="noreferrer" href="{escape(link, quote=True)}">Set up WhatsApp</a></p>
<p>The link can send the private address to WhatsApp. For manual setup, open Settings → Storage and data → Proxy.</p>
<p>Host {host} · Chat 443 (TLS) · Media 587</p>
<p>Для ручной настройки откройте Настройки → Данные и хранилище → Прокси.
Ссылка и QR содержат адрес сервера. Не публикуйте их.
VPN-клиент не нужен. Звонки через прокси не работают.</p>
{project_sign.footer('en', link=False)}</main><script>{script}</script></body></html>
""".encode()


def _guide_target(output):
    if Path(output).suffix.lower() not in ('.html', '.txt'):
        raise Error('guide_format_required')
    try:
        target = corporate_bundle.local_path(output)
        parent = target.parent.lstat()
        # Fail before exposing the service if the destination is already
        # occupied. publish_private_file also enforces exclusivity at write.
        try:
            target.lstat()
        except FileNotFoundError:
            return target, parent
    except (ValueError, OSError):
        pass
    raise Error('guide_not_written')


def _write_guide(plan, output):
    target, parent = output
    try:
        host = plan['host']
        data = (_link(host) + '\n').encode() if target.suffix.lower() == '.txt' else _page(host)
        corporate_bundle.publish_private_file(target, data, expected_parent=parent)
    except (ValueError, OSError, NotImplementedError):
        raise Error('guide_not_written') from None
    return dict(written=True, chat_port=plan['chat_port'], media_port=plan['media_port'])


def _parser():
    parser = argparse.ArgumentParser(prog='proxy-workbench whatsapp-proxy', description=__doc__, allow_abbrev=False)
    actions = parser.add_subparsers(dest='action', required=True)
    for action in ('plan', 'start', 'status', 'guide', 'stop'):
        cmd = actions.add_parser(action, allow_abbrev=False)
        cmd.add_argument('--host', required=True, help='One assigned private IPv4 address on your own Linux server')
        if action == 'plan':
            cmd.add_argument('--arch', choices=sorted(_PINS), help='Defaults to the local CPU')
        if action == 'start':
            cmd.add_argument('--confirm', required=True, help='Reviewed plan ID')
        if action in ('guide', 'stop'):
            cmd.add_argument('--container', required=True, help='Full container ID from status')
        if action in ('start', 'guide'):
            cmd.add_argument('--output', required=action == 'guide',
                             help='New private .html (setup link and QR) or .txt (link only). '
                                  'On start, wait for health and remove the new container on failure.')
    return parser


def _command(args):
    plan = _plan(args.host, getattr(args, 'arch', None) or _arch())
    if args.action == 'plan':
        return plan
    if sys.platform != 'linux':
        raise Error('linux_docker_required')
    if args.action == 'start':
        if args.confirm != plan['plan_id']:
            raise Error('plan_changed')
        return _start(plan, _guide_target(args.output) if args.output is not None else None)
    if args.action == 'status':
        return _state(plan)
    if not _ID.fullmatch(args.container):
        raise Error('invalid_container')
    current = _state(plan, args.container)
    if args.action == 'stop':
        if current['running']:
            _docker('container', 'stop', '--time', '10', args.container)
        if _state(plan, args.container)['running']:
            raise Error('stop_unconfirmed')
        _docker('container', 'rm', args.container)
        return dict(stopped=True, removed=True)
    if not current['ready']:
        raise Error('not_ready')
    return _write_guide(plan, _guide_target(args.output))


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        report = dict(ok=True, **_command(args))
    except Error as exc:
        report = dict(ok=False, error=str(exc))
    except (KeyError, AttributeError, TypeError, ValueError, OSError):
        report = dict(ok=False, error='invalid_docker_response')
    print(json.dumps(report, separators=(',', ':')))
    return 0 if report['ok'] else 2
