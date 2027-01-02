# Kits without internet and the safety of the page
[Русский](kits-and-safety.ru.md)

Use this guide to hand over Proxy Workbench and servers without internet, check downloaded release files offline, move an older data folder and keep the local gateway and browser page safe.

## Give the app and servers in one file

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**, then **Share the app**. You can also press **About the project** at the bottom left and then **Tell a friend**.
3. Expand **GitHub does not open?** and press **Give it without internet**.
4. Under **Which servers to give**, choose which working servers to include or choose **Only the app, without servers**.
5. Under **Add the app for**, tick the systems you need: **Windows**, **Mac (Apple M)**, **Mac (Intel)** or **Android**. The app downloads each installer first and checks that it comes from the developers.
6. Press **Make a file**, then use **Copy** or **Show in folder** to put the `.pwopen` file on a USB stick or send it.

- **Add the reserve: servers for restricted networks.** Shown when a reserve of public servers is saved and public servers are allowed. Strangers run those servers and see which sites are opened: no passwords and no bank through them.
- **Password.** Shown whenever servers are included. Say the password in person or in another app, not together with the file.
- **From a terminal.** Run `proxy-workbench unblock handoff create ID1 --file installer.exe --component windows-amd64 --days 30` to build a `.pwopen` file with chosen server IDs, installers, a Mihomo component (`--component`) or a key expiry (`--days`).

Servers that only run on this computer are left out. A server you hand over stays with that person until you change the password on the server itself. For temporary access, [share your internet](../vpn/access-for-others.md) instead.

## Share the app and servers over Wi-Fi

1. Open Proxy Workbench and choose **Internet** on the left.
2. Open **All ways and settings**, press **Share the app**, expand **GitHub does not open?** and press **Give it without internet**.
3. Choose servers under **Which servers to give** and tick any installers under **Add the app for**.
4. Press **Share over Wi-Fi**. If this looks like a public or company network, read the warning, tick **Share here anyway** and press **Share over Wi-Fi** again.
5. Connect the other device to the same Wi-Fi or phone hotspot, scan the QR code or open the shown address and enter the **Number to enter**. Accept the browser warning about the certificate: the page is on your computer, and you can compare its fingerprint with the one shown in Proxy Workbench.
6. Download the app and keys on the other device. If the signal drops, the download can resume. When finished, press **Stop sharing**.

In the app interface, the page serves up to three devices and closes after 15 minutes (an active download gets up to 30 minutes to finish). If keys are included, Proxy Workbench also shows a separate password for the Android app [Workbench VPN](../start/phone-android.md).

## Hand over servers with QR codes on the screen

1. Open Proxy Workbench and choose **Internet** on the left.
2. Open **All ways and settings**, press **Share the app**, expand **GitHub does not open?** and press **Give it without internet**.
3. Choose the servers under **Which servers to give**. QR codes carry only servers, not installers, and fit up to 16 KB of packed and encrypted key data.
4. Press **Show codes (servers only)**. The app encrypts the keys with a new password and splits them into a series of QR codes.
5. On an Android phone, open [Workbench VPN](../start/phone-android.md), go to **More → My own server or proxy → Scan a QR code** and scan every code in any order using **Previous** and **Next** on the computer.
6. Say the shown **Password** separately and press **Hide** when done.

- **Receive the codes on another computer.** Save the scanned `PWQ1/...` lines to a text file (one per line) and run `proxy-workbench unblock handoff join --file codes.txt --password-file pass.txt`, or omit `--file` to paste them and press `Ctrl+D`.

