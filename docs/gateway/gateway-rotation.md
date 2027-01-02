# Change the address of the gateway

[Русский](gateway-rotation.ru.md)

Keep [one address in your program](../start/one-address.md) and change the IP that sites see. Choose the steps for the connection you use.

## See how often the gateway changes proxies

1. Open Proxy Workbench and choose **Gateway** in the left menu. If you see **Off**, turn on the switch beside it. In the advanced view, choose **Rotating Gateway** and press **Start rotating proxy** under **Connection path** if it is stopped.
2. Open **More settings** if the settings are hidden.
3. Find **Change the exit automatically** under **Change of address and ports**. If it is off, tick **Turn on automatic change** and press **Save settings**.
4. Read the line below **Save settings** while automatic changes are running. **Changes** and **refusals** are totals since automatic change started; **resting now** is how many site-exit pairs are paused right now. **Free**, **My own** and **Paid** show connections for each group in use. With a paid daily limit, **Paid today** also appears there.

The counters show no sites. With HTTPS the gateway sees broken connections but cannot read a refusal on the page. While automatic change is active, **Change now** closes open connections and drops the current exit.

When strangers run the proxies or servers, never enter passwords or use online banking through them.

## Ask my mobile proxy provider for a new IP

1. Open a terminal on the computer where you run Proxy Workbench. Use the Python environment where it is installed for all commands below.
2. Run `python -m proxy_workbench unblock address save --method GET --interval 60`. Use the provider’s method (`GET`, `POST`, `PUT` or `PATCH`) and pause in seconds.
3. Paste the provider’s HTTPS link at **The change link:** (the text is hidden as you paste). Keep it private like a password.
4. Make sure Proxy Workbench is connected through that mobile proxy on the **Internet** (`unblock`) connection, then run `python -m proxy_workbench unblock address change`. (If the **Internet** connection is off, the IP check runs directly instead of through the proxy.)
5. Type `y` at **Connections through this proxy will break. Change the address?** if you can interrupt connections through it. The app calls the saved link and compares the IP before and after.

To remove the link, run `python -m proxy_workbench unblock address forget`. For a mobile proxy stored in **My proxies** that uses a `GET` change link with the rotating gateway, you can also save and run the link in the app under **Change the exit automatically** → **Mobile proxy: link that changes the address** (**Save the link** and **Get a new address**).

## Reconnect my modem, Android phone or router

1. Open a terminal on the computer that uses the device for internet access.
2. Find your device below. For Android, install `adb`, connect the phone by USB with USB debugging on and allow this computer to use ADB.
3. Run the command for your device with `preview` in place of `change`. For example, use `python -m proxy_workbench unblock modem preview android`.
4. Check what may stop working and for how long. Everyone on a router may lose internet access.
5. Run the matching command below. Add `--allow-main` only if the app sees no other route and you can lose your only connection.
6. Type `y` at **Reconnect?**. The app compares the computer’s public IP before and after directly (outside the Proxy Workbench proxy; turn off the whole-computer VPN first if it is on).

- **ModemManager (Linux).** `python -m proxy_workbench unblock modem change modemmanager`. To select a modem, add `--modem NUMBER` with its number.
- **HiLink.** `python -m proxy_workbench unblock modem change hilink`.
- **ZTE.** `python -m proxy_workbench unblock modem change zte`.
- **Android.** `python -m proxy_workbench unblock modem change android` switches mobile data off and on. For several phones, add `--serial SERIAL` with the phone’s serial number.
- **Keenetic.** `python -m proxy_workbench unblock modem change keenetic --interface UsbLte0 --ask-password`.
- **OpenWrt.** `python -m proxy_workbench unblock modem change openwrt --interface wan --ask-password`.

Replace `UsbLte0` or `wan` with the interface name on your router. For a device with a web page, use `--url URL` for its own page, `--username` if the login differs from the default, and `--ask-password` to enter a password privately. Use the same options for both commands.

## Find my cloud server and check the cost

1. Open a terminal on the computer running Proxy Workbench. Cloud IP replacement works with **IPv4** addresses.
2. Run `python -m proxy_workbench unblock cloud token --provider hetzner`. Replace `hetzner` throughout with your provider, one of `hetzner`, `digitalocean`, `vultr`, `lightsail` or `scaleway`. For Lightsail, add `--key-id ID` with your access key ID.
3. Enter the API secret at **The API access key:**. The app saves it in the system keyring.
4. Run `python -m proxy_workbench unblock cloud servers --provider hetzner`. For Lightsail or Scaleway, add `--place PLACE` here and on preview, change and recovery. Use the Lightsail region or Scaleway zone.
5. Find your server’s ID beside its name and IPv4 addresses. Make sure the server is running (the list does not show power state).
6. Run `python -m proxy_workbench unblock cloud preview --provider hetzner --server ID --keep-old` with that ID. If there are several addresses, add `--address 192.0.2.1` with the actual old IP.
7. Check how many addresses may be created, the quoted rate and any warnings about deletion, a restart or setup inside the server. If you see **the price is unknown**, check the provider’s rates first.

