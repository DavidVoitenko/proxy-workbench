# Many proxies of your own

[Русский](own-proxies.ru.md)

For people who bought a list of proxies or run several servers. Everything here uses only your own servers. Where servers of strangers can take part, the text says so.

## Add the whole list

Open **Internet → I have my own proxy** (on a fresh start, paste directly into the field on **Internet**), paste all lines at once as the seller gave them, and press **Check and connect** (or open **What else fits → Add only** to save without connecting). For lines without a protocol, the app asks each proxy for its kind (SOCKS4 is skipped; if a proxy's kind stays unclear, the app asks you to choose it).

If your proxies are already stored in **Sources → My proxies**, stay in **Internet → I have my own proxy**, expand **What else fits**, select **All (N)** under **Or take them from “My proxies”** and press **Check and connect** (unlock the password store on **Sources → My proxies** first if it is locked). Every active row is checked, not only the first 200, and the page shows how many work.

A connection made from a list longer than 200 keeps about 30 working servers ready and takes others from the list when they are needed.

## Change the address every N minutes

Open **Internet → All ways and settings → Get another IP address**, set the minutes (from 1 to 1440) next to **Change the address every** and press **Turn on**.

- The connection moves to the next of your servers that works. Servers that failed their check are skipped.
- Connections that are still open get a few seconds to finish, then they close. A download may break off.
- Servers of strangers are used in turn only when no server of your own works and you have allowed them.
- The address stays when only one server works, when you chose one constant server, when you set two servers in a row (double protection), when sealed protection or Tor is on, and when sites open without a server. The page names the reason.
- The choice is kept after a restart. **Turn off** leaves the present address in place.

For scripts that need a new address for each connection use the [rotating gateway](../gateway/exit-rotation.md).

## Separate address for a browser profile

For several accounts, each with an address of its own. Open **Internet → All ways and settings → Get another IP address**, press the arrow at the top left (this opens **Servers and settings**) and then **Separate address for a browser profile**. Choose your server and press **Give it an address**. The app opens a port such as `127.0.0.1:19101` that always goes out through this one server. There can be 20 of them.

- **Open a browser** starts Chrome, Chromium or Edge in a window with its own folder and this address. Accounts and cookies of that window stay apart from your usual browser and are kept for the next time, in the folder `unblock/browsers` of the app data. **Remove** closes the port and leaves this folder, so delete it yourself if you no longer need the accounts.
- In your own browser enter the address as an HTTP proxy. It needs no login, also when the proxy itself has one. Firefox has this setting in each profile. Chrome uses the settings of the computer for all its profiles, so take **Open a browser** there.
- If the server stops working or you delete it, sites do not open in this profile. Another address is never used instead.
- The proxy has ended, or you have bought another one: add the new one, press **Change the server** at the address, choose the new server and press **Save**. The port, the window and its accounts stay, and sites see another address. A corrected password of a proxy that never worked needs no step here.
- The port number stays the same after a restart. If another program has taken it, the page says so, and the app waits for it.
- After **Remove** the number does not go to another server, so a profile that still has it opens no sites instead of showing the address of another account. The same server gets its number back.
- While the app is closed, sites do not open in these profiles.

**Calls on sites (WebRTC)** can show your real address in your own browser. The window opened from the app is told not to send such data past the proxy.

Programs on this computer can use these ports without a password. Other devices cannot reach them.

## Check by the clock

Open **Internet → All ways and settings → Get another IP address**, press the arrow at the top left (this opens **Servers and settings**) and then **Check my proxies by the clock**. In the advanced mode the same card is at the top of **Pools & Schedules** (**Pools and schedules**). Set how often to check (from 10 to 1440 minutes) and the smallest number that should work, then press **Turn on**. The first check starts at once.

- Your proxies from the Internet page and from **My proxies** are checked. Keys of other kinds are not.
- When fewer work than you set, a message appears on the screen of this computer. The silent ones are asked a second time before that. The next message comes when enough work again, or when none is left. If you have fewer proxies than you set, the message comes when one of them stops working. If this computer cannot show system notifications, the page says so and shows the result right in the card.
- Without internet the app says nothing about your proxies and tries again in five minutes.
- It works while the app is running. Nothing is sent to a phone or by e-mail.
- Proxies whose password cannot be read now and SOCKS4 are not checked. The page shows how many.

Each check opens a small test page through every proxy. If you pay for traffic, choose a longer interval.

## A report for the provider

To share the results without logins or passwords, save a `checker.check_list`, `purchase-claim/1` or `purchase-history/1` JSON report (up to 2 MB). Run locally:

```sh
python -m proxy_workbench.proxies.providers.seller_report --input report.json --output report.html --lang en
```

Open the file and review it before sharing. Only add `--include-addresses` if you want public proxy addresses in a check report. Omit the option for a new copy without addresses. The command sends nothing.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
