# Tor and WARP: when the quick ways are closed

[Русский](tor-and-warp.ru.md)

In versions newer than 4.0.0 the **Connect** button on a computer has two more ways. It tries them by itself after everything faster has failed. Each one needs your yes once.

## What the button does, in this order

1. Your own servers and proxies.
2. Free servers, if you agreed to them. First a few of every kind at once. Then mostly those that come through in your network.
3. The bypass without a server.
4. Cloudflare WARP, if you accepted the terms of Cloudflare.
5. Free proxies, and in a network with limits the saved reserve.
6. The Tor network, if you agreed.

The app opens your sites through a way before it connects you. What worked in this network is remembered on this computer, and the next search starts with it.

## Allow them

The question about free servers names both. Tor belongs to the answer **Got it, connect**. WARP has a tick of its own, and it is never set for you.

If you agreed to free servers in an older version, the app connects as before. When nothing works, it offers **Try Tor and WARP**.

To change your mind, open **All ways and settings → Choose which sites go through the connection** and use the two ticks there.

## Tor

- **Free and slow.** Volunteers run it. Calls and games do not work through it, and some sites refuse visitors from Tor.
- **Nobody has to install anything.** The app downloads Tor from the Tor Project or a mirror, 19 to 34 MB depending on the computer, and checks the file. If you have a Tor of your own, it is used first.
- **In advance.** After your yes the app downloads Tor as soon as you are connected or your network is open. On the day when the network closes, it is already here. It does not connect to Tor until its turn comes.
- **Bridges.** They hide that you use Tor. The app asks the Tor Project which ones work in your country and tries them one kind after another: WebTunnel, Snowflake, obfs4. If the Tor Project cannot be asked, it takes the public ones that come with Tor. Without a bridge it connects only where the Tor Project says that none is needed, or if your own Tor has no program for them.
- **Your network can still notice Tor.** If that is dangerous where you are, choose **Only without other people’s servers**.

The first connection usually takes from half a minute to two minutes. The page shows the percent.

To prepare Tor yourself: **All ways and settings → For experienced people → Tor → Download Tor**.

## Cloudflare WARP

- WARP is a service of the company Cloudflare. [Its terms](https://www.cloudflare.com/application/terms/) apply between you and the company.
- After your yes the app registers this computer there and looks for an address of WARP that answers. It hides the beginning of the connection in several ways.
- Sites see an address of Cloudflare. **When WARP works alone, the company knows your real address and may tell its own sites**, so the app never uses it alone when you asked to hide yours. With [**Sealed** protection](double-protection.md) WARP stands behind a server, and Cloudflare sees the address of that server.
- Networks that block VPNs often block WARP too. Then the search goes on.

To delete the registration: `proxy-workbench unblock warp --forget`.

## In a terminal

```sh
proxy-workbench unblock up --auto --agree --tor
proxy-workbench unblock up --auto --agree --tor --accept-warp-terms
proxy-workbench unblock tor --install --auto
```

`--accept-warp-terms` means that you have read and accept the terms of Cloudflare. The last command gives a local SOCKS5 address of Tor and changes nothing else on the computer.

## What nobody can promise

There are four kinds of bridges, and which of them come through depends on your network. Where only approved sites open, bridges mostly fail too: [what helps there](../start/allowed-sites-only.md).

[Who sees your address](../privacy.md#open-internet)

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
