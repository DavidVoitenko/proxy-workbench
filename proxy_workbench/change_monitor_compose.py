"""One disposable local Compose worker. Only verified markup crosses its stdin."""
from __future__ import annotations

from contextlib import contextmanager, suppress
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile

from .change_monitor import MonitorError


def _docker():
    for path in (Path('/usr/bin/docker'), Path('/usr/local/bin/docker')):
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    raise MonitorError('compose_unavailable')


def _spec(engine, image_id):
    return {'services': {engine: {
        'image': image_id, 'pull_policy': 'never', 'network_mode': 'none',
        'read_only': True, 'user': '65534:65534', 'cap_drop': ['ALL'],
        'security_opt': ['no-new-privileges=true'], 'restart': 'no',
        'logging': {'driver': 'none'}, 'pids_limit': 64, 'mem_limit': '768m',
        'tmpfs': ['/tmp:rw,noexec,nosuid,nodev,size=64m'],
        'environment': {'HOME': '/tmp', 'OPENBLAS_NUM_THREADS': '1'},
        'entrypoint': ['/worker'] if engine == 'firecrawl' else ['python', '-I', '-B', '/worker.py'],
        'command': [],
    }}}


@contextmanager
def worker(engine, tag, image_id, *, monitor_dir=None):
    """Validate the selected local image before any page is requested."""
    if (engine not in ('firecrawl', 'crawl4ai', 'changedetection')
            or (engine == 'changedetection') != (monitor_dir is not None) or type(image_id) is not str
            or not re.fullmatch('sha256:[0-9a-f]{64}', image_id)):
        raise MonitorError('invalid_compose_image')
    docker = _docker()
    with tempfile.TemporaryDirectory(prefix='pwb-convert-') as name:
        root = Path(name)
        # No inherited DOCKER_HOST, user plugins, credentials, proxy settings,
        # Compose overrides or .env from the calling application.
        env = dict(PATH='/usr/bin:/bin:/usr/local/bin', HOME=name, DOCKER_CONFIG=name,
                   COMPOSE_DISABLE_ENV_FILE='1', DOCKER_CLI_HINTS='false')
        base = [docker, '--host', 'unix:///var/run/docker.sock']
        project = 'pwb-monitor-' + secrets.token_hex(12)
        plan = root / 'compose.json'
        compose = ['compose', '--ansi', 'never', '--project-name', project,
                   '--project-directory', name, '--file', str(plan)]

        def invoke(*args, body=b'', timeout=12):
            try:
                return subprocess.run([*base, *args], cwd=root, env=env, input=body, timeout=timeout,
                                      capture_output=True, check=True).stdout
            except (OSError, subprocess.SubprocessError):
                raise MonitorError('compose_unavailable') from None

        def convert(body):
            instance = project + '-' + secrets.token_hex(6)
            try:
                result = invoke(*compose, 'run', '--rm', '--no-deps', '--pull', 'never', '-T',
                                '-i', '--name', instance, engine, body=body, timeout=60)
            except BaseException:
                # A timed-out CLI can leave the worker running. Remove only
                # this invocation's container after checking the project label.
                with suppress(MonitorError):
                    actual = invoke('container', 'inspect', '--format',
                                    '{{.Id}} {{index .Config.Labels "com.docker.compose.project"}}',
                                    instance, timeout=4)
                    if re.fullmatch(rb'[a-f0-9]{64} ' + project.encode('ascii') + rb'\n', actual):
                        invoke('container', 'rm', '--force', actual[:64].decode('ascii'), timeout=6)
                raise
            if not re.fullmatch(rb'[a-f0-9]{64}\n', result):
                raise MonitorError('invalid_worker_result')
            return result[:-1].decode('ascii')

        try:
            spec = _spec(engine, image_id)
            if monitor_dir is not None:
                # The paused client's datastore is the only writable host mount.
                script = Path(__file__).with_name('change_monitor_snapshot.py').read_text(encoding='utf-8')
                service = spec['services'][engine]
                service['environment']['ENABLE_NO_PROXY_OPTION'] = 'false'
                service.update(user=f'{os.geteuid()}:{os.getegid()}', entrypoint=['python', '-B', '-c', script],
                               volumes=[dict(type='bind', source=str(monitor_dir / name), target=target,
                                             read_only=readonly, bind=dict(create_host_path=False))
                                        for name, target, readonly in (
                                            ('datastore', '/datastore', False),
                                            ('proxies.json', '/datastore/proxies.json', True))])
            plan.write_text(json.dumps(spec).replace('$', '$$'), encoding='ascii')
            actual = invoke('image', 'inspect', '--format', '{{.Id}}{{if .Config.Volumes}} volumes{{end}}', tag)
            if actual != (image_id + '\n').encode('ascii'):
                raise MonitorError('compose_image_mismatch')
            invoke(*compose, 'config', '--quiet')
        except OSError:
            raise MonitorError('compose_unavailable') from None
        yield convert
