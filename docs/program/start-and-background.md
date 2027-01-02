# Start by itself, tray icon, messages

[Русский](start-and-background.ru.md)

Proxy Workbench can start when you log in and keep working after you close its tab. You can also choose when it should tell you about a problem.

## Start quickly on a weak computer

There is nothing to switch on. When you start Proxy Workbench, it opens the page first and loads everything else behind it.

1. Start Proxy Workbench. The browser opens at once.
2. You can already look around, enter a site and choose a country. Your settings fill in first.
3. The connection, the gateway and the local API follow. **Find** lights up when they are ready. If you press another button before that, the app carries out your request as soon as it can.

A panel for a single server, SSH or WireGuard is loaded when you open it for the first time.

If the start still takes long, let the app start with the computer as described below. Then it is ready before you need it. The first start after an update takes longer: the new version loads all of its parts and only then takes the place of the old one.

To measure the start from the sources on a Mac, run `python -m tests.web.measure_light --start`. It shows how many milliseconds pass until the browser opens, the page answers, the settings are there and everything is ready.

## Start when I log in

1. Open Proxy Workbench. If **How it works** is missing on the left, press **Advanced mode** at the top.
2. Choose **How it works** on the left.
3. Find **The background layer**.
4. Under **Start at login**, choose **Start when I log in**.
5. Press **Apply**.

Next time you log in to Windows, macOS or Linux, the app starts without opening your browser. On Windows and Linux, confirm the prompt when turning this on; you can also tick **Start the local gateway at login (127.0.0.1)** there. Portable copies on Windows and Linux do not support start at login. To undo this, choose **Do not start** and press **Apply**. After you moved the app or replaced an AppImage with a newer file, turn the start on again: the old entry points to the file that is gone.

In a terminal, use `proxy-workbench --autostart on` or `proxy-workbench --autostart off`. To check the setting, run `proxy-workbench --autostart-status`.

## Close the tab and come back later

1. Open Proxy Workbench on your Mac.
2. Close the browser tab.
3. Click the Proxy Workbench icon in the menu bar at the top of the screen. The number shows available proxies (or `—` when none are ready; a `LAN ·` or `Proxy ·` prefix appears while those are on). The menu shows the connection status.
4. Choose **Open the interface** to return to the page.

- **Start at login** toggles automatic startup.
- **Quit** stops the app and its background work.

On Windows and Linux, look for **Show icon next to the clock (tray)** under **How it works**, in **The background layer**. Tick it and press **Apply**.

## Control the app from a terminal

1. Open a terminal and run `proxy-workbench --status`.
2. If you see `"running": false`, run `proxy-workbench --background` to start without opening a tab.
3. Run `proxy-workbench` in another terminal to open the page of the app already using this data folder.
4. When you want to stop its work, run `proxy-workbench --quit`.

To start without the icon, use `proxy-workbench --no-tray`. To open just the interface, use `proxy-workbench --no-desktop`. That launch skips the desktop controls and the check for another copy.

## See what happened after sleep or a network change

1. Open Proxy Workbench and choose **How it works** on the left. If it is hidden, press **Advanced mode** at the top first.
2. Press **Refresh** in **The background layer**. Look here for the process number (PID), data and log folders, power source and network addresses.
3. Open **Journal of the background layer**. The newest events come first.

- `platform.sleep` marks active jobs as sleeping so the app can tell sleep from a crash.
- `platform.wake` records the wake-up, restores slept time to active jobs, tries to recover the gateway and merges missed runs of one schedule into one request.
- `platform.network` records network changes and tries to recover the running gateway.

To find the folders from a terminal, run `proxy-workbench --print-paths`.

## Tell me when too few of my proxies work

1. Open Proxy Workbench. If **Pools & Schedules** is missing on the left, press **Advanced mode** at the top.
2. Choose **Pools & Schedules** on the left.
3. Find **Check my proxies by the clock**.
4. Under **Check my proxies every**, enter an interval from 10 to 1440 minutes.
5. Under **and tell me when the working ones are fewer than**, enter how many working proxies you need.
6. Press **Turn on**. If you changed an existing check, press **Save**.

