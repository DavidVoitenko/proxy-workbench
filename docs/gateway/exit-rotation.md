# Change the exit automatically

[Русский](exit-rotation.ru.md)

The rotating gateway can leave an address that a site refuses and send the next connection through another proxy.

**Your own proxies come first.** While you have working proxies of your own and have not saved a choice here, the gateway uses only them, each new connection through the next one. Free proxies of strangers join only when you choose them in the order, or when you switch the automatic change off: then the gateway uses only the free ones, and the page says so. Without own proxies the automatic change is off, and the gateway uses the free ones it has checked.

**With HTTPS the gateway cannot see the page.** It notices only a broken connection. When a site shows a refusal, press **Change now** yourself. Refusals 403, 429 and 503 are noticed only on plain HTTP.

## In the app

Open **Rotating Gateway → Change the exit automatically**.

1. Tick **Turn on automatic change**.
2. Choose the reasons: a refusal of the site, a connection error, or every N seconds.
3. List the sites. An empty field means every site.
4. Set the pause: how long a site does not get the same exit again.
5. Choose the order of proxies from the list: **My own**, **My own → Free**, **My own → Paid**, **Free**, **Free → My own**, **Free → My own → Paid**, or **Paid**. The next group is used only when the previous one did not help.
6. Press **Save settings**. They are kept after a restart.

**Change now** drops the current exit and closes the open connections, because a browser keeps using its old tunnel. The counters below show total changes, total refusals, how many exits are resting now, connections of each group, and today's paid usage when a paid limit is active. They never show sites or addresses. (Per-group refusal counts are returned only in the gateway's JSON status, not on this line.)

### Your own and paid proxies

Own proxies come from **My proxies** and from the servers you added on the **Internet** page, with their logins. You do not have to paste them twice. A proxy from the Internet page that failed its last check waits until it works again. If all of them failed, the gateway tries them all. The same goes for **My proxies** that worked in the last 30 days: when they fall silent or their term ends, the gateway does not change over to free ones by itself.

When you choose only your own proxies and none can be used now, the gateway refuses the connection. It never takes a free proxy instead.

For paid proxies, fill in the **Provider** field in **My proxies**. Then choose an order that includes **Paid** under **Order of proxies** — the paid provider checkboxes and daily-limit fields appear only then. Tick the paid providers and set a daily limit in megabytes or connections. The day starts at 00:00 UTC, and the count survives a restart.

An own proxy is left out when it has expired, its password cannot be read now or it has a traffic limit of its own, which this port cannot count. If you open the encrypted file later, its proxies join by themselves in a few seconds.

When the gateway is shared with your home network, the other devices use these proxies too.

### Mobile proxy

Under **Mobile proxy: link that changes the address**, choose your proxy in **My proxy** (only proxies from **My proxies** are listed here, not servers added on the **Internet** page), paste the provider's link into **Link from the provider**, adjust **Pause between requests, seconds** (60 by default), and press **Save the link**. An `http://` link travels unencrypted, so the app asks you to confirm before saving. After a refusal the app calls the link and checks that sites really see another address. Saved proxies appear below with **Get a new address**, which does the same at once, and **Delete**. The link works like a password: it is stored in `rotation-links.json` in your data folder, readable only by you, and is not shown again.

## From the command line

```sh
proxy-workbench gateway --data ./my-run --auto-change \
    --change-for "*.shop.example" --change-every 600 \
    --own-exits own.txt --paid-exits paid.txt --paid-daily-mb 500
```

| Option | Meaning |
| --- | --- |
| `--auto-change` | The switch. Without it the other options are refused |
| `--change-for HOST` | Only this site, repeatable |
| `--change-on CODES` | Replies that change the exit, `403,429,503` by default, or `none` |
| `--change-text TEXT` | A text on an HTTP page that means a refusal |
| `--change-every SECONDS` | Change on a schedule as well |
| `--change-pause SECONDS` | Pause before the same exit returns, 300 by default |
| `--exit-order TIERS` | For example `personal,public`. By default free, own and paid, as far as you gave files for them |
| `--own-exits FILE`, `--paid-exits FILE` | One `scheme://user:password@host:port` per line |
| `--paid-daily-mb MB`, `--paid-daily-requests N` | Daily limit of paid proxies. One of them is required |
| `--mobile-links FILE` | Lines `proxy link pause`. An `http://` link travels unencrypted |

Change the exit now, for one site or for all:

```sh
curl -d '{"host":"shop.example","close":true}' http://127.0.0.1:8899/rotate
curl -d '{"close":true}' http://127.0.0.1:8899/rotate
```

With a gateway password add `-u workbench:PASSWORD`.

The paid count is shared inside one process only. If the app and a separate gateway use the same data folder at the same time, together they can exceed the limit.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
