"""Offline checks for the Windows acceptance harness and Help status changes."""
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'packaging/verify_tray_windows.py'
verify = runpy.run_path(str(SCRIPT))


class WindowsProbe(unittest.TestCase):
    def test_profile_and_login_command_stay_in_the_worker(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.dict(os.environ, {'PROXY_WORKBENCH_GATEWAY_HOST': '0.0.0.0',
                                     'PROXY_WORKBENCH_PLATFORM_TRAY': '1',
                                     'PYSTRAY_BACKEND': 'dummy'}):
            env = verify['profile'](home)
        for key in ('HOME', 'USERPROFILE', 'LOCALAPPDATA', 'APPDATA', 'TEMP', 'TMP'):
            self.assertTrue(Path(env[key]).is_relative_to(home))
        self.assertNotIn('PYSTRAY_BACKEND', env)
        self.assertNotIn('PROXY_WORKBENCH_PLATFORM_TRAY', env)
        self.assertNotIn('PROXY_WORKBENCH_GATEWAY_HOST', env)
        registry = verify['MemoryRun']()
        layout = desktop.resolve_layout({desktop.DATA_ENV: str(home / 'Data Folder')})
        desktop.ensure_layout(layout)
        # Keep the simulated command below the Windows Run limit on long CI paths.
        with patch.dict(sys.modules, {'winreg': registry}), patch.object(sys, 'executable', os.path.abspath('/py')), \
                patch.object(desktop, 'LOGIN_SCRIPT', os.path.abspath('/desktop.py')):
            for gateway in (False, True):
                entry = desktop.enable_autostart(layout, platform='win32', gateway=gateway)
                self.assertTrue(entry.enabled)
                self.assertEqual(entry.command[2:], ('--background', '--data', str(layout.data)))
                self.assertEqual(registry.line, subprocess.list2cmdline(entry.command))
                self.assertIs(desktop.read_preferences(layout)['autostart']['gateway'], gateway)
                self.assertFalse(desktop.disable_autostart(layout, platform='win32').enabled)
                self.assertIsNone(registry.line)

    @unittest.skipIf(sys.platform == 'win32', 'the native verifier explicitly requires Explorer')
    def test_non_windows_never_claims_native_success(self):
        run = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True, timeout=10)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn('Explorer', run.stderr)
        self.assertNotIn('WINDOWS_TRAY_PASS', run.stdout)

    @unittest.skipUnless(shutil.which('node'), 'requires Node')
    def test_help_tracks_recovery_and_menu_changes_without_overwriting_edits(self):
        subprocess.run(['node', '-e', r"""
const assert = require('node:assert/strict');
const elements = {};
let panel, next, tick;
const make = () => ({children: [], append(...args) { this.children.push(...args); },
  setAttribute() {}, addEventListener() {}, closest() { return {before(p) { panel = p; }}; }});
global.document = {getElementById: key => elements[key] ??= make(),
  createElement: make, addEventListener() {}};
global.currentTab = 'help';
global.uiLabel = key => key;
global.api = async () => ({ok:true, supported:true, enabled:true, gateway:false, login_supported:true,
                           autostart:true, status:'running', watch:true, ...next});
global.clearTimeout = () => {};
global.setTimeout = cb => { tick = cb; };
require('./proxy_workbench/ui/tray-settings.js');
setImmediate(async () => {
  const [fields, , report] = panel.children;
  const tray = fields.children[0].children[0], gateway = fields.children[1].children[0];
  const login = elements['desk-autostart'];
  assert.equal(login.value, 'on');
  tray.checked = false;
  next = {status:'explorer', autostart:false};
  await tick();
  assert.match(report.textContent, /Windows Explorer/);
  assert.equal(login.value, 'off');
  assert.equal(tray.checked, false);
  login.value = 'on';
  gateway.checked = true;
  next = {autostart:false};
  await tick();
  assert.equal(report.textContent, 'trayPrefs.running');
  assert.equal(login.value, 'on');
  assert.equal(gateway.checked, true);
  assert.equal(tray.checked, false);
});
"""], cwd=ROOT, timeout=10, check=True)
