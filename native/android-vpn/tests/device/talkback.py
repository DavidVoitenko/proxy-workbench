#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""What TalkBack, the screen reader of Android, says about the big button, the choice of a country, an error and the disconnect.

    talkback.py FOLDER SERIAL

FOLDER has the two packages of life.py. The reader is the one of the image, and its own log names each text that it gives to the
voice. The app is moved by gestures of somebody who cannot see: a swipe to the next thing, a double tap to press it.
"""
import asyncio
from contextlib import AsyncExitStack
from pathlib import Path
import re
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from leaktest import APP, MAIN
from life import Phone
from remote import Device, plain, require, shown

READER = "com.google.android.marvin.talkback"
SERVICE = READER + "/.TalkBackService"
SPOKEN = re.compile(r"talkback\s*:.*?(?:Speaking|speak|Speech)", re.I)


class Listener(Device):
    def start(self):
        self.shell("settings", "put", "secure", "enabled_accessibility_services", SERVICE)
        self.shell("settings", "put", "secure", "accessibility_enabled", "1")
        time.sleep(6)
        on = self.shell("dumpsys accessibility | grep -i -m 3 'TalkBack'")
        require("TalkBack" in on, "TalkBack does not run")

    def heard(self):
        return [line for line in self.adb("logcat", "-d", "-v", "tag").splitlines() if "talkback" in line.lower() or "TextToSpeech" in line]


async def main(folder, serial):
    device, phone = Listener(serial), Phone(serial)
    await phone.look()
    async with AsyncExitStack() as cleanup:
        await phone.install(folder, cleanup)
        for level in ("talkback", "TalkBack", "SpeechControllerImpl"):
            device.shell("setprop", "log.tag." + level, "VERBOSE")
        device.start()
        device.adb("logcat", "-c", check=False)
        device.shell("am", "start", "-W", "-n", f"{APP}/{MAIN}")
        time.sleep(8)
        for _ in range(3):
            device.shell("input swipe 200 900 900 900 120")
            time.sleep(3)
        for line in device.heard()[:120]:
            print(line[:300])


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]), sys.argv[2]))
