"""One private Compose project for the real Firecrawl or Crawl4AI HTTP API."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import secrets
import subprocess
import tempfile

from .change_monitor import MonitorError, _Parser
from .change_monitor_compose import _docker


# Manifest digests identify the public distribution. Only the exact local
# image IDs (config hashes) are accepted for execution. Never pull on demand.
_PINS = {
  "api": {
    "amd64": {
      "image": "sha256:3a43e7ed99e5203aa3ddf0289eefb228eb94fdb94f346e6a4b2d946ccbe87065",
      "ref": "ghcr.io/firecrawl/firecrawl@sha256:5f798e3a281a0e0956fa7cab13b2132135586a9efbd445a987bc93b000f35ca6"
    },
    "arm64": {
      "image": "sha256:14bcb1cd8dd80316c38732634fde87255e70144e76a7f626b21bc512162e3d41",
      "ref": "ghcr.io/firecrawl/firecrawl@sha256:d9a6e2e788e1dbce7d679fa0ebffcbf6db881875bc4b97141d9ee7a84c2f31c8"
    }
  },
  "browser": {
    "amd64": {
      "image": "sha256:fb85b3fd6da1eeb89a8ab5a82d1afd03df7eb7857c0a6c2d17511e5316f6940f",
      "ref": "ghcr.io/firecrawl/playwright-service@sha256:b862474848d057db0c28d049576f0906706d16cac1ae390fa60ce49ee3e69c0e"
    },
    "arm64": {
      "image": "sha256:369db8d7fb973fde9cf529d7dc94db1fe072e5a44ad47c3f50e86570c4812ec5",
      "ref": "ghcr.io/firecrawl/playwright-service@sha256:2e41c0820636d8cb76917efddb4232f8fbff29c572967db73c2a1fd89e5bb884"
    }
  },
  "postgres": {
    "amd64": {
      "image": "sha256:f510a8deb5716d5ee4e9453090d4a3232775d7d1e7da16f4a70b17a101773334",
      "ref": "ghcr.io/firecrawl/nuq-postgres@sha256:49ec6829172d8ec2c63140815d04a56a7e75fe87637d72375221845c03c07ddb"
    },
    "arm64": {
      "image": "sha256:94ecef83fcf2f3b95209bd5eb48da2967b54f1c13a0f24b0c92dc754dcef6145",
      "ref": "ghcr.io/firecrawl/nuq-postgres@sha256:62ffff2e0a94e4419c08283fcc159fe239b26b7f589ba896093ce777323f4f81"
    }
  },
  "redis": {
    "amd64": {
      "image": "sha256:0b68d5fc1c2e9a1dcea0d03f96ee079e5fc6ba1fe3b4e10cd3b8ce52e044d629",
      "ref": "docker.io/library/redis@sha256:784c64a831a6005c2f37c2a3442beb9713360aa91f4c8c89e85af2a0e8428c1d"
    },
    "arm64": {
      "image": "sha256:31809a2a9162194b8e5874aef3551d0275fd9808669bed2106e3c1bccaf1ea92",
      "ref": "docker.io/library/redis@sha256:7477cffdefe5e4f27fc5ed5856e1a67c0e8748c31b0913c91d5012184c7acbb6"
    }
  },
  "rabbit": {
    "amd64": {
      "image": "sha256:de912cbbf07f938bb8aaa5682464a73a00c6a996efdf0880423aeb4eae006c34",
      "ref": "docker.io/library/rabbitmq@sha256:9cfb7e92ae7d296aec4d1ae799e431209f7ed57d55f9c929d95667d0ccf1c920"
    },
    "arm64": {
      "image": "sha256:f2edea6e7a01ca2e4c04f3dd0263d8c521686ef2467f587005747384ae49f2a9",
      "ref": "docker.io/library/rabbitmq@sha256:8689ddfceca1ff1ecfeaa6619cb9cfc73570cf5fa022d3d904cdb065da1f925d"
    }
  },
  "crawl4ai": {
    "amd64": {
      "image": "sha256:c6b51ccc94fa9e963171ccf34aa77c04ec6d54e64fd1184bba666fd354d155bc",
      "ref": "docker.io/unclecode/crawl4ai@sha256:cd34f3a5bcea2145aea1c287a75fa42f00560c137c98eb6ff546a7ed24ce0530"
    },
    "arm64": {
      "image": "sha256:a58997ce6c5c393e12570049f835122c2db7461b75fa52d0ca99f0abd879b809",
      "ref": "docker.io/unclecode/crawl4ai@sha256:d400a92318a8ea9740ca2e86e5ca7734cc98b3033ddde3f8efa18df6c95c36ef"
    }
  }
}
_FIRE = ('api', 'browser', 'postgres', 'rabbit', 'redis')
_CHECK = b'<html><body><h1>WorkbenchSample</h1><p>Known local document</p></body></html>'

# No page URL, browser cookie, Workbench secret or proxy password crosses
# this boundary. Both adapters run in the respective server's container.
_FIRE_REQUEST = r"""
const crypto = require('node:crypto'), fs = require('node:fs');
(async () => {
  const input = fs.readFileSync(0);
  const form = new FormData();
  form.append('file', new Blob([input], {type:'text/html'}), 'page.html');
  form.append('options', JSON.stringify({formats:['markdown'], onlyMainContent:false}));
  const r = await fetch('http://127.0.0.1:3002/v2/parse', {
    method:'POST', redirect:'error', body:form, signal:AbortSignal.timeout(45000)
  });
  if (r.status !== 200) throw Error();
  const result = await r.json();
  const md = result.data?.markdown;
  if (result.success !== true || typeof md !== 'string' || !md.trim() || md.length > 1048576 ||
      (process.argv[1] === 'probe' && !md.includes('WorkbenchSample'))) throw Error();
  console.log(crypto.createHash('sha256').update(md).digest('hex'));
})().catch(() => {process.exitCode = 1});
"""

_CRAWL_REQUEST = r"""
import hashlib, http.client, json, os, sys
html = sys.stdin.buffer.read().decode('utf-8-sig')
conn = http.client.HTTPConnection('127.0.0.1', 11235, timeout=45)
try:
    payload = json.dumps({'url': 'raw:' + html, 'f': 'raw'}).encode()
    conn.request('POST', '/md', payload, {'Content-Type': 'application/json',
        'Authorization': 'Bearer ' + os.environ['CRAWL4AI_API_TOKEN']})
    response = conn.getresponse()
    if response.status != 200: raise ValueError()
    raw = response.read(4194305)
    if len(raw) > 4194304: raise ValueError()
    result = json.loads(raw)
    md = result.get('markdown')
    if (result.get('success') is not True or not isinstance(md, str) or not md.strip()
            or len(md) > 1048576 or (sys.argv[1] == 'probe' and 'WorkbenchSample' not in md)):
        raise ValueError()
    print(hashlib.sha256(md.encode()).hexdigest())
