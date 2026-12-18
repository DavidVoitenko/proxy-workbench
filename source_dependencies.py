"""Check and repair the source launchers' local environment, without importing the app."""
from fnmatch import fnmatchcase
import hashlib
from importlib import import_module, metadata
import json
from pathlib import Path
import re
import subprocess
import sys


REQUIREMENTS = Path('requirements.txt')
READY = Path('.venv/.dependencies-ready')
REQUIRED_APIS = {'cryptography': 'AESGCM', 'keyring': 'get_password',
                 'socksio': 'SOCKS5Connection', 'httpx': 'AsyncClient'}


def read_pins(raw):
    pins = {}
    for number, line in enumerate(raw.decode('utf-8-sig').splitlines(), 1):
        line = line.partition('#')[0].strip()
        if line:
            if not re.fullmatch(r'[a-z0-9_]+(?:\[socks\])?==[0-9.]+', line):
                sys.exit(f'Expected an exact package version in {REQUIREMENTS} on line {number}')
            name, version = line.split('==')
            pins[name] = version
    return pins


def check(pins):
    # httpx 0.29's socks extra requires socksio==1.*.
    if 'httpx[socks]' in pins:
        pins['socksio'] = '1.*'
    problems = []
    for package, version in pins.items():
        name = package.partition('[')[0]
        try:
            installed = metadata.version(name)
        except metadata.PackageNotFoundError:
            installed = None
        if not installed or not fnmatchcase(installed, version):
            print(f'Need {package}=={version}, found {installed or "no package"}', file=sys.stderr)
            problems.append(f'{package}=={version}')
            continue
        try:
            module = import_module(name)
            if not module.__file__ or getattr(module, '__version__', installed) != installed:
                raise ImportError('module and distribution differ')
            # A package can retain its version even if a required API or
            # native extension disappeared. Inspect the entries without calling them.
            if name == 'cryptography':
                module = import_module('cryptography.hazmat.primitives.ciphers.aead')
            required = REQUIRED_APIS.get(name)
            if required and not callable(getattr(module, required, None)):
                raise ImportError(f'missing {required}')
        except Exception as error:
            print(f'Cannot load {name}: {error}', file=sys.stderr)
            problems.append(f'{name}=={installed}')
    return problems


def probe(pins):
    # Exit the importing interpreter before pip replaces files (including Windows DLLs).
    output = subprocess.check_output([sys.executable, '-I', __file__, json.dumps(pins)])
    return json.loads(output)


def main():
    if sys.prefix == sys.base_prefix or not Path(sys.prefix).samefile('.venv'):
        sys.exit('Expected the project .venv. Move the broken environment aside and restart.')
    try:
        raw = REQUIREMENTS.read_bytes()
        pins = read_pins(raw)
        problems = probe(pins)
        if problems:
            READY.unlink(missing_ok=True)
            pip = [sys.executable, '-I', '-m', 'pip', 'install', '--disable-pip-version-check']
            subprocess.run([*pip, *problems], stdout=sys.stderr, check=True)
            # pip can report "already satisfied" for intact metadata with missing files.
            remaining = probe(pins)
            if remaining:
                subprocess.run([*pip, '--no-deps', '--force-reinstall', *remaining],
                               stdout=sys.stderr, check=True)
                if probe(pins):
                    sys.exit('Packages still fail to load after installation.')
        digest = (hashlib.sha256(raw).hexdigest() + '\n').encode()
        if READY.is_symlink() or not READY.exists() or READY.read_bytes() != digest:
            READY.unlink(missing_ok=True)
            with READY.open('xb') as marker:
                marker.write(digest)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f'Cannot prepare .venv: {error}')


if __name__ == '__main__':
    print(json.dumps(check(json.loads(sys.argv[1]))))
