# Protected DNS
[Русский](protected-dns.ru.md)

When you open a site, your computer asks a DNS service for its address. Proxy Workbench can encrypt these requests without a VPN or a key.

## Protect site lookups on my computer

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Choose **Protect site addresses (encrypted DNS)**.
4. Switch on **Turn on for the whole computer**.
5. Check which service will receive your requests. The app tells you if the change lasts only for this connection or only while the app is running.
6. Press **Turn on**. You may need administrator rights.
7. If your Mac asks you to install a profile, install it in System Settings.

The DNS service can see the names you look up. Choose one you trust. Your IP address stays the same.

## Check whether protection is on

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Choose **Protect site addresses (encrypted DNS)**.
4. Read any message below the switch. The switch can stay on even if another app changed your settings.
5. For a fresh check, run `proxy-workbench unblock dns status` in a terminal. `on` means the settings are in place. On a Mac with a profile, the app checks whether the profile is installed.

If you see `partial`, some connections are outside the current setup. Turn protection off and back on with the connection you want to use active.

## Find a DNS service and choose how to connect

1. Open a terminal on the computer you want to protect.
2. Run `proxy-workbench unblock dns check --region CC`. Replace `CC` with your two-letter country code. The app uses the common list if there is no list for your region.
3. Copy the ID from the first column of a row marked `ok`. The other columns show the protocol, the check result and the response time.
4. Run `proxy-workbench unblock dns on --region CC --resolver ID --method local` with the same country code and the ID you copied.
5. Review the service name, method and commands.
6. At **Make these changes?** type `y` and press Enter to agree.

With `local`, leave the command running. Press `Ctrl+C` in that terminal to restore your settings.

For another method, replace `local` in step 4. You can also leave out `--method local` to let the app choose.

- `native` uses DNS over HTTPS on Windows or DNS over TLS on Linux with systemd-resolved.
- `connection` uses DNS over TLS for active Linux connections managed by NetworkManager with systemd-resolved.
- `profile` opens a DNS profile on macOS. Install it in System Settings.

## Go back to my previous DNS settings

1. Open a terminal on the same computer.
2. Run `proxy-workbench unblock dns off`. In the app you can also switch off **Turn on for the whole computer**.
3. If you used a profile on a Mac, remove it in System Settings.
4. Run `proxy-workbench unblock dns status` again. If it says `off`, Proxy Workbench has finished. It leaves later changes made by other apps in place.

## If it did not work

- **No encrypted DNS service answers in this network. Use a key or try another network.** Run the check again on another network.
- **Another program changed these settings later.** Check which app now controls DNS before you turn protection back on.
- **The previous settings were not put back.** Press **Put the previous settings back**.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
