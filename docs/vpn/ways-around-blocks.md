# Ways around blocks
[Русский](ways-around-blocks.ru.md)

If a site or Telegram will not open on your computer, try a local proxy first. If you need a server, you can use Tor, Cloudflare WARP, Psiphon or a tunnel of your own.

In Proxy Workbench Desktop, open **Internet** (on first launch, choose **Open blocked sites**; otherwise choose **Internet** on the left, or at the bottom of a narrow window). Then open **All ways and settings** at the bottom of the page. If that link is hidden, press **Full view** at the top first.

## Open a site in one app without a server

1. In **All ways and settings**, open **Free ways: without a server, Telegram** → **Open a site without a server**.
2. Enter the site name, for example `example.org`, in **Site address**.
3. Press **Find a way**. If the site already opens directly, the app does not start a local proxy.
4. When a local proxy starts, press **Copy address**.
5. Paste the address into the proxy settings of your browser or other app. The same port accepts HTTP and SOCKS5 (TCP only).
6. Open the site in that app.

This can help when the network recognizes the site by name. The site still sees your IP address. If protection that hides your address is on, the app asks you to confirm before checking or opening the site directly. Keep Proxy Workbench running. When you finish, remove the proxy from the other app before pressing **Turn off**.

## Read Telegram messages on this computer

1. In **All ways and settings**, open **Free ways: without a server, Telegram** → **Telegram**.
2. Press **Turn on for Telegram**.
3. Press **Open in Telegram**.
4. Confirm the local proxy in Telegram.

**Copy link** gives you the same link if Telegram does not open. Keep it private. It contains the proxy secret. Leave Proxy Workbench running and turn the proxy on again after each restart.

## Connect through Tor when the direct route is blocked

1. In **All ways and settings**, open **For experienced people** → **Tor**.
2. If the app cannot find Tor, press **Download Tor**.
3. Pick an **Exit country** or leave **Any**.
4. If your network blocks Tor, paste the full bridge lines under **Tor is blocked here too**, one per line.
5. Press **Turn on**. Wait until Tor is ready.
6. Close the **Tor** window, open **For experienced people** → **My servers**, and press **Use** next to **Tor**.

Tor is free and hides your IP from sites, but it is slow, does not carry UDP and some sites refuse visitors from Tor.

Two more options are available in a local Desktop session. Send each JSON body (`Content-Type: application/json`) to `POST /api/unblock` on the local Desktop address (`http://127.0.0.1:<port>`) with the session’s `X-Workbench-Session` and `X-Workbench-Request: gui` headers, plus `Origin: http://127.0.0.1:<port>` and the same-origin Fetch headers (`Sec-Fetch-Site: same-origin`, `Sec-Fetch-Mode: same-origin`, `Sec-Fetch-Dest: empty`); a browser `fetch()` from the Desktop page adds `Origin` and `Sec-Fetch-*` automatically. For a reply with a `job` ID, request `{"action":"state"}` until the matching entry in `jobs` shows `state` as `done` or reports an error.

- **Get bridges from the Tor Project.** Send `{"action":"tor.bridges","country":"XX"}`. Replace `XX` with the two-letter code of the country you are connecting from. The app saves the bridges. Once the job finishes successfully and Tor is off, send `{"action":"tor.start","bridges":"saved"}`.
- **Ask for a new circuit.** When Tor is ready, send `{"action":"tor.identity"}`. It returns a `job` ID, and Tor honours at most one new-circuit request every 10 seconds. Only new connections use new circuits. The exit IP may stay the same.

## Get a Cloudflare WARP key for this computer

1. In **All ways and settings**, open **For experienced people** → **Cloudflare WARP**.
2. Press **Read the terms**. When you register directly (not through another server), Cloudflare can see your real IP address.
3. If you agree, tick **I accept the Cloudflare terms**.
4. Press **Get a key**. Under usual protection, the app registers this computer once, looks for a working WARP address and adds **WARP** to your list.
5. To use that key, close the WARP window, open **For experienced people** → **My servers**, and press **Use** next to **WARP**.

