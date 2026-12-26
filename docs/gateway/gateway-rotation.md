# Change the address of the gateway

[Русский](gateway-rotation.ru.md)

Keep [one address in your program](../start/one-address.md) and change the IP that sites see. Choose the steps for the connection you use.

## See how often the gateway changes proxies

1. Open Proxy Workbench and choose **Gateway** on the left. In advanced mode, choose **Rotating Gateway**.
2. Open **More settings** if the settings are hidden.
3. Find **Change the exit automatically** under **Change of address and ports**.
4. Read the line below **Save settings** while automatic changes are running. **Changes**, **refusals** and **resting now** are totals. **Free**, **My own** and **Paid** show connections for each group in use.

The counters show no sites. With HTTPS the gateway sees broken connections but cannot read a refusal on the page. **Change now** closes open connections and drops the current exit.

When strangers run the proxies or servers, never enter passwords or use online banking through them.

## Ask my mobile proxy provider for a new IP

1. Open a terminal on the computer where you run Proxy Workbench. Use the Python environment where it is installed for all commands below.
2. Run `python -m proxy_workbench unblock address save --method GET --interval 60`. Use the provider’s method (`GET`, `POST`, `PUT` or `PATCH`) and pause in seconds.
3. Paste the provider’s HTTPS link at **The change link:**. Keep it private like a password.
4. Run `python -m proxy_workbench unblock address change` while connected through that proxy.
5. Type `y` if you can interrupt connections through it. The app calls the saved link and compares the IP before and after.

To remove the link, run `python -m proxy_workbench unblock address forget`.

## Reconnect my modem, Android phone or router

1. Open a terminal on the computer that uses the device for internet access.
2. Find your device below. For Android, connect the phone by USB with USB debugging on and allow this computer to use ADB.
3. Run the command for your device with `preview` in place of `change`. For example, use `python -m proxy_workbench unblock modem preview android`.
4. Check what may stop working and for how long. Everyone on a router may lose internet access.
5. Run the matching command below. Add `--allow-main` only if the app sees no other route and you can lose your only connection.
6. Type `y` at **Reconnect?**. The app compares the computer’s public IP before and after, outside the Proxy Workbench connection.

- **ModemManager.** `python -m proxy_workbench unblock modem change modemmanager`. To select a modem, add `--modem NUMBER` with its number.
- **HiLink.** `python -m proxy_workbench unblock modem change hilink`.
- **ZTE.** `python -m proxy_workbench unblock modem change zte`.
- **Android.** `python -m proxy_workbench unblock modem change android` switches mobile data off and on. For several phones, add `--serial SERIAL` with the phone’s serial number.
- **Keenetic.** `python -m proxy_workbench unblock modem change keenetic --interface UsbLte0 --ask-password`.
- **OpenWrt.** `python -m proxy_workbench unblock modem change openwrt --interface wan --ask-password`.

Replace `UsbLte0` or `wan` with the interface name on your router. For a device with a web page, use `--url URL` for its own page and `--ask-password` to enter a password privately. Use the same options for both commands.

## Find my cloud server and check the cost

1. Open a terminal on the computer running Proxy Workbench.
2. Run `python -m proxy_workbench unblock cloud token --provider hetzner`. Replace `hetzner` throughout with your provider, one of `hetzner`, `digitalocean`, `vultr`, `lightsail` or `scaleway`. For Lightsail, add `--key-id ID` with your access key ID.
3. Enter the API secret at **The API access key:**. The app saves it in the system keyring.
4. Run `python -m proxy_workbench unblock cloud servers --provider hetzner`. For Lightsail or Scaleway, add `--place PLACE` here and on preview, change and recovery. Use the Lightsail region or Scaleway zone.
5. Find the running server’s ID beside its name and IP addresses.
6. Run `python -m proxy_workbench unblock cloud preview --provider hetzner --server ID --keep-old` with that ID. If there are several addresses, add `--address 192.0.2.1` with the actual old IP.
7. Check how many addresses may be created, the quoted rate and any warnings about deletion, a restart or setup inside the server. If you see **the price is unknown**, check the provider’s rates first.

