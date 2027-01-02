#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Android 17 with the permission for the home network, and after the person has taken it away.

    home_network.py FOLDER SERIAL

FOLDER has the two packages of life.py. With the permission the app reaches a device in the same network. Without it Android keeps it
away, the pages for the home network say what is missing, and the VPN connects and carries a page all the same.
"""
import asyncio
from contextlib import AsyncExitStack
from pathlib import Path
import re
import socket
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import remote
from leaktest import APP, MAIN
from help_walk import Person
from life import Phone
from remote import BACK, DOWN, OK, RIGHT, Device, require, shown

PERMISSION = "android.permission.ACCESS_LOCAL_NETWORK"


def allowed(device):
    """Android 17 leaves the permission of an app for older versions "granted" and ignores the operation behind it."""
    rows = re.findall(r": (granted=\w+, flags=\[[^]]*\])", device.shell(f"dumpsys package {APP} | grep -F {PERMISSION}", check=False))
    modes = re.findall(r"^ACCESS_LOCAL_NETWORK: (\w+)", device.shell(f"appops get {APP}", check=False), re.M)
    print("Android says about the permission:", rows or "nothing", modes, flush=True)
    return any("granted=true" in row and "REVOKED" not in row for row in rows) and "ignore" not in modes


def forbid(device):
    """In the settings of Android, as a person does it."""
    person = Person(device.serial)
    person.finger = True
    device.shell("am", "start", "-a", "android.settings.APPLICATION_DETAILS_SETTINGS", "-d", f"package:{APP}")
    time.sleep(5)
    for name in ("Permissions", "Nearby devices", "Don"):
        person.press(name)
        time.sleep(2)
    for node in device.nodes():
        if "anyway" in remote.words_of(node):
            left, top, right, bottom = remote.bounds(node)
            device.shell("input", "tap", str((left + right) // 2), str((top + bottom) // 2))
            time.sleep(2)
            break
    device.key(BACK, BACK, BACK, BACK)


def warned(device, first):
    """Whether the page that hands over the app says that the home network is closed."""
    device.shell("am", "start", "-W", "-n", f"{APP}/{MAIN}")
    time.sleep(4)
    if device.focus() is None:
        device.key(DOWN)
    if first:
        device.wait("Get started")
        device.key(OK)
    device.wait("Connect")
    device.reach(DOWN, "Home")
    device.reach(RIGHT, "More")
    device.key(OK)
    device.wait("Share the app")
    device.key(OK)
    device.reach(DOWN, "GitHub does not open?")
    device.key(OK, pause=3)
    require(device.visible(shown("Share over Wi-Fi")), "This is another page")
    found = device.visible(shown("Android keeps this app away from devices in your Wi-Fi. Open the app settings, then Permissions → Nearby devices → Allow. The VPN works without it."))
    device.key(BACK, BACK, BACK)
    return found


def reaches(device, uid):
    """Whether Android lets a process of the app connect to the computer, which stands in the same network as the emulator."""
    got = []
    # Android opens the network only to an app that stands in front.
    device.shell("am", "start", "-W", "-n", f"{APP}/{MAIN}")
    time.sleep(2)

    def answer(server):
        try:
            peer, _ = server.accept()
            with peer:
                peer.settimeout(5)
                got.append(peer.recv(5))        # and the end of the connection ends nc
        except OSError as error:
            print(f"No connection: {type(error).__name__}", flush=True)

    with socket.create_server(("127.0.0.1", 0)) as server:
        server.settimeout(20)
        waiting = threading.Thread(target=answer, args=(server,), daemon=True)
        waiting.start()
        device.shell(f"su {uid} sh -c 'echo hello | timeout 12 nc -w 6 10.0.2.2 {server.getsockname()[1]}' 2>&1", check=False)
        waiting.join(25)
    return got == [b"hello"]


async def main(folder, serial):
    device, phone = Device(serial), Phone(serial)
    await phone.look()
    require(phone.api >= 37, "The permission came with Android 17")
    async with AsyncExitStack() as cleanup:
        await phone.install(folder, cleanup)
        require(allowed(device), "The app does not have the permission from the start")
        uid = await phone.package_uid(APP)
        require(not warned(device, True), "The page complains although the network is open")
        require(reaches(device, uid), "The app does not reach a device in the same network")
        print("With the permission the app reaches a device in the same network", flush=True)

        forbid(device)
        require(not allowed(device), "The permission cannot be taken away")
        require(warned(device, False), "The page does not say what is missing")
        require(not reaches(device, uid), "Android lets the app through without the permission, so the page says something wrong")
        print("Without it Android keeps the app away from that device, and the page says what is missing", flush=True)
        device.shell("am", "force-stop", APP)
        async with AsyncExitStack() as lab:
            await phone.lab(lab)
            await phone.first()
        require(not allowed(device), "The permission came back by itself")
        print("The VPN connects and carries a page without the permission", flush=True)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]), sys.argv[2]))
