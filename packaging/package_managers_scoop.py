"""Run the pinned Scoop release in a disposable Windows Actions environment."""
from __future__ import annotations

import io
import os
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import package_managers as pm
import package_managers_catalog as catalog

from proxy_workbench.delivery import release_proof
from proxy_workbench.delivery import update_preflight as local

# ScoopInstaller/Scoop v0.6.0. Review cache_path, shortcuts, registry and
# downloader hooks in package_managers_scoop.ps1 before changing these pins.
COMMIT = 'e6aa3b366bdee8ed138c1e0f7b85192ebdd35d0f'
ARCHIVE = 'fa96b15950f3726d2c9a35493e192eefe56d2eddba718e8121c32f7a19257a0a'
MANIFEST = 'tap-and-bucket/scoop-bucket/bucket/proxy-workbench.json'


def plan(win, tap, expected):
    """Only our regenerated, script-free local bucket is eligible to install."""
    version = pm._strict(win['version'], pm.VERSION_RE, 'version')
    project = pm.project_description(win['targets']['winget']['description'])
    target = tap['targets']['scoop']
    name = f'{pm.PRODUCT}-{version}-windows-x64-portable.zip'
    if target['artifact'] != name:
        raise pm.PackageManagerError('Unexpected Scoop artifact')
    digest = pm._strict(target['sha256'], pm.SHA256_RE, 'portable SHA-256')
    files = pm.render_scoop(version, dict(name=name, sha256=digest), project)
    manifest = files['scoop/proxy-workbench.json'].encode()
    if catalog.sha(manifest) != expected[MANIFEST]:
        raise pm.PackageManagerError('Scoop manifest differs from the trusted generator')
    receipt = dict(status='passed', check='Test-Json, scoop install, shortcut, CLI, scoop uninstall',
                   scoop_commit=COMMIT, scoop_archive_sha256=ARCHIVE, artifact=name, sha256=digest,
                   manifest_sha256=expected[MANIFEST], cli_version=f'{pm.APP_NAME} {version}')
    return manifest, receipt


def unpack_tool(root, archive_path=None):
    if archive_path is None:
        url = f'https://codeload.github.com/ScoopInstaller/Scoop/zip/{COMMIT}'
        with urllib.request.urlopen(url, timeout=60) as response:
            raw = response.read(4 << 20)
    else:
        release_proof.check_folder(archive_path.parent)
        with local._checked_open(archive_path, release_proof.file_stamp(archive_path)) as stream:
            raw = stream.read((4 << 20) + 1)
    if catalog.sha(raw) != ARCHIVE:
        raise pm.PackageManagerError('Unexpected Scoop archive SHA-256')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        archive.extractall(root)
    apps = root / 'scoop/apps/scoop'
    apps.mkdir(parents=True)
    (root / f'Scoop-{COMMIT}').rename(apps / 'current')


def check(manifest, receipt, *, archive_path=None):
    if os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted' or os.environ.get('RUNNER_OS') != 'Windows':
        raise pm.PackageManagerError('Scoop test requires a hosted Windows runner')
    source = Path(os.environ['SCOOP_INPUT'])
    local._require_release_dir(source)
    if [p.name for p in source.iterdir()] != [receipt['artifact']]:
        raise pm.PackageManagerError('Expected only the verified Scoop portable ZIP')
    path = source / receipt['artifact']
    pwsh = Path(os.environ['ProgramFiles']).resolve(strict=True) / 'PowerShell/7/pwsh.exe'
    with tempfile.TemporaryDirectory(dir=os.environ['RUNNER_TEMP']) as temp:
        root = Path(temp).resolve()
        with local._checked_open(path, local._stamp(path)) as stream, (root / 'input.zip').open('xb') as out:
            shutil.copyfileobj(stream, out)
        pm.confirm_unchanged(root, {'input.zip': receipt['sha256']})
        unpack_tool(root, archive_path)
        bucket = root / 'scoop/buckets/review/bucket'
        bucket.mkdir(parents=True)
        (bucket / 'proxy-workbench.json').write_bytes(manifest)
        for folder in ('cache', 'scoop/shims', 'menu', 'profile', 'tmp', 'roaming', 'local'):
            (root / folder).mkdir()
        # Do not expose GitHub command files, tokens, inherited buckets or profiles.
        env = {key: os.environ[key] for key in ('SystemRoot', 'ProgramFiles', 'ComSpec', 'PATHEXT')}
        env.update(PATH=f"{pwsh.parent};{env['SystemRoot']}\\System32", TEMP=str(root / 'tmp'), TMP=str(root / 'tmp'),
                   HOME=str(root / 'profile'), USERPROFILE=str(root / 'profile'), APPDATA=str(root / 'roaming'),
                   LOCALAPPDATA=str(root / 'local'), PROXY_WORKBENCH_DATA=str(root / 'data'),
                   XDG_CONFIG_HOME=str(root / 'config'), SCOOP=str(root / 'scoop'),
                   SCOOP_GLOBAL=str(root / 'global'), SCOOP_CACHE=str(root / 'cache'))
        script = Path(__file__).with_suffix('.ps1').resolve()
        try:
            result = subprocess.run([pwsh, '-NoProfile', '-NonInteractive', '-File', script],
                                    cwd=root, env=env, input=b'', capture_output=True, timeout=180, check=False)
        except subprocess.TimeoutExpired as error:
            raise pm.PackageManagerError('Scoop validation timed out') from error
        final = 'Scoop removed: ' + receipt['cli_version']
        if result.returncode or result.stdout.splitlines()[-1:] != [final.encode()]:
            message = (result.stderr or result.stdout)[-1024:].decode(errors='replace')
            raise pm.PackageManagerError(f'Scoop validation failed ({result.returncode}): {message!r}')
