"""Exercise the verified per-user setup on a disposable Windows Actions runner."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path

import package_managers as pm
import package_managers_catalog as catalog

from proxy_workbench.delivery import update_preflight as local


def plan(win):
    """Regenerate every manifest before substituting a loopback-only installer URL."""
    version = pm._strict(win['version'], pm.VERSION_RE, 'version')
    target = win['targets']['winget']
    name = f'{pm.PRODUCT}-{version}-windows-x64-setup.exe'
    facts = pm.installer_facts()
    package_id = pm.DEFAULT_PACKAGE_ID
    publisher, package = package_id.split('.')
    folder = f'manifests/{publisher[0].lower()}/{publisher}/{package}/{version}'
    if (target['artifact'] != name or target['architecture'] != 'x64' or target['app_id'] != facts['app_id']
            or target['package_id'] != package_id or win['manifest_dir'] != folder):
        raise pm.PackageManagerError('Unexpected WinGet x64 setup or identity')
    digest = pm._strict(target['sha256'], pm.SHA256_RE, 'setup SHA-256')
    payload = {exe: pm._strict(target['payload'][exe], pm.SHA256_RE, exe) for exe in (pm.GUI_EXE, pm.CLI_EXE)}
    files = pm.render_winget(version, {'setup': {'name': name, 'sha256': digest}},
                             pm.project_description(target['description']), facts)
    data = {Path(path).name: text.encode() for path, text in files.items()}
    if {f'{folder}/{path}': catalog.sha(raw) for path, raw in data.items()} != win['files']:
        raise pm.PackageManagerError('WinGet manifests differ from the trusted generator')
    # WinGet accepts HTTP(S) URLs and falls back to downloading on a cache
    # miss. Never give install a URL pointing to a release server.
    installer = f'{package_id}.installer.yaml'
    url = pm.release_url(version, name).encode()
    if data[installer].count(url) != 1:
        raise pm.PackageManagerError('Expected exactly one installer URL')
    data[installer] = data[installer].replace(url, f'https://127.0.0.1:1/{name}'.encode())
    evidence = {
        'artifact': name, 'sha256': digest, 'product_code': facts['product_code'],
        'catalog_sha256': catalog.sha(pm.report_bytes(win)),
        'local_installer_manifest_sha256': catalog.sha(data[installer]),
    }
    passed = dict(evidence, status='passed', check='winget install, CLI, Inno uninstall',
                  payload=payload, cli_version=f'{pm.APP_NAME} {version}')
    skipped = dict(evidence, status='not_checked', reason='WinGet LocalManifestFiles disabled')
    return data, passed, skipped


def registration(product_code):
    import winreg

    key = rf'Software\Microsoft\Windows\CurrentVersion\Uninstall\{product_code}'
    try:
        handle = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key)
    except FileNotFoundError:
        return None
    with handle:
        return winreg.QueryValueEx(handle, 'DisplayVersion')[0], Path(winreg.QueryValueEx(handle, 'InstallLocation')[0])


def exercise(root, version, receipt, run):
    app = root / 'app'
    product = receipt['product_code']
    if registration(product) is not None or app.exists():
        raise pm.PackageManagerError('WinGet requires a clean runner')
    run('winget.exe', 'install', '--manifest', str(root / 'manifests'), '--scope', 'user',
        '--silent', '--disable-interactivity', '--skip-dependencies', '--location', str(app),
        '--custom', '/NOICONS /MERGETASKS=!addtopath,!desktopicon')
    if registration(product) != (version, app):
        raise pm.PackageManagerError('Unexpected per-user WinGet installation')
    local._require_release_dir(app)
    uninstaller = app / 'unins000.exe'
    local._stamp(uninstaller)
    # Inno runs the installed GUI with --quit during removal. Check both
    # executables before running either, even indirectly.
    for name in receipt['payload']:
        local._stamp(app / name)
    pm.confirm_unchanged(app, receipt['payload'])
    try:
        if run(app / pm.CLI_EXE, '--version').splitlines() != [receipt['cli_version'].encode()]:
            raise pm.PackageManagerError('Unexpected installed CLI version')
    finally:
        # Even with --manifest, winget uninstall opens the configured sources.
        # Invoke only this fresh install's local Inno uninstaller.
        run(uninstaller, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART')
        if registration(product) is not None or app.exists():
            raise pm.PackageManagerError('WinGet installation was not fully removed')


def check(win, plan_data, run_tool):
    data, passed, skipped = plan_data
    if os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted' or os.environ.get('RUNNER_OS') != 'Windows':
        raise pm.PackageManagerError('WinGet install requires a hosted Windows runner')
    source = Path(os.environ['WINGET_INPUT'])
    local._require_release_dir(source)
    if [p.name for p in source.iterdir()] != [passed['artifact']]:
        raise pm.PackageManagerError('Expected only the verified WinGet setup')
    setup = source / passed['artifact']
    version = win['version']
    with tempfile.TemporaryDirectory(dir=os.environ['RUNNER_TEMP']) as temp:
        root = Path(temp).resolve()
        # WinGet checks this file against InstallerSha256 before downloading.
        cache = root / 'WinGet' / f'{pm.DEFAULT_PACKAGE_ID}.{version}' / setup.name
        cache.parent.mkdir(parents=True)
        with local._checked_open(setup, local._stamp(setup)) as stream, cache.open('xb') as out:
            shutil.copyfileobj(stream, out)
        local._artifact_digest(cache, local._stamp(cache), passed['sha256'])
        pm.write_bytes(root / 'manifests', data)
        # Keep the actual runner profile for App Installer and HKCU. Do not
        # forward command files, tokens, inherited PATH or proxy variables.
        env = {key: os.environ[key] for key in ('SystemRoot', 'ProgramFiles', 'ComSpec', 'PATHEXT',
                                                'USERPROFILE', 'LOCALAPPDATA', 'APPDATA')}
        env.update(PATH=str(Path(env['SystemRoot']) / 'System32'), TEMP=str(root), TMP=str(root),
                   PROXY_WORKBENCH_DATA=str(root / 'data'))

        def run(exe, *args):
            return run_tool(exe, *args, cwd=root, env=env)

        raw = run('winget.exe', 'settings', 'export', '--disable-interactivity')
        settings = json.loads(raw, object_pairs_hook=local._unique)
        admin = settings.get('adminSettings') if isinstance(settings, dict) else None
        enabled = admin.get('LocalManifestFiles') if isinstance(admin, dict) else None
        if enabled is False:
            print('::warning::WinGet install not checked. LocalManifestFiles is disabled on this runner.')
            return skipped
        if enabled is not True:
            raise pm.PackageManagerError('Unknown WinGet LocalManifestFiles setting')
        exercise(root, version, passed, run)
        return passed
