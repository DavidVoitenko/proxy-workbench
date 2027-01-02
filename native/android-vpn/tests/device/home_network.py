#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Android 17 with the permission for the home network, and after the person has taken it away.

    home_network.py FOLDER SERIAL

FOLDER has the two packages of life.py. With the permission a device in the same network gets the page of this app. Without it the
pages say what is missing, nobody gets an answer, and the VPN connects and carries a page all the same.
"""
import asyncio
from contextlib import AsyncExitStack
import http.client
from pathlib import Path
import re
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import remote
from leaktest import APP, MAIN
from life import Phone
from remote import BACK, DOWN, OK, RIGHT, Device, require, shown

PERMISSION = "android.permission.ACCESS_LOCAL_NETWORK"
PORT = 5599


def granted(device):
    rows = re.findall(PERMISSION.replace(".", r"\.") + r": granted=(\w+)", device.shell(f"dumpsys package {APP} | grep -F {PERMISSION}", check=False))
    print("Android says about the permission:", rows or "nothing", flush=True)
    return "true" in rows


def share(device, first):
    """To the page of "Share over Wi-Fi". Returns its address."""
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
    device.key(OK, pause=2)
    closed = shown("Android keeps this app away from devices in your Wi-Fi. Open the app settings, then Permissions → Nearby devices → Allow. The VPN works without it.")
    warned = device.visible(closed)
    device.reach(DOWN, "Share over Wi-Fi")
    device.key(OK, pause=4)
    found = [match for node in device.nodes() if (match := re.search(r"(10\.0\.2\.\d+):(\d+)(/\w+/)", remote.words_of(node)))]
    require(found, "The page shows no address")
    return warned, found[0].groups()


def reached(device, road):
    """Whether the computer, which is the router of the emulator, gets the page."""
    host, port, path = road
    device.shell("su", "0", "iptables", "-w", "3", "-t", "nat", "-I", "PREROUTING", "-p", "tcp", "--dport", port, "-j", "DNAT",
                 "--to-destination", f"{host}:{port}", check=False)
    device.adb("emu", "redir", "add", f"tcp:{PORT}:{port}")
    try:
        link = http.client.HTTPConnection("127.0.0.1", PORT, timeout=12)
        link.request("GET", path, headers={"Host": f"{host}:{port}"})
        return link.getresponse().status == 200
    except (OSError, http.client.HTTPException) as error:
        print("No answer:", type(error).__name__, flush=True)
        return False
    finally:
        device.adb("emu", "redir", "del", f"tcp:{PORT}", check=False)


async def main(folder, serial):
    device, phone = Device(serial), Phone(serial)
    await phone.look()
    require(phone.api >= 37, "The permission came with Android 17")
    async with AsyncExitStack() as cleanup:
        await phone.install(folder, cleanup)
        require(granted(device), "The app does not have the permission from the start")
        warned, road = share(device, True)
        require(not warned, "The page complains although the network is open")
        require(reached(device, road), "A device in the same network does not get the page")
        print("With the permission a device in the same network gets the page", flush=True)
        device.key(BACK, BACK, BACK)

        device.shell("pm", "revoke", APP, PERMISSION)
        require(not granted(device), "The permission cannot be taken away")
        warned, road = share(device, False)
        require(warned, "The page does not say what is missing")
        require(not reached(device, road), "Android lets the network through without the permission, so the page says something wrong")
        print("Without it the page says what is missing, and nobody gets an answer", flush=True)
        device.shell("am", "force-stop", APP)
        async with AsyncExitStack() as lab:
            await phone.lab(lab)
            await phone.first()
        require(not granted(device), "The permission came back by itself")
        print("The VPN connects and carries a page without the permission", flush=True)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]), sys.argv[2]))
