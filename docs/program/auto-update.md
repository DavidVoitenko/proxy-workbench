# Automatic updates

[Русский](auto-update.ru.md) · [Privacy](../privacy.md#what-connects-and-how-to-opt-out)

The installed app keeps itself up to date. You do not need an account, a key or the command line.

## When an update arrives

During a staged rollout the first group gets the release early. After 48 hours it opens to everyone. **Check now** can find it sooner. If distribution stops, the app hides the release once it learns of the withdrawal.

An ordinary update interrupts the VPN for a few seconds. On macOS and Linux you can [keep the connection](#without-a-break).

## What happens

1. Shortly after a start, and then once a day, the app asks GitHub for the newest release.
2. It downloads the file for your system in the background. While your connection is on, the download goes through it.
3. It compares the file with `SHA256SUMS` of the same release from `github.com`. A file that differs is deleted. By default mirrors take no part. The switch **Backup download places** under **How it works → Updates** lets the app look for an update in `raw.githubusercontent.com`, `cdn.jsdelivr.net` and your own HTTPS address when GitHub does not respond. Starting from the next update after 4.8.0, it finds signed updates there using the project's dedicated update key (separate from the server-list key); see [backup places](../start/without-internet.md#backup-places-on-desktop-and-android). It takes the newest signed version of all of them. A place that is behind does not replace an update the app already knows. Only GitHub or the signed note can withdraw a release. The latest source is shown there and in **Diagnostics**.
4. When you quit the app, it copies your data, exchanges the program and checks that the new version starts.

You do not have to wait. Press **Update now** in **How it works → Updates**, **Update to VERSION** at the top of the page, or the same line in the menu near the clock. The app restarts, the page opens again by itself and a connection that was on comes back. A connection as a network adapter waits for you, because the system asks for a password.

If the app starts together with the computer and an update is ready, it is installed before the app opens. Many people switch the computer off without quitting.

## Out of a file

GitHub does not open at all? Somebody can bring the new version on a USB stick. Drop the `.pwpack` file on the page **Internet** and press **Update the program to VERSION**. The app checks the signature of the project and the whole file, and then installs it like every other update: with a copy of your data, and with the old version coming back if the new one does not start. On a Mac you drag the new app to **Applications** yourself. No internet is needed. [One file for four systems](../start/without-internet.md#one-file-for-four-systems).

## Without a break

On macOS and Linux open **How it works → Updates** and tick **Keep the connection during an update**. It is off at first. The choice applies from the next connection.

The new version then takes over the running VPN core. Downloads and open pages that go through the app are not cut. If the new version does not start, the same core goes back to the old one.

- **System proxy.** The old program returns the system settings and the new one sets them again. In between, new pages can open without the VPN for a few seconds, as with an ordinary update.
- **These reconnect as before:** the network adapter for the whole computer, Tor, ways without a server, and the system proxy together with “Stay offline if the connection drops”.
- **On Windows** there is no such switch, because the system does not allow a running core to be handed over.

An integration can send the same action itself: `{"action":"self-keep-connection","enabled":true}`, or `false` to turn it off.

The longest break in ten updates in a row on GitHub computers, 29 December 2026:

| System | Connection kept | New version did not start | Ordinary update |
| --- | ---: | ---: | ---: |
| Linux, Intel and AMD | 0.01 s | 0.01 s | 5.3 s |
| Linux, ARM | 0.01 s | 0.01 s | 7.5 s |
| macOS, Intel | 0.2 s | 0.2 s | 24 s |

The update in this measurement is real. The VPN core and the server are imitated on the same computer. With a real server the time to connect is added to an ordinary update. To repeat it from a source checkout, run `python packaging/measure_update_break.py --out break.json`.

## By system

| Installation | What the app does |
| --- | --- |
| Windows installer | Runs the new installer silently in the same folder, without administrator rights. |
| Windows portable ZIP | Exchanges the two programs, the note and the network component beside them. Your `data` folder stays. |
| Linux AppImage | Exchanges the file under the same name, so its `.profile` folder and shortcuts keep working. The version in the file name can become outdated. |
| macOS app | Exchanges the app if macOS accepts the new one. Otherwise the button is **Open the file**: quit the app and drag the new one to **Applications**. |
| pip, pipx, Scoop, source folder | Shows the command to run. |
| Docker | Writes one line with the command to the log of `serve`. |
| Any other build | Links to the release. |

macOS accepts a downloaded app without questions only when its publisher has signed it and Apple has checked it. The current releases have no such signature, so on a Mac the last step is yours. The app does not switch this protection off or go around it. [If your system warns about a download](download-warnings.md#if-your-system-warns-about-a-download).

## Turn it off

Open the gear and choose **Auto-update**, or clear **Update automatically** under **How it works → Updates**. After that the app asks GitHub nothing until you press **Check now**. If you had turned the daily GitHub check off in an earlier version, updates start turned off.

For a server or a group of computers, set `PROXY_WORKBENCH_UPDATES=off`. The setting on the page then has no effect.

## If something goes wrong

The old version stays until the new one has answered. For that the new one has to open your data and its page within 90 seconds. A program that merely runs does not count.

- **A cut download** continues later from the same place.
- **No space, a program in use or a failed copy of the data:** nothing changes. The app says so on the page and tries again another day.
- **The new version does not start:** it is ended with everything it has started, and the old one returns by itself. After an installation on quitting this happens at the next start. The page says that the update did not work. If the new version had already converted the database, the converted file stays next to it as `proxies.sqlite3.newer` and the copy takes its place. The same version is not installed silently again.
- **An older version** is never offered. A release that was withdrawn before its installation is dropped.
- **Want the earlier version back?** [What to do](old-versions.md#go-back-to-an-earlier-version).

The copies are in `backups` inside your data folder. Two of them are kept: the database `proxies.sqlite3.*.before-update-VERSION.*.bak` and the settings in `settings-before-update-VERSION`. They can contain your keys, so protect them like the data folder. [Restore a database copy](storage.md#recover-the-last-good-database-backup).

## What SHA-256 does not prove

The checksum shows that the file is the one in the release on GitHub. It does not prove who built it. A build with a [built-in publisher key](update-mirrors.md#build-with-separate-asset-and-desktop-keys) also requires the signed catalog `updates.json` of that release and refuses a file that is not in it. The separate [signed update with an encrypted recovery point](../development/update-preflight.md) stays available under **Signed catalog and file check**.

## For a release

The app looks for these names in the release and in its `SHA256SUMS`:

- `proxy-workbench-VERSION-windows-x64-setup.exe`
- `proxy-workbench-VERSION-windows-x64-portable.zip` with exactly `proxy-workbench-gui.exe`, `proxy-workbench-cli.exe`, `portable-README.txt` and the three `mihomo-` files of the [network component](../development/vpn-distribution.md#inside-the-desktop-downloads)
- `proxy-workbench-VERSION-windows-arm64-setup.exe` and `proxy-workbench-VERSION-windows-arm64-portable.zip` with the same contents for ARM. On a computer with an ARM processor these come first, and the x64 file is taken only where a place has no other. A [portable copy](portable.md) keeps the processor it was made for, so a USB drive still works in an ordinary computer
- `proxy-workbench-VERSION-macos-arm64.dmg` and `proxy-workbench-VERSION-macos-x86_64.dmg`
- `proxy-workbench-VERSION-linux-x86_64.AppImage` and `proxy-workbench-VERSION-linux-arm64.AppImage`

A new version tells the waiting old one that it is up. It answers `HEAD /` on the port from `gui-address.json` with `X-Workbench-Version` and with `X-Workbench-Update`, the `token` of `installed` in `self-update.json`. Every later version has to keep that, or the versions before it will take the update back.

The release job publishes `SHA256SUMS` last. Until it is there, the app waits and asks again an hour later. To take a release back, make an earlier one the latest: copies that have not installed it yet drop it at the next check.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