The preview changes nothing. To remove saved access from the keyring later, run `python -m proxy_workbench unblock cloud token --provider hetzner --forget`.

## Give my cloud server a new IP

1. Open a terminal on the same computer.
2. Run `python -m proxy_workbench unblock cloud rotate --provider hetzner --server ID --keep-old` with the same provider, server and options as in the preview.
3. Read the plan again. Keeping an old address may cost money. A dynamic address can be lost even with `--keep-old`. To release an old address where possible, omit that option from both commands and preview again first.
4. Type `y` at **Change the address?** only if you accept the charges and interruptions.
5. Check the active IP and any addresses still billed in the provider’s panel, even if the change failed.

By default the app allows up to 3 cloud address changes per 24 hours, and the provider API must be reachable without going through the server you are changing. When the server moves to a new IP, Proxy Workbench automatically adds updated copies of your saved keys that used the old IP and turns the old entries off.

## Finish an interrupted cloud change

1. Open a terminal on the computer where you started the change.
2. Run `python -m proxy_workbench unblock cloud unfinished` to see record IDs and providers.
3. Run `python -m proxy_workbench unblock cloud recover --provider hetzner` with the original provider and, where needed, the same `--place PLACE`.
4. Type `y` only if you accept deletion of extra addresses. Recovery covers all matching records. It keeps a completed switch or tries to restore the old IP.
5. Compare the server’s active IP in the provider’s panel with your saved connections. Recovery does not update those connections (even if the terminal output mentions updated keys).
6. If a record cannot be recovered, settle any remaining charges and addresses in the panel first. Only then close the record with `python -m proxy_workbench unblock cloud unfinished --forget ID`, using the record ID.

## Find another CDN address for a saved connection

1. Open a terminal on the computer with the saved connection.
2. Run `python -m proxy_workbench unblock list` to find the key ID. The check supports TLS with a domain name for VLESS, VMess or Trojan over WebSocket or gRPC, and VLESS over XHTTP (not `h3`/QUIC).
3. Run `python -m proxy_workbench unblock cdn ID` with that ID. By default the app checks up to 200 addresses from built-in Cloudflare ranges (or Fastly if the key already uses a Fastly IP), stopping once it finds 10 working ones, and lists them with response times.
4. To save a second key, run `python -m proxy_workbench unblock cdn ID --add`. This checks again and takes the first working address in the new results. The original key stays.

If the key hides the site name, the check stops. Add `--reveal-name` only if you accept that the network can see the name during the check.

## Retry on errors, rotate free exits and save paid traffic

In the command line and Python API, automatic exit switching is off until you turn it on. In the app, if you already have working proxies of your own and have not saved a choice yet, it starts on using only your own proxies. When you turn it off, the gateway stops repeating refused HTTP requests and returns to normal proxy rotation. The field names below apply to the rotation policy in JSON or Python.

- **Retry on safe requests only.** When switching is enabled, the gateway repeats a request through another proxy after a broken connection, `403`, `407` (with `on_proxy_auth: true` or `407` in `on_status`), `429` or `503`. It repeats only body-free `GET`, `HEAD` and `OPTIONS` requests, and only before any response bytes or interim `1xx` headers leave for the client. `POST`, `PUT`, `DELETE` and requests with a body are never repeated.
- **Free rotating address.** Set `interval` (in `seconds` or `requests`) with `tiers: ["public"]` to rotate through free proxies without paying.
- **Paid fallback with a daily cap and savings counter.** With `tiers: ["public", "paid"]` and a daily `budget` (`megabytes` and/or `requests`), the gateway tries free proxies first and uses the paid tier only after they fail. The paid tier stays closed without a daily budget. `rotation.snapshot()` includes a `savings` summary (`free_bytes`, `free_requests`, `paid_bytes`, `paid_requests`, `media_blocked_paid`, `saved_ratio`). `rotation.paid_events()` lists recent paid uses with time, cause, method and bytes only, without site names, addresses or logins.
- **Keep media off paid proxies.** Set `skip_paid_media: true` (and optional exact `media_domains`) to stop images, video, audio and fonts from escalating to the paid tier. These two fields are not in the app’s **Change the exit automatically** form or CLI `--auto-change`; pressing **Save settings** in the app resets them. See [media-budget](media-budget.md) for what encryption hides.

## If it did not work

- **The gateway is not running. The settings will work once it starts.** Turn on the switch beside **Off** at the top of **Gateway** (in advanced mode, press **Start rotating proxy**).
- **It is necessary to wait**. Wait the number of seconds shown before asking for another IP.
- **The operator gave the same address**. The device reconnected. Your provider may assign the same IP again.
- **The check does not go through this device**. Check that the computer uses this device for internet access before comparing IPs again.
- **No address answered.** Check the saved key (the built-in ranges cover Cloudflare, or Fastly when the key already uses a Fastly IP) and try again with another key for that CDN.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