The preview changes nothing. To remove saved access from the keyring later, run `python -m proxy_workbench unblock cloud token --provider hetzner --forget`.

## Give my cloud server a new IP

1. Open a terminal on the same computer.
2. Run `python -m proxy_workbench unblock cloud rotate --provider hetzner --server ID --keep-old` with the same provider, server and options as in the preview.
3. Read the plan again. Keeping an old address may cost money. A dynamic address can be lost even with `--keep-old`. To release an old address where possible, omit that option from both commands and preview again first.
4. Type `y` at **Change the address?** only if you accept the charges and interruptions.
5. Check the active IP and any addresses still billed in the provider’s panel, even if the change failed.

## Finish an interrupted cloud change

1. Open a terminal on the computer where you started the change.
2. Run `python -m proxy_workbench unblock cloud unfinished` to see record IDs and providers.
3. Run `python -m proxy_workbench unblock cloud recover --provider hetzner` with the original provider and, where needed, the same `--place PLACE`.
4. Type `y` only if you accept deletion of extra addresses. Recovery covers all matching records. It keeps a completed switch or tries to restore the old IP.
5. Compare the server’s active IP in the provider’s panel with your saved connections. Recovery does not update those connections.
6. If a record cannot be recovered, settle any remaining charges and addresses in the panel first. Only then close the record with `python -m proxy_workbench unblock cloud unfinished --forget ID`, using the record ID.

## Find another CDN address for a saved connection

1. Open a terminal on the computer with the saved connection.
2. Run `python -m proxy_workbench unblock list` to find the key ID. The check supports TLS with VLESS, VMess or Trojan over WebSocket or gRPC, and VLESS over XHTTP.
3. Run `python -m proxy_workbench unblock cdn ID` with that ID. The app checks 200 addresses by default and lists working ones with response times.
4. To save a second key, run `python -m proxy_workbench unblock cdn ID --add`. This checks again and takes the first working address in the new results. The original key stays.

If the key hides the site name, the check stops. Add `--reveal-name` only if you accept that the network can see the name during the check.

## Retry on errors, rotate free exits and save paid traffic

Automatic exit switching is off until you turn it on. When you turn it off again, the gateway returns to its normal single-attempt path.

- **Retry on safe requests only.** When switching is enabled, the gateway repeats a request through another proxy after a broken connection, `403`, `407` (with `on_proxy_auth: true` or `407` in `on_status`), `429` or `503`. It repeats only body-free `GET`, `HEAD` and `OPTIONS` requests, and only before any response bytes or interim `1xx` headers leave for the client. `POST`, `PUT`, `DELETE` and requests with a body are never repeated.
- **Free rotating address.** Set `interval` (in `seconds` or `requests`) with `tiers: ["public"]` to rotate through free proxies without paying.
- **Paid fallback with a daily cap and savings counter.** With `tiers: ["public", "paid"]` and a daily `budget` (`megabytes` and/or `requests`), the gateway tries free proxies first and uses the paid tier only after they fail. The paid tier stays closed without a daily budget. `rotation.snapshot()` includes a `savings` summary (`free_bytes`, `free_requests`, `paid_bytes`, `paid_requests`, `media_blocked_paid`, `saved_ratio`). `rotation.paid_events()` lists recent paid uses with time, cause, method and bytes only, without site names, addresses or logins.
- **Keep media off paid proxies.** Set `skip_paid_media: true` (and optional exact `media_domains`) to stop images, video, audio and fonts from escalating to the paid tier. See [media-budget](media-budget.md) for what encryption hides.

## If it did not work

- **The gateway is not running. The settings will work once it starts.** Turn on **Local gateway**.
- **It is necessary to wait**. Wait the number of seconds shown before asking for another IP.
- **The operator gave the same address**. The device reconnected. Your provider may assign the same IP again.
- **The check does not go through this device**. Check that the computer uses this device for internet access before comparing IPs again.
- **No address answered.** Check the saved key and try again with another key for the CDN.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