finally:
    conn.close()
"""


def _arch():
    arch = {'aarch64': 'arm64', 'arm64': 'arm64', 'x86_64': 'amd64', 'amd64': 'amd64'}.get(platform.machine())
    if not arch:
        raise MonitorError('unsupported_architecture')
    return arch


def images(engine, arch):
    if engine not in ('firecrawl', 'crawl4ai') or arch not in ('amd64', 'arm64'):
        raise MonitorError('invalid_arguments')
    names = _FIRE if engine == 'firecrawl' else ('crawl4ai',)
    return {name: _PINS[name][arch] for name in names}


def _parser():
    parser = _Parser(prog='proxy-workbench change-monitor server-images', description=__doc__, allow_abbrev=False)
    parser.add_argument('engine', choices=('crawl4ai', 'firecrawl'))
    parser.add_argument('--arch', choices=('amd64', 'arm64'), required=True)
    return parser


def manifest(argv):
    args = _parser().parse_args(argv)
    print(json.dumps(images(args.engine, args.arch), sort_keys=True))
    return 0


def binding(engine):
    script = _FIRE_REQUEST if engine == 'firecrawl' else _CRAWL_REQUEST
    raw = json.dumps([engine, images(engine, _arch()), script], sort_keys=True).encode()
    return ['compose-server-v1', hashlib.sha256(raw).hexdigest()]


def _service(pin, *, join=False, memory='1g', **fields):
    network = 'service:redis' if join else 'none'
    return dict(image=pin['image'], network_mode=network, pull_policy='never',
                security_opt=['no-new-privileges:true'], logging={'driver': 'none'},
                restart='no', pids_limit=512, mem_limit=memory, **fields)


def _probe(*args):
    return {'test': ['CMD', *args], 'interval': '2s', 'timeout': '4s', 'retries': 28}


def _port_ready(port):
    return _probe('node', '-e', "require('net').connect(" + str(port) +
                  ",'127.0.0.1').on('connect',()=>process.exit(0)).on('error',()=>process.exit(1))")


def _spec(engine, pins):
    if engine == 'crawl4ai':
        api = _service(pins['crawl4ai'], memory='4g', cap_drop=['ALL'], shm_size='512m',
                       environment={'CRAWL4AI_API_TOKEN': secrets.token_hex(32), 'CRAWL4AI_ALLOW_DEEP_CRAWL': 'false'},
                       healthcheck=_probe('python', '-c', "import socket; socket.create_connection(('127.0.0.1',11235),2).close()"))
        return {'services': {'api': api}}
    # All five services share one network namespace with only loopback.
    # No published ports, external networks, bind mounts or inherited env.
    postgres = dict(POSTGRES_PASSWORD=secrets.token_hex(32), POSTGRES_HOST='127.0.0.1',
                    POSTGRES_USER='postgres', POSTGRES_DB='postgres')
    options = dict(postgres, HOST='127.0.0.1', PORT='3002', WORKER_PORT='3005',
                   USE_DB_AUTHENTICATION='false', DISABLE_TELEMETRY='true', DISABLE_WEBHOOK_DELIVERY='true',
                   REDIS_URL='redis://127.0.0.1:6379', REDIS_RATE_LIMIT_URL='redis://127.0.0.1:6379',
                   NUQ_RABBITMQ_URL='amqp://guest:guest@127.0.0.1:5672', NUM_WORKERS_PER_QUEUE='1',
                   CRAWL_CONCURRENT_REQUESTS='1', MAX_CONCURRENT_JOBS='1', NUQ_WORKER_COUNT='1',
                   PLAYWRIGHT_MICROSERVICE_URL='http://127.0.0.1:3015/scrape', LOGGING_LEVEL='warn',
                   ENV='local', NUQ_BACKEND='pg')
    return {'services': {
        'redis': _service(pins['redis'], command=['redis-server', '--bind', '127.0.0.1'],
                          healthcheck=_probe('redis-cli', 'ping')),
        'db': _service(pins['postgres'], join=True, environment=postgres,
                       healthcheck=_probe('pg_isready', '-h', '127.0.0.1', '-U', 'postgres')),
        'mq': _service(pins['rabbit'], join=True,
                       environment={'RABBITMQ_NODENAME': 'rabbit@localhost',
                                    'RABBITMQ_SERVER_ADDITIONAL_ERL_ARGS': '+S 2:2'},
                       healthcheck=_probe('rabbitmq-diagnostics', '-q', 'check_port_connectivity')),
        'browser': _service(pins['browser'], join=True, command=['node', 'dist/api.js'],
                            environment={'PORT': '3015', 'MAX_CONCURRENT_PAGES': '1'},
                            healthcheck=_port_ready(3015)),
        'api': _service(pins['api'], join=True, memory='4g',
                        command=['node', 'dist/src/harness.js', '--start-docker'], environment=options,
                        depends_on={key: {'condition': 'service_healthy'} for key in ('redis', 'db', 'mq', 'browser')},
                        healthcheck=_port_ready(3002))
    }}


@contextmanager
def worker(engine):
    """Stop the complete isolated stack before returning a result to the user."""
    pins = images(engine, _arch())
    docker = _docker()
    project = 'pwb-api-' + secrets.token_hex(12)
    with tempfile.TemporaryDirectory(prefix='pwb-api-') as name:
        root = Path(name)
        plan = root / 'compose.json'
        env = dict(PATH='/usr/bin:/bin:/usr/local/bin', HOME=name, DOCKER_CONFIG=name,
                   COMPOSE_DISABLE_ENV_FILE='1', DOCKER_CLI_HINTS='false')
        base = [docker, '--host', 'unix:///var/run/docker.sock']
        compose = ['compose', '--ansi', 'never', '--project-name', project,
                   '--project-directory', name, '--file', str(plan)]

        def invoke(*args, body=b'', timeout=15):
            try:
                return subprocess.run([*base, *args], cwd=root, env=env, input=body,
                                      timeout=timeout, capture_output=True, check=True).stdout
            except (OSError, subprocess.SubprocessError):
                raise MonitorError('compose_server_unavailable') from None

        def convert(body, *, probe=False):
            args = ['node', '-e', _FIRE_REQUEST] if engine == 'firecrawl' else ['python', '-I', '-c', _CRAWL_REQUEST]
            out = invoke(*compose, 'exec', '-T', 'api', *args, 'probe' if probe else 'page', body=body, timeout=60)
            if not re.fullmatch(rb'[0-9a-f]{64}\n', out):
                raise MonitorError('invalid_worker_result')
            return out[:-1].decode('ascii')

        for pin in pins.values():
            if invoke('image', 'inspect', '--format', '{{.Id}}', pin['image']) != (pin['image'] + '\n').encode():
                raise MonitorError('compose_image_mismatch')
        try:
            with plan.open('x', encoding='ascii') as stream:
                os.fchmod(stream.fileno(), 0o600)
                json.dump(_spec(engine, pins), stream)
        except OSError:
            raise MonitorError('compose_server_unavailable') from None
        invoke(*compose, 'config', '--quiet')
        try:
            invoke(*compose, 'up', '--detach', '--pull', 'never', '--no-build', '--wait',
                   '--wait-timeout', '90', timeout=115)
            convert(_CHECK, probe=True)
            yield convert
        finally:
            try:
                invoke(*compose, 'down', '--volumes', '--timeout', '3', timeout=45)
            except MonitorError:
                raise MonitorError('compose_server_cleanup_failed') from None
