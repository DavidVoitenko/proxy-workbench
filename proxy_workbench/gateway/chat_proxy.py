"""Review, install or remove one messenger proxy on the operator's Linux Docker host."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import re
import socket
import ssl
import sys
import time

from proxy_workbench.base import tls
from proxy_workbench.base.browser_origin import public_ipv4
from proxy_workbench.base.i18n import tr
from proxy_workbench.unblock.sharing.share import qr_matrix, qr_svg


# signalapp/Signal-TLS-Proxy, docker-compose.yml and data/nginx-relay/nginx.conf.
_SIGNAL_REV = 'bd3ab46affee53a4628c2881ccb5fdbb3fb28e95'
_NGINX = 'nginx@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce'
_RELAY_DIGEST = '4265b9dfe45d1c7341c7fb4255fcbf457d1bb71b89332f2a2ef1e788075b0ece'

# MIT License
# Copyright (c) 2018 Philipp Schmieder
# Copyright (c) 2021 Signal
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
_RELAY = """user  nginx;
worker_processes  auto;


events {
    worker_connections  1024;
}

stream {
    map $ssl_preread_server_name $name {
        chat.signal.org                         signal-service;
        storage.signal.org                      storage-service;
        cdn.signal.org                          signal-cdn;
        cdn2.signal.org                         signal-cdn2;
        cdn3.signal.org                         signal-cdn3;
        bts.signal.org                          backup-token-service;
        cdsi.signal.org                         cdsi;
        contentproxy.signal.org                 content-proxy;
        grpc.chat.signal.org                    grpc-chat;
        sfu.voip.signal.org                     sfu;
        svr2.signal.org                         svr2;
        svrb.signal.org                         svrb;
        updates.signal.org                      updates;
        updates2.signal.org                     updates2;
        default                                 deny;
    }

    upstream signal-service {
         server chat.signal.org:443;
    }

    upstream storage-service {
        server storage.signal.org:443;
    }

    upstream signal-cdn {
        server cdn.signal.org:443;
    }

    upstream signal-cdn2 {
        server cdn2.signal.org:443;
    }

    upstream signal-cdn3 {
        server cdn3.signal.org:443;
    }

    upstream backup-token-service {
        server bts.signal.org:443;
    }

    upstream cdsi {
        server cdsi.signal.org:443;
    }

    upstream content-proxy {
        server contentproxy.signal.org:443;
    }

    upstream grpc-chat {
        server grpc.chat.signal.org:443;
    }

    upstream sfu {
        server sfu.voip.signal.org:443;
    }

    upstream svr2 {
        server svr2.signal.org:443;
    }

    upstream svrb {
        server svrb.signal.org:443;
    }

    upstream updates {
        server updates.signal.org:443;
    }

    upstream updates2 {
        server updates2.signal.org:443;
    }

    upstream deny {
        server 127.0.0.1:9;
    }

    server {
        listen                4433;
        proxy_pass            $name;
        ssl_preread           on;
        error_log             /dev/null;
        access_log            off;
     }
}
"""

# Co-locate the two stream listeners. Only the TLS listener faces Docker.
_TERMINATE = """
    server {
        listen 443 ssl;
        ssl_certificate /etc/ssl/fullchain.pem;
        ssl_certificate_key /etc/ssl/privkey.pem;
        ssl_protocols TLSv1.2 TLSv1.3;
        proxy_pass 127.0.0.1:4433;
        access_log off;
        error_log /dev/null;
    }
