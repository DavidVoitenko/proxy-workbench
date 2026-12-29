# SPDX-License-Identifier: GPL-3.0-only
"""The start of the emulator, with a pretended adb and emulator. Nothing real is started or stopped."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
BOOT = ROOT / "native/android-vpn/tests/device/boot.sh"
WORKFLOWS = [ROOT / ".github/workflows" / name for name in ("android-tv.yml", "androidlife.yml")]

ADB = """#!/bin/bash
echo "$*" >> "$LAB/adb"
case "$*" in
  *boot_completed*)
    [ "$MODE" = dead ] && { echo "adb: device offline" >&2; exit 1; }
    echo 1 ;;
  *settings*)
    n=$(grep -c settings "$LAB/adb")
    # What the television did on GitHub: started, and offline one second later.
    if [ "$MODE" = blink ] && [ "$n" -le 2 ]; then echo "adb: device offline" >&2; exit 255; fi ;;
esac
"""


@unittest.skipIf(sys.platform == "win32", "The script is for the Linux machines with emulators")
class Boot(unittest.TestCase):
    def start(self, mode):
        with tempfile.TemporaryDirectory() as lab:
            programs = {"adb": ADB, "emulator": '#!/bin/bash\necho "$*" >> "$LAB/emulator"\n',
                        "timeout": '#!/bin/bash\nshift\nexec "$@"\n', "pkill": '#!/bin/bash\necho "$*" >> "$LAB/pkill"\n'}
            tools = Path(lab, "tools")
            tools.mkdir()
            for name, text in programs.items():
                (tools / name).write_text(text)
                (tools / name).chmod(0o755)
            env = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}", "HOME": lab, "LAB": lab, "MODE": mode,
                   "BOOT_LIMIT": "1" if mode == "dead" else "30", "BOOT_PAUSE": "0.05"}
            done = subprocess.run(["bash", str(BOOT), "emulator-5554", "swiftshader_indirect"], cwd=lab, env=env,
                                  capture_output=True, text=True, timeout=60)
            lines = {name: Path(lab, name).read_text().splitlines() if Path(lab, name).exists() else []
                     for name in ("adb", "emulator", "pkill")}
            return done, lines

    def test_a_moment_without_adb_after_the_start_is_waited_out(self):
        done, lines = self.start("blink")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(len(lines["emulator"]), 1)
        self.assertIn("-port 5554", lines["emulator"][0])
        self.assertIn("-gpu swiftshader_indirect", lines["emulator"][0])
        for scale in ("window_animation_scale", "transition_animation_scale", "animator_duration_scale"):
            self.assertTrue(any(line.endswith(f"settings put global {scale} 0") for line in lines["adb"]))
        self.assertGreaterEqual(sum("boot_completed" in line for line in lines["adb"][-5:]), 5)
        self.assertFalse(lines["pkill"])

    def test_an_emulator_that_stays_offline_fails_after_three_starts(self):
        done, lines = self.start("dead")
        self.assertEqual(done.returncode, 1)
        self.assertEqual((len(lines["emulator"]), len(lines["pkill"])), (3, 3))
        self.assertIn("Start 3 did not come to its end", done.stdout)
        self.assertFalse(any("settings" in line for line in lines["adb"]))

    def test_every_emulator_starts_with_this_script(self):
        for workflow in WORKFLOWS:
            text = workflow.read_text(encoding="utf-8")
            self.assertIn("native/android-vpn/tests/device/boot.sh", text, workflow.name)
            self.assertNotIn("sys.boot_completed", text, workflow.name)
