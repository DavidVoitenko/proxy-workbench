"""Run the native application-route checks with the pinned core on a disposable GitHub machine.

Windows runs the two opt-in test classes that need a real process table and the
real Mihomo. macOS runs `app-routes check-mac` on the exact release under test.
Neither changes a system route, and both stay on loopback after the download.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))

from split_tun import ROOT, CheckFailed, disposable, finish, prepare_core, require, run_tests

CORE_DATA = 'PROXY_WORKBENCH_TEST_WINDOWS_CORE_DATA'
WINDOWS_TESTS = ('tests.vpn.test_winapp210.NativeWindowsRoute', 'tests.vpn.windows.test_winroute157.NativeWindowsLaunch')
MACOS_RELEASE = '26'


def windows(data, version):
    """PROCESS-NAME with real owners, then one HTTPS child through the approved exit."""
    require(CORE_DATA not in os.environ, 'environment_already_set')
    # The skip conditions read this variable when the test modules are imported.
    os.environ[CORE_DATA] = str(data)
    try:
        count = run_tests(WINDOWS_TESTS)
    finally:
        del os.environ[CORE_DATA]
    return dict(ok=True, platform='windows', version=version, tests=count, process_name=True, launcher=True)


def mac_verdict(code, output, version):
    """Accept only a complete report. A refused PROCESS-NAME rule is a result, not an error."""
    try:
        report = json.loads(output)
        native, launcher = report['native'], report['run_mac']
        supported = native['supported']
        rows = [(row['allowed'], row['blocked'], row['direct_requests'], row['exit_requests'])
                for row in native['checks']]
        runs = [(row['allowed'], row['exit_requests'], row['direct_requests'],
                 sorted(map(str, row['results'].values()))) for row in launcher['checks']]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise CheckFailed('mac_report_incomplete', str(output)[-600:]) from None
    require(report.get('version') == version, 'wrong_core_version')
    require([row[:3] for row in rows] == [('curl', 'nc', 0), ('nc', 'curl', 0)], 'mac_native_checks_missing')
    require(launcher['supported'] is True and runs == [
        ('curl', 1, 0, ['200', 'app_blocked']), ('nc', 1, 0, ['200', 'app_blocked'])], 'mac_launcher_failed')
    require(type(supported) is bool and report['ok'] is supported and code == (0 if supported else 1)
            and (supported or report.get('code') == 'macos_process_not_found'), 'mac_verdict_inconsistent')
    # The exit must have been used exactly as often as the rule matched the approved program.
    matched = sum(row['results'][row['allowed']] == dict(rule='PROCESS-NAME', status=200)
                  for row in native['checks'])
    require(sum(row[3] for row in rows) == matched and (matched == 2 or not supported), 'mac_exit_mismatch')
    return dict(process_name=supported, launcher=True, recommended=report['recommended'])


def macos(data, version, release):
    found = platform.mac_ver()[0]
    require(found.partition('.')[0] == release, 'wrong_macos_release', found)
    done = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'app-routes', 'check-mac',
                           '--data', str(data)], cwd=ROOT, capture_output=True, text=True, timeout=240)
    print(done.stdout + done.stderr[-2000:], file=sys.stderr)
    verdict = mac_verdict(done.returncode, done.stdout, version)
    if not verdict['process_name']:
        print(f'::warning::PROCESS-NAME does not identify the program on macOS {found}. '
              'The run-mac launcher works and stays the recommendation.', file=sys.stderr)
    return dict(ok=True, platform='macos', release=found, version=version, **verdict)


def run(archive=None, release=MACOS_RELEASE):
    disposable(('darwin', 'win32'))
    with tempfile.TemporaryDirectory(prefix='pwb-apps-') as work:
        data, (_, _, version) = prepare_core(work, archive)
        return windows(data, version) if sys.platform == 'win32' else macos(data, version, release)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--archive', type=Path, help='pinned Mihomo archive instead of the GitHub download')
    parser.add_argument('--macos', default=MACOS_RELEASE, metavar='MAJOR', help='required macOS release')
    args = parser.parse_args(argv)
    return finish('Application routes', lambda: run(args.archive, args.macos))


if __name__ == '__main__':
    raise SystemExit(main())