Keep the app running. It checks your HTTP, HTTPS and SOCKS5 proxies from **Internet** and **My proxies** even with the tab closed; SOCKS4 proxies and entries whose password is locked are skipped. If the count falls below your minimum, the app retries the failed ones after 20 seconds before sending a system notice. If the computer has no internet, it stays silent and tries again later. You get another notice when enough proxies work again. If you have fewer proxies than your minimum, the app uses the number it can check.

## Get alerts about checks, pools and missed runs

1. Open Proxy Workbench and choose **Pools & Schedules** on the left. If it is hidden, press **Advanced mode** at the top first.
2. Under **Local alerts**, tick **Enable alerts**.
3. Tick the events you want from the list below.
4. For a minimum, choose **Match count** or **Match rate (%)**.
5. Enter the minimum. For a percentage, use a whole number from 1 to 100.
6. For messages outside the tab, press **Enable system notifications** and allow them in the browser.
7. Press **Test alert**.

- **Check completed** and **Check failed** tell you how a check ended.
- **Below minimum and recovery** compares full checks before the export limit. Keep the same threshold to hear when the result recovers.
- **Pool minimums and missed schedules** uses **Minimum** on each pool. Zero silences that pool. Two missed or failed runs in a row trigger a schedule alert. Hours outside the run window and quiet hours do not count as missed.

Keep the tab open for these alerts. Press the bell at the top to see the last 20 messages.

## Check a download without going online

1. Open Proxy Workbench and choose **How it works** on the left. If it is hidden, press **Advanced mode** at the top first.
2. Under **Updates**, expand **Signed catalog and file check**. If you run the app without self-update (for example, from source or `pip`), **Check downloads offline** sits directly under **Version notifications**.
3. Press **Check downloads offline**.
4. Under **Version**, choose the release you downloaded. In version 4.7.0, the built-in list covers only **3.2.0** and **3.1.0**.
5. Select the original files, up to 64 at once and up to 512 MiB each. Tick the box for the whole release only if you want to find missing files too.

The browser checks each file against the built-in list without uploading or running it. **Name and SHA-256 match** means the name and contents match the list. This check cannot confirm the publisher’s signature or tell you the file is safe.

## Get an update from mirrors I trust

1. Open Proxy Workbench and choose **How it works** on the left. If it is hidden, press **Advanced mode** at the top first.
2. In the data folder shown in **The background layer**, put the trusted publisher’s public key file `update-publisher.pub` and your `update-mirrors.json` file.
3. Under **Updates**, expand **Signed catalog and file check**.
4. Clear **Check GitHub Releases daily for a signed catalog (release details and updates.json only)**.
5. Press **Review mirror download**. Compare the version, mirrors, key ID and catalog SHA-256 with records you trust from another source.
6. If they match, press **Download or resume from mirrors** and confirm. For files already downloaded, use **Check mirror cache** instead.
7. Compare both SHA-256 values and the key ID with your records. Only if they match and you can stop all jobs, press **Quit and copy for verification** and confirm.

The JSON file needs `version` (a newer stable release), `catalog_sha256` (the SHA-256 of `updates.json`) and `mirrors` (up to five approved sources in order, such as `https://host/path`, `s3:BUCKET`, `gcs:BUCKET`, `github:OWNER/REPO@COMMIT` or `jsdelivr:OWNER/REPO@COMMIT` with a 40-character lowercase commit hash, plus an optional sixth `tun+https://host/path` last for an active personal tunnel). Mirrors see your IP address and the file paths you request. From a terminal, you can fetch to a separate cache with `proxy-workbench update-preflight --fetch-version` together with `--mirror`, `--cache`, `--confirm-sha256` and `--publisher-key`.

The app checks the signed catalog and installer. The last step stops jobs and listening ports and copies the update without installing it. Reopen Proxy Workbench and return to the same section. Press **Check catalog**, then **Verify local package** if the version and SHA-256 match the download report.

## If it did not work

- **This computer cannot show messages, so look at the result here.** Open **Check my proxies by the clock** to see the last count.
- **System notifications are blocked in browser settings. In-app alerts still work.** Allow notifications for this page in your browser, then press **Enable system notifications** again.
- **SHA-256 mismatch**. Do not run the file. Check the release version and download the original file again from a trusted source.
- **Could not check or download the release. Check the trusted files, mirror list and cache.** Check the two files in the data folder and the catalog SHA-256 before trying again.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
