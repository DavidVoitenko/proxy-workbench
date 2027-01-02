---
layout: guide
lang: en
title: "Route an Android emulator through Proxy Workbench"
description: "Fix an Android emulator that bypasses the host VPN using 10.0.2.2, one-shot launch or the x86-64 Android APK."
entrance: proxies
order: 29
---

# Route an Android emulator through Proxy Workbench

[По-русски](android-emulator.ru.md)

Inside the Android emulator, `127.0.0.1` points to the emulator itself, not to your computer. Your computer is reachable at `10.0.2.2`. Because of this, the emulator often bypasses a local proxy on the host.

Three ways to route it:

## 1. One-shot launch (no settings saved)

Start the emulator with `-http-proxy`. The setting disappears when you close the emulator:

```sh
emulator -avd YOUR_AVD -http-proxy http://127.0.0.1:PORT
```

Replace `PORT` with the active VPN or gateway port (not the API port). Start a connected VPN session or a local gateway without a password first, and make sure `adb` is in `PATH`: then `proxy-workbench tools emulator status` prints the port in its `One-shot launch:` line. If neither is running or password protection is on, that line is omitted.

## 2. Running emulator via `tools emulator`

The command requires `adb` in `PATH` and touches **only** emulators (`emulator-5554` and similar). Physical phones are never changed.

```sh
proxy-workbench tools emulator status
proxy-workbench tools emulator on
proxy-workbench tools emulator off
```

If several emulators are running, choose one with `--serial emulator-5554`.

- `on` requires a running VPN session or local gateway without a password (add `--port PORT` to pick a gateway port). It asks first (add `--yes` to skip the prompt), then saves the previous `http_proxy` value in `<data>/tools/emulator-SERIAL.json` and sets `10.0.2.2:PORT`.
- `off` works offline (it uses `adb` without the proxy or internet) and restores the exact previous value (or resets it to `:0` if none was set). If you changed `http_proxy` manually later, your change is left as it is and the saved record is removed.

Check inside the emulator:

```sh
adb -s emulator-5554 shell settings get global http_proxy
```

Expect `10.0.2.2:PORT`.

## 3. Apps that ignore HTTP proxy or need UDP

Install the `x86-64` build of [Workbench VPN for Android](../phone/personal-vpn-android.md) inside the emulator so emulator traffic (including UDP, where the chosen server supports it) goes through the VPN tunnel.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