"""
_LABEL = 'org.proxyworkbench.signal.plan'
_IMAGE_LABEL = 'org.proxyworkbench.signal.image'
_RUN = ('printf "%s" "$1" > /tmp/nginx.conf && exec /usr/sbin/nginx '
        '-c /tmp/nginx.conf -g "daemon off; pid /tmp/nginx.pid;"')
_FILES = ('fullchain.pem', 'privkey.pem')


def _nginx_config():
    relay = _RELAY.replace('listen                4433;', 'listen 127.0.0.1:4433;')
    return relay.replace('stream {', 'stream {' + _TERMINATE)


def _parser():
    parser = argparse.ArgumentParser(
        prog='proxy-workbench chat-proxy', allow_abbrev=False,
        description=tr('Сначала покажет план без подключения к Docker. Для запуска добавьте --confirm.',
                       'Preview without contacting Docker. Add --confirm to start.'))
    services = parser.add_subparsers(dest='service', required=True)
    for service in ('whatsapp', 'signal'):
        cmd = services.add_parser(service, allow_abbrev=False)
        host_help = (
            tr('Частный IPv4 сервера в доверенной сети',
               'Assigned private IPv4 on a trusted network')
            if service == 'whatsapp' else
            tr('Частный или публичный IPv4 сервера',
               'Assigned private or public server IPv4')
        )
        cmd.add_argument('--host', required=True, help=host_help)
        if service == 'signal':
            cmd.add_argument('--domain', required=True, help=tr(
                'Домен с действующим сертификатом в /etc/letsencrypt/live/',
                'Domain with a valid certificate in /etc/letsencrypt/live/'))
        mode = cmd.add_mutually_exclusive_group()
        mode.add_argument('--confirm', metavar='PLAN_ID', nargs='?', const=True, help=tr(
            'Спросить в терминале или принять указанный номер плана',
            'Ask in the terminal or use the supplied plan ID'))
        mode.add_argument('--status', action='store_true', help=tr(
            'Показать состояние и полный номер контейнера', 'Show state and full container ID'))
        mode.add_argument('--stop', metavar='CONTAINER_ID', help=tr(
            'Остановить и удалить только этот контейнер', 'Stop and remove this exact container'))
        cmd.add_argument('--json', action='store_true', help=tr('Ответ в JSON, QR в SVG', 'JSON with QR as SVG'))
    return parser


def _plan(args, wa):
    arch = wa._arch()
    if arch not in wa._PINS:
        raise wa.Error('unsupported_architecture')
    if args.service == 'whatsapp':
        plan = wa._plan(args.host, arch)
        # A manual, local-only approval must never authorize an image pull.
        del plan['plan_id'], plan['name']
        plan['destinations'] = ['g.whatsapp.net', 'whatsapp.net']
    else:
        from proxy_workbench.sites.browser_check import normalize_domain

        try:
            if len(args.domain) > 253 or normalize_domain(args.domain) != args.domain:
                raise ValueError
        except ValueError:
            raise wa.Error('invalid_domain') from None
        try:
            public_ipv4(args.host)
        except ValueError:
            try:
                wa._plan(args.host, arch)
            except wa.Error:
                raise wa.Error('invalid_server_address') from None
        if hashlib.sha256(_RELAY.encode()).hexdigest() != _RELAY_DIGEST:
            raise wa.Error('relay_mismatch')
        plan = dict(host=args.host, domain=args.domain, architecture=arch, image=_NGINX,
                    source_revision=_SIGNAL_REV, relay_sha256=_RELAY_DIGEST,
                    config_sha256=hashlib.sha256(_nginx_config().encode()).hexdigest(),
                    destinations=re.findall(r'server ([a-z0-9.]+\.signal\.org):443;', _RELAY),
                    tls_files_read_only=[f'/etc/letsencrypt/live/{args.domain}/{name}' for name in _FILES],
                    chat_port=443, network='bridge', restart='no', schema=1)
    plan.update(service=args.service, pull=True, print_link_and_qr=True)
    digest = hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return dict(plan, plan_id=digest, name=f'pwb-chat-{args.service}-{digest[:20]}')


def _signal_state(plan, wa, identity=None):
    row = wa._inspect('container', identity or plan['name'])
    config, options, state = row['Config'], row['HostConfig'], row['State']
    ports = {'443/tcp': [dict(HostIp=plan['host'], HostPort='443')]}
    labels = config.get('Labels')
    if labels is None:
        labels = {}
    elif not isinstance(labels, dict):
        raise wa.Error('invalid_docker_response')
    raw_mounts = row.get('Mounts')
    if raw_mounts is None:
        raw_mounts = ()
    mounts = sorted((m['Source'], m['Destination'], m['RW'], m['Type']) for m in raw_mounts
                    if not (m['Type'] == 'tmpfs' and m['Destination'] == '/tmp'))
    expected = [(src, '/etc/ssl/' + name, False, 'bind')
                for src, name in zip(plan['tls_files_read_only'], _FILES)]
    row_id, row_image = row.get('Id'), row.get('Image')
    if (not isinstance(row_id, str) or not wa._ID.fullmatch(row_id)
            or identity is not None and row_id != identity
            or row['Name'] != '/' + plan['name'] or labels.get(_LABEL) != plan['plan_id']
            or not isinstance(row_image, str) or not re.fullmatch(r'sha256:[a-f0-9]{64}', row_image)
            or row_image != labels.get(_IMAGE_LABEL)
            or config['Image'] != plan['image'] or config['Entrypoint'] != ['/bin/sh']
            or config['Cmd'] != ['-ec', _RUN, 'signal', _nginx_config()]
            or options['NetworkMode'] != 'bridge' or options['Privileged'] or options.get('PublishAllPorts')
            or options['RestartPolicy']['Name'] != 'no' or options['PortBindings'] != ports
            or options['ReadonlyRootfs'] is not True or mounts != expected):
        raise wa.Error('container_changed')
    running = state.get('Running') is True and state.get('Status') == 'running'
    if running:
        ports_map = row['NetworkSettings'].get('Ports') or {}
        if {k: v for k, v in ports_map.items() if v} != ports:
            raise wa.Error('bindings_changed')
    return dict(container=row_id, running=running)


def _create_signal(plan, wa):
    image = wa._inspect('image', plan['image'])
    image_id = image.get('Id')
    if (image.get('Os') != 'linux' or image.get('Architecture') != plan['architecture']
            or not isinstance(image_id, str) or not re.fullmatch(r'sha256:[a-f0-9]{64}', image_id)
            or not isinstance(image.get('RepoDigests'), list)
            or not any(prefix + plan['image'] in image['RepoDigests'] for prefix in ('', 'docker.io/library/'))):
        raise wa.Error('image_mismatch')
    mounts = []
    for src, name in zip(plan['tls_files_read_only'], _FILES):
        mounts.extend(['--mount', f'type=bind,src={src},dst=/etc/ssl/{name},readonly'])
    raw = wa._docker('container', 'create', '--pull=never', '--name', plan['name'],
                     '--label', _LABEL + '=' + plan['plan_id'], '--label', _IMAGE_LABEL + '=' + image_id,
                     '--restart=no', '--network=bridge',
                     '--security-opt=no-new-privileges', '--cap-drop=ALL', '--cap-add=SETUID',
                     '--cap-add=SETGID', '--cap-add=NET_BIND_SERVICE', '--log-driver=none',
                     '--read-only', '--tmpfs', '/tmp:rw,noexec,nosuid,nodev,size=1m',
                     '--publish', f"{plan['host']}:443:443/tcp", *mounts, '--entrypoint', '/bin/sh',
                     plan['image'], '-ec', _RUN, 'signal', _nginx_config())
    identity = raw.decode('ascii', 'replace')
    if not wa._ID.fullmatch(identity):
        raise wa.Error('outcome_unknown')
    return identity


def _signal_ready(plan, wa):
    # Connect only to the assigned local IPv4, using the domain solely for TLS.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as local:
            local.settimeout(3)
            local.bind((plan['host'], 0))
            local.connect((plan['host'], 443))
            with tls.default_context().wrap_socket(local, server_hostname=plan['domain']):
                return True
    except ssl.SSLCertVerificationError:
        raise wa.Error('certificate_mismatch') from None
    except OSError:
        return False


def _state(plan, wa, identity=None):
    if plan['service'] == 'whatsapp':
        return wa._state(plan, identity)
    return _signal_state(plan, wa, identity)


@contextmanager
def _start(plan, wa):
    wa._docker('image', 'pull', '--quiet', '--platform', 'linux/' + plan['architecture'], plan['image'])
    signal = plan['service'] == 'signal'
    if signal:
        identity = _create_signal(plan, wa)
    else:
        identity = wa._start(plan)['container']
    try:
        if signal:
            if _signal_state(plan, wa, identity)['running']:
                raise wa.Error('container_changed')
            wa._docker('container', 'start', identity)
        deadline = time.monotonic() + 60
        while True:
            current = _state(plan, wa, identity)
            if not current['running']:
                raise wa.Error('startup_failed')
            ready = _signal_ready(plan, wa) if signal else current['ready']
            if ready:
                break
            if time.monotonic() >= deadline:
                raise wa.Error('not_ready')
            time.sleep(1)
        link = 'https://signal.tube/#' + plan['domain'] if signal else wa._link(plan['host'])
        # A failed handoff must not leave the operator with a running proxy.
        yield dict(container=identity, ready=True, link=link)
    except BaseException:
        try:
            if wa._docker('container', 'rm', '--force', identity) != identity.encode():
                raise wa.Error('cleanup_unconfirmed')
        except wa.Error:
            raise wa.Error('cleanup_unconfirmed') from None
        raise


def _stop(plan, wa, identity):
    if not wa._ID.fullmatch(identity):
        raise wa.Error('invalid_container')
    if _state(plan, wa, identity)['running']:
        wa._docker('container', 'stop', '--time', '10', identity)
    if _state(plan, wa, identity)['running']:
        raise wa.Error('stop_unconfirmed')
    if wa._docker('container', 'rm', identity) != identity.encode():
        raise wa.Error('cleanup_unconfirmed')
    return dict(stopped=True, removed=True)


def _preview(plan, as_json):
    notice = tr(
        'После подтверждения Docker скачает образ и откроет указанные порты. '
        'Прокси доступен каждому, кто видит эти порты. Сервер использует сеть Docker без VPN программы. '
        'Ссылка и QR покажут адрес сервера. Для запуска добавьте --confirm.',
        'After confirmation Docker will pull the image and publish the listed ports. '
        'Anyone who can reach them can use the proxy. The server uses Docker networking without the app VPN. '
        'The link and QR reveal the server address. Add --confirm to start.')
    print(json.dumps(dict(ok=True, preview=True, notice=notice, **plan), ensure_ascii=False,
                     indent=None if as_json else 2))


def _command(args, wa):
    plan = _plan(args, wa)
    if args.confirm is None and not args.status and args.stop is None:
        return _preview(plan, args.json)
    if args.confirm is True:
        if args.json or not sys.stdin.isatty() or not sys.stdout.isatty():
            raise wa.Error('plan_id_required')
    elif args.confirm is not None and args.confirm != plan['plan_id']:
        raise wa.Error('plan_changed')
    if sys.platform != 'linux':
        raise wa.Error('linux_docker_required')
    if args.confirm is True:
        _preview(plan, False)
        if input(tr('Для запуска введите yes: ', 'Type yes to start: ')) != 'yes':
            raise wa.Error('cancelled')
    if args.status:
        report = _state(plan, wa)
    elif args.stop is not None:
        report = _stop(plan, wa, args.stop)
    else:
        from proxy_workbench.unblock.terminal.cli import _picture

        with _start(plan, wa) as report:
            if args.json:
                print(json.dumps(dict(ok=True, **report, qr_svg=qr_svg(report['link']))), flush=True)
            else:
                domain = f' --domain {args.domain}' if args.service == 'signal' else ''
                stop = (f'proxy-workbench chat-proxy {args.service} --host {args.host}{domain} '
                        f"--stop {report['container']}")
                print(stop, report['link'], *_picture(qr_matrix(report['link'])), sep='\n', flush=True)
        return
    print(json.dumps(dict(ok=True, **report)))


def main(argv=None):
    from proxy_workbench.integrations import whatsapp_proxy as wa

    args = _parser().parse_args(argv)
    try:
        _command(args, wa)
        return 0
    except wa.Error as exc:
        error = str(exc)
    except (EOFError, KeyboardInterrupt):
        error = 'cancelled'
    except (KeyError, AttributeError, TypeError, ValueError, RecursionError, OSError):
        error = 'invalid_docker_response'
    print(json.dumps(dict(ok=False, error=error)))
    return 2
