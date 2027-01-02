# Tor and WARP: when the quick ways are closed

[Русский](tor-and-warp.ru.md)

In versions newer than 4.0.0 the **Connect** button on a computer has two more ways. It tries them by itself after everything faster has failed. Each one needs your yes once.

## What the button does, in this order

1. Your own servers and proxies.
2. Free servers, if you agreed to them. First a few of every kind at once. Then mostly those that come through in your network.
3. The bypass without a server.
4. Cloudflare WARP, if you accepted the terms of Cloudflare.
5. Free proxies (and the saved reserve when the network state is unclear; where only approved sites open, the reserve is tried right after your own servers).
6. The Tor network, if you agreed.

The app opens your sites through a way before it connects you. What worked in this network is remembered on this computer, and the next search starts with it (your own working keys still come first, and before Tor the quick ways still get a short turn).

## Allow them

When you press **Connect** for the first time without your own keys, the question about free servers includes Tor: pressing **Got it, connect** allows both. Cloudflare WARP has terms of its own, so it is not enabled in that first question and its tick is never set for you.

If nothing works (or if you agreed to free servers in an older version), the app offers **Try Tor and WARP**. That window shows the tick for Cloudflare WARP (and the button **Try them** if free servers are already allowed).

To turn either one on or off at any time, open **All ways and settings → Choose which sites go through the connection**, change the ticks **Use Tor when everything faster is closed** and **Try Cloudflare WARP when connecting**, and press **Save**.

## Tor

- **Free and slow.** Volunteers run it. Calls and games do not work through it, and some sites refuse visitors from Tor.
- **Nobody has to install anything.** The app downloads Tor from the Tor Project or a mirror, 19 to 34 MB depending on the computer, and checks the file. If you have a Tor of your own, it is used first.
- **In advance.** After your yes the app downloads Tor as soon as you are connected or your network is open. On the day when the network closes, it is already here. It does not connect to Tor until its turn comes.
- **Bridges.** They hide that you use Tor. The app asks the Tor Project which bridges work in your country and tries them in the recommended order (obfs4, WebTunnel, Snowflake, meek). If the Tor Project cannot be asked, it takes the public bridges that come with Tor. Without a bridge it connects only where the Tor Project says that none is needed, or if your own Tor has no program for them.
- **Your network can still notice Tor.** If that is dangerous where you are, choose **Only without other people’s servers**.

The first connection usually takes from half a minute to two minutes. The page shows the percent.

To prepare Tor yourself (when it is not installed yet): **All ways and settings → For experienced people → Tor → Download Tor**.

## Cloudflare WARP

- WARP is a service of the company Cloudflare. [Its terms](https://www.cloudflare.com/application/terms/) apply between you and the company.
- After your yes the app registers this computer there and looks for an address of WARP that answers. It hides the beginning of the connection in several ways.
- Sites see an address of Cloudflare. **When WARP works alone, the company knows your real address and may tell its own sites**, so the app never uses it alone when you asked to hide yours. With [**Sealed** protection](double-protection.md) WARP stands behind a server, and Cloudflare sees the address of that server.
- Networks that block VPNs often block WARP too. Then the search goes on.

To delete the registration: `proxy-workbench unblock warp --forget`. If **Always hide my address** is on or the key was registered through a server, connect through a server first so Cloudflare does not see your real address.

## In a terminal

```sh
proxy-workbench unblock up --auto --agree --tor
proxy-workbench unblock up --auto --agree --tor --accept-warp-terms
proxy-workbench unblock tor --install --auto
```

`--accept-warp-terms` means that you have read and accept the terms of Cloudflare. The last command downloads Tor if needed, gives a local SOCKS5 address until you press `Ctrl+C`, and does not change your system network settings.

## What nobody can promise

There are four kinds of bridges, and which of them come through depends on your network. Where only approved sites open, bridges mostly fail too: [what helps there](../start/allowed-sites-only.md).

[Who sees your address](../privacy.md#open-internet)

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
