---
layout: guide
lang: en
title: "Open one port of your home computer from another city"
description: "Remote access to your home computer · WireGuard · moonlight"
entrance: open
order: 34.4
---

# Open one port of your home computer from another city

[Русский](home-pc-remote.ru.md)

| Preset | Allowed ports | What stays closed |
| --- | --- | --- |
| `desktop` | TCP `3389` (or a custom port, e.g. `5900` for VNC) | All other ports, home LAN, internet |
| `files` | TCP `22` (or a custom port, e.g. `445` for SMB) | All other ports, home LAN, internet |
| `single` | One port you choose (`tcp`, `udp`, or `both`) | All other ports, home LAN, internet |
| `moonlight` | TCP `47984, 47989, 48010`; UDP `47998, 47999, 48000` | All other ports, home LAN, internet |
| `steam_link` | TCP `27036`; UDP `27031, 27036` | All other ports, home LAN, internet |

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## Manage from the window

Open **Internet → All ways and settings → Home computer from another city** (or search for **Home computer** on the **Tools** page).

1. **Closed by default.** Until you review a preview and enable access, the app creates no storage file and opens no ports.
2. **Choose what to open:** desktop (`RDP · TCP 3389` or `VNC · TCP 5900`), files (`SFTP / SSH · TCP 22` or `SMB · TCP 445`), **Moonlight**, **Steam Link**, or one custom port (`TCP`, `UDP`, or both).
3. **Set a required expiry time.** Access cannot be enabled without a lifetime between 1 hour and 30 days (720 hours). Then the app revokes the device, and you take it out of WireGuard yourself (step 7).
4. **Review the preview.** Select **See what will change**, check the ports, lifetime, NAT note and what others can see (your provider sees the home address and the direct connection outside the current VPN, while traffic inside WireGuard stays encrypted). Then select **Enable access and get code**.
5. **Connect your second device.** Send the one-time code privately, or select **Prepare WireGuard profile** and import the `.conf` file (or QR code) in WireGuard on your second device. You can also redeem an existing one-time code from the terminal under **Activate an existing one-time code**.
6. **Close the other ports and start the tunnel at home.** Select **Profile for this computer**. First allow only the chosen ports for the addresses `10.66.0.0/24` in the firewall of this computer, then apply the profile in WireGuard. **WireGuard itself does not limit ports:** without this rule the second device sees everything that this computer opens to the network.
7. **Turn it off.** **Disconnect** revokes one device, **Turn off access** revokes all of them. A running WireGuard tunnel does not know about it. Turn it off, or apply the new profile for this computer. Do the same when the time runs out. The list shows which devices wait for activation and whose access is valid. Connections through WireGuard itself are not shown there, you see them in the WireGuard app.

Active protection modes (kill switch, Always hide, double protection or Tor) make the app refuse new access and stop its own session. Turn off a tunnel that you started in WireGuard there. Behind provider NAT direct incoming connections may fail; in that case use your own reachable relay (`HOST:PORT`).

## From the terminal

### 1. WireGuard · UDP 51820

Keep the home computer awake. Replace HOST with a reachable WireGuard address. Behind CGNAT you may need an existing relay (`--relay HOST:PORT` instead of `--endpoint`). Preview checks your inputs without opening ports or testing reachability. With no address, the default is local to this computer.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
```

### 2. CODE → WireGuard

On the same home computer and with the same data folder, replace CODE with the confirmation from the preview within two minutes. Run the two commands in order. Paste the one-time ticket when the second command waits for input. It expires after 15 minutes by default.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Send only the resulting client profile privately to the other device and import it in WireGuard. Keep the host profile from the next command on the home computer. Apply it there and limit access with your firewall before connecting. The commands prepare files. WireGuard, routing and port restrictions need separate setup. This direct connection runs outside the current VPN. Keep it off if that conflicts with your protection.

```sh
proxy-workbench peers wg-host
```

### 3. PEER_ID

Turn off the tunnel, look up the ID and replace PEER_ID. After revocation or expiry, apply the updated host profile or remove the peer in WireGuard. A previously imported copy stays active until updated.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