## Check and open a .pwopen file

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **I have my own proxy**, expand **What else fits** and press **Open the file**. You can also expand **I was given a file** inside **Give the app to somebody without internet**.
3. Under **The file you were given: .pwopen, .pwpack or .zip**, choose the file. A `.pwpack` file and a travel kit show [an answer of their own](../start/without-internet.md#one-file-for-four-systems).
4. Enter the password under **Password, if there is one**.
5. Press **Check the file**. If the file holds only active servers, the app verifies and adds them at once.
6. If the file holds installers, check whether each one says **from the developers** or **origin not confirmed**, then press **Add the servers and save the files**.

- **Save them anyway.** Required before saving if any file says **origin not confirmed**. Proxy Workbench never runs saved installers automatically; start them yourself after checking [download warnings](download-warnings.md).
- **Is this your old computer?** Appears if the file carries settings from [moving to another computer](../start/new-computer.md). Choose **Yes, move everything** only for your own file, or **No, only the servers** if somebody else sent it.
- **From a terminal.** Run `proxy-workbench unblock handoff open bundle.pwopen --keep` to check and save keys and verified files. Add `--allow-unverified` for unconfirmed files, `--mine` for your own old computer or `--password-stdin` to pass the password on standard input.

A `.pwopen` file whose manifest was changed, or an installer with a known release name and wrong contents, is refused. If the file includes reserve servers from strangers, do not enter passwords or open your bank through them.

## Check downloaded app files without internet

1. Open Proxy Workbench and turn on **Advanced mode** at the top of the window (or open settings via the gear icon and switch the interface to advanced).
2. Choose **How it works** on the left.
3. Under **Updates**, expand **Signed catalog and file check** and press **Check downloads offline**. If you run Proxy Workbench from source, press **Check downloads offline** directly under **Version notifications**.
4. Choose the release under **Version**. The built-in lists cover versions `3.2.0` and `3.1.0`.
5. Optionally tick the checkbox for the whole release if you want missing files from that release to be reported too.
6. Under **Choose one or more original files to check**, select up to 64 downloaded files (each up to 512 MiB) and read the result next to each name.

Files stay on your computer: the browser calculates SHA-256 locally and never uploads or runs them. Matching names and SHA-256 hashes confirm the file matches the built-in list, but do not verify the publisher’s signature, build attestation or file safety.

## Replace the password of the local gateway

1. Open Proxy Workbench and choose **Gateway** on the left (in **Advanced mode** it is called **Rotating Gateway**).
2. Next to **Password**, press **New password** and confirm the prompt.
3. Use **Show password** or **Copy** to view or copy the new password.
4. Update the password in every browser or program that uses [one address](../start/one-address.md). Programs with the old password get HTTP 407 until updated.
5. To replace the password from a terminal instead, run `proxy-workbench --new-gateway-password`, then copy the new password from the gateway page.

- **Access from the network (LAN).** While [LAN access](../gateway/gateway-lan.md) is on, **New password** is hidden because LAN uses its own password. Turn off **LAN** first.
- **Password set at launch.** If you started the app with `--gateway-token` or `PROXY_WORKBENCH_GATEWAY_TOKEN`, change the password there instead.

The terminal command never prints the new password so it stays out of shell history. Strangers run free proxies behind the gateway: never enter passwords or open your bank through free proxies.

## Keep the local page safe from other sites

1. Open Proxy Workbench only at the `http://127.0.0.1:<port>` address opened by the app, not through another host name or from another device.
2. Leave the built-in browser checks as they are: the local server accepts requests only from `127.0.0.1` and checks `Host`, `Origin`, `Sec-Fetch-*` headers, Content Security Policy and a per-tab token without cookies.
3. If you restart Proxy Workbench while its page is still open, reload that browser tab so it gets a fresh token.

This protection works automatically and stops other websites or other tabs from reading or changing your Proxy Workbench settings. It does not block another program running under your own user account on the same computer.

## Preview and move data from an older build

1. Close Proxy Workbench so no files are changing in the old `data` folder.
2. Open a terminal and run `proxy-workbench --migrate-preview`. To check an older folder in another place, set `PROXY_WORKBENCH_PREVIOUS_DATA` to its path first.
3. Read the JSON output: `sources` lists the older `data` folders found, and `plans` shows the target folder, files to copy, total bytes, conflicting files (`conflicts`) and the backup path without changing any file.
4. Start the installed Proxy Workbench normally, without [portable mode](portable.md) and without `--data`.
5. On startup, the app creates a timestamped backup next to the old folder, copies the files into the new per-user data folder and writes `migration-receipt.json` there.

The old folder is never deleted, and files that already exist in the new folder with different contents are left untouched. The database is copied through an SQLite snapshot rather than raw `-wal`, `-shm` or `-journal` side files. If the backup cannot be created, nothing is copied. Later starts do not repeat the copy unless the old folder changes.

## If it did not work

- **The password does not fit. Check it and try again.** Re-enter the password you were told; the `.pwopen` file stays uploaded for the retry. If you left the field empty for a protected file, you see **This file is protected. Enter the password you were told.**
- **The file is damaged or was changed on the way. Ask for it again.** Do not use a damaged `.pwopen` file or an altered installer. Ask the sender for a new copy and compare it again.
- **Check failed. Do not run these files. Check the source and version.** Make sure the chosen release under **Version** matches the downloaded files, or download them again from the official release.
- **Reload this page to reconnect.** Reload the browser tab after restarting Proxy Workbench. On the **Internet** page this message reads **The app was started again, and this page belongs to the earlier start. Reload the page.**
- **The password was set at the start, with --gateway-token or the variable PROXY_WORKBENCH_GATEWAY_TOKEN. Change it there.** Update that launch option or environment variable instead of pressing **New password**. If the terminal says **The application is running. Choose New password on the gateway page.**, use the button on the gateway page.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
