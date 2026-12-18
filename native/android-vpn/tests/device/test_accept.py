# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the host's ADB safeguards without contacting any device."""
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

import accept


class HostCheck(unittest.TestCase):
    def setUp(self):
        quiet = patch("accept.print", create=True)
        quiet.start()
        self.addCleanup(quiet.stop)
        self.packages = "package:android"
        self.report = "INSTRUMENTATION_RESULT: stage=passed\nINSTRUMENTATION_CODE: -1\n"
        self.changes = []

    def adb(self, *command):
        if command[0] == "install":
            self.assertEqual(command[1:-1], ("--user", "0", "-R", "-t"))
            self.changes.append(Path(command[-1]).name)
            return "Success"
        if command[0] == "uninstall":
            self.changes.append(command[1])
            return "Success"
        return {
            "get-state": "device",
            "shell am get-current-user": "0",
            "shell pm list users": "Users:\nUserInfo{0:Owner:13} running",
            "shell getprop ro.build.version.sdk": "29",
            "shell getprop ro.product.cpu.abilist": "arm64-v8a",
            "shell pm list packages -u": self.packages,
            f"shell am instrument --user 0 -w {accept.RUNNER}/.DeviceCheck": self.report,
        }[" ".join(command)]

    def test_default_does_not_call_adb(self):
        with patch("sys.argv", ["accept.py", "file.apk", "digest"]), \
                patch.object(accept, "prepare"), patch.object(accept, "exercise") as run:
            accept.main()
            run.assert_not_called()

    def test_explicit_device_and_cleanup(self):
        def checked(command, **kwargs):
            self.assertEqual(command[:3], ["adb", "-s", "TEST"])
            return self.adb(*command[3:])
        with patch("sys.argv", ["accept.py", "file.apk", "digest", "--serial", "TEST"]), \
                patch.object(accept, "prepare"), patch.object(subprocess, "check_output", checked):
            accept.main()
        self.assertEqual(self.changes, ["app.apk", "runner.apk", accept.RUNNER, accept.APP])

    def test_keep_existing_installs(self):
        for pkg in (accept.APP, accept.RUNNER):
            self.packages = f"package:android\npackage:{pkg}"
            with self.assertRaises(SystemExit):
                accept.exercise(self.adb, Path("."))
        self.assertEqual(self.changes, [])

    def test_partial_install(self):
        def interrupted(*command):
            if command[0] == "install" and command[-1] == "runner.apk":
                raise subprocess.CalledProcessError(1, command)
            return self.adb(*command)
        with self.assertRaises(subprocess.CalledProcessError):
            accept.exercise(interrupted, Path("."))
        self.assertEqual(self.changes, ["app.apk", accept.APP])

    def test_dont_confuse_adb_exit_with_device_success(self):
        for result in ["INSTRUMENTATION_CODE: -1", "INSTRUMENTATION_RESULT: stage=passed",
                       "INSTRUMENTATION_RESULT: stage=keystore\nINSTRUMENTATION_CODE: 0"]:
            self.report = result
            with self.assertRaises(SystemExit):
                accept.exercise(self.adb, Path("."))
            self.assertEqual(self.changes[-2:], [accept.RUNNER, accept.APP])


if __name__ == "__main__":
    unittest.main()