If **Always hide my address** or a stricter protection level (Sealed, Double or Tor) is on, the app registers the account through a server for sealed protection and does not add a standalone **WARP** key to **My servers**.

## Use my copy of Psiphon

1. In **All ways and settings**, open **Free ways: without a server, Telegram** → **Psiphon**.
2. Under **Full path to the program**, enter the path or press **Choose…** to select your Psiphon console client.
3. Under **Full path to its settings file**, select the JSON file for that client (it must include `PropagationChannelId` and `SponsorId`).
4. Pick an **Exit country** if you want one.
5. Press **Turn on** (it becomes active once both paths are filled or remembered from a previous start).
6. When the client is ready, press **Connect**.

If the app shows a SHA-256 checksum after step 5, compare it with the one published by the authors. Press **They are the same, start** only if they match. Psiphon carries TCP only.

Never enter passwords or use online banking through servers or proxies run by strangers.

## Prepare my server for a DNS tunnel

1. In **All ways and settings**, open **For experienced people** → **Tunnels for strictly closed networks** → **Through site name lookups (DNS)**.
2. In **Domain of the tunnel**, enter a subdomain you control, such as `t.example.org`.
3. Under **Key of the server behind the tunnel**, choose the key for the TCP service at the far end. For a plain SOCKS5 server without a login, choose **None, a plain SOCKS server**.
4. Open **How to prepare the server**.
5. Enter the server’s public IP address in **Server address**.
6. Press **Show the steps**.

The app shows DNS records, commands and files for Debian or Ubuntu. You have to apply them yourself. The plan points to an existing service on the server. Check its port before you start. Save the public key that the setup prints. The `# Remove` section is only for taking the tunnel down.

To check DNS servers from a terminal, run `proxy-workbench unblock tunnel resolvers t.example.org` with your own subdomain. The best results come first. `ok` means the tunnel server answered. With `no_tunnel_server`, long names and TXT queries got through, but the test saw no reply from dnstt.

## Connect through my DNS tunnel

1. In **All ways and settings**, open **For experienced people** → **Tunnels for strictly closed networks** → **Through site name lookups (DNS)**.
2. Enter the same subdomain in **Domain of the tunnel**.
3. Paste the 64 hexadecimal characters from dnstt into **Public key of your server**.
4. Under **Full path to the program**, enter the path or press **Choose…** to select `dnstt-client`. The choice under **Key of the server behind the tunnel** must match your setup.
5. Press **Turn on**. The app tries the first DNS server that passes the query checks.
6. When the tunnel is ready, press **Connect**.

If a checksum appears, press **They are the same, start** only after you verify the SHA-256 of your client. This tunnel carries TCP only and can be slow.

## Use my call server where calls still work

1. In **All ways and settings**, open **For experienced people** → **Tunnels for strictly closed networks** → **Through a server for calls (TURN)**.
2. In **Address of the call server**, enter your TURN address, such as `turn:example.org:3478`.
3. Under **Server**, choose an existing WireGuard, Hysteria 2 or TUIC key.
4. Fill in **User** and **Password** with your TURN account details.
5. Press **Turn on**.
6. When the relay is ready, press **Connect**.

TURN relays UDP traffic for the key you chose. While TURN is on, it adds a temporary copy (`… · TURN`) to the list and leaves the original key unchanged.

## If it did not work

- **No way worked for this site. It needs a server.** Try Tor or WARP.
- **These bridges do not work. Get new ones and paste them in full.** Check that each bridge takes up one line.
- **The settings file does not fit. Take the one that belongs to your copy of Psiphon.** Select the client’s JSON file in the second field.
- **Name lookups of this kind do not get through this network. Try another network or another way.** If calls work, try TURN.
- **The call server did not accept this. Check its address, the user and the password.** Keep the login and password out of the TURN address.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
