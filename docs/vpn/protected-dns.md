# Protected DNS
[Русский](protected-dns.ru.md)

When you open a site, your computer asks a DNS service for its address. Proxy Workbench can encrypt these requests without a VPN or a key.

## Choose DNS for the desktop VPN

This choice is off by default. It applies when you connect through a server under **Internet**. Your system DNS settings stay as they are. Apps outside the VPN have a separate switch below.

In the app window, open **Internet → All ways and settings → Protect site addresses (encrypted DNS)**. Under **Who looks up site addresses**, select a service and press **Check and save**. With the VPN disconnected, the check contacts that service directly over HTTPS. It sees your IP address. If it does not respond or protection prevents a direct check, your previous choice stays in place.

From the next connection the service receives site names. It may also see your own IP when the app looks up the VPN server. The change can affect browser DNS and local device discovery. To undo, select **Keep current behaviour**, press **Restore defaults** and reconnect. The whole-computer switch is separate.

### From the terminal

1. In a terminal with Proxy Workbench installed, run `python -m proxy_workbench.network.dns.guard list`. If you run from source, use the same Python as the app. For a separate data folder, put `--data "path to folder"` before `list` and before the action in each command below.
2. Choose a service. Cloudflare and Google Public DNS answer without filtering. Quad9 can block harmful sites. The service sees the names you ask for. To find the VPN server itself and get its ECH settings, the app may contact this service directly over an encrypted connection. It can then see your regular IP address.
3. For example, run `python -m proxy_workbench.network.dns.guard on cloudflare --protocol doh`. You can replace `cloudflare` with `google` or `quad9`. Start with `doh` (HTTPS). The list also includes `dot` (TLS), `doh3` (HTTP/3) and, for Quad9, `doq` (QUIC). The last two need a VPN server that supports UDP. Preliminary checks of public server addresses use HTTPS or TLS from the same service.
4. Reconnect. The VPN has backup addresses at the same service. If none answer, it does not switch to your provider's unencrypted DNS. Some sites may stop opening.
5. Open **Internet → Speed and cleanliness** and look at **Leaks**. The app asks for random names under bash.ws and shows which resolvers contacted it. A VPN server may also look up names that apps pass to it. “Not all was checked” means some answers were missing. [More about the check](speed-and-cleanliness.md).

Run `python -m proxy_workbench.network.dns.guard status` to see your saved choice. To undo it, run `python -m proxy_workbench.network.dns.guard off` and reconnect.

### What the choice covers

- **Whole computer.** While VPN protection is active, it captures ordinary DNS over IPv4 and IPv6. The rules against unencrypted DNS stay in place during a server change or a lost connection. Finding nearby devices by name over mDNS, LLMNR or NetBIOS may stop working.
- **System proxy.** Only requests apps send through the proxy are covered. An app that looks up addresses itself can still ask your provider. Choose whole-computer mode or turn on system DNS encryption separately below.
- **Browser.** Inside the connection, the app stops requests to known browser DNS endpoints and names with detected local search suffixes. In the desktop VPN, the app suppresses HTTPS and SVCB records for the bash.ws leak check. In exported sing-box profiles, it suppresses them for sites too (except a server's own ECH lookup), which may prevent ECH from hiding a site name. A custom browser resolver on another site can look like ordinary HTTPS. To use your chosen service, turn off separate DNS in your browser.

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
