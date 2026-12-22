---
layout: guide
lang: en
title: Use free HTTP and SOCKS5 proxies on Android with a Clash config
description: Turn a list of working free proxies into a Clash YAML file, import it into FlClash on Android and route only the apps you choose. With limits and safety notes.
---

# Use free HTTP and SOCKS5 proxies on Android with a Clash config

Android has a proxy field in its Wi-Fi settings, but it takes one HTTP proxy, works only on that network, and many apps ignore it. SOCKS5 isn't supported there at all.

A Clash client solves this. It creates a local VPN on the phone, sends app traffic into it and picks the fastest proxy from a list. You need two things: the app and a config file with proxies that work today.

[Proxy Workbench](https://davidvoitenko.github.io/proxy-workbench/) makes that file on your computer. It collects free proxies, checks them against a site you choose and exports up to 200 of the best as Clash YAML.

The operator of a free proxy is unknown. Use a disposable test app, an approved upstream and a credential-free fixture. Do not send daily browser traffic, logins, banking, email or work accounts through the test profile.

## 1. Find working proxies

**Desktop app.** [Install it](https://davidvoitenko.github.io/proxy-workbench/#install), open **Scan**, set the site you want to open and start a check. Then open **Mobile & Clients → Clash / Mihomo → Download File**.

**Command line.**

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.3.3
proxy-workbench run --data ./phone --url https://example.com/ --check-as-collected --want 50 --cancel-on-goal
```

The config is saved as `phone/exports/clash.yaml`. It contains an `auto` group that measures all proxies every five minutes and uses the fastest one.

Only HTTP and SOCKS5 proxies fit into this format. SOCKS4 addresses are left out.

## 2. Copy the file to the phone

Use a USB cable, a cloud drive or a message to yourself. The file is `clash.yaml`.

## 3. Import it

These steps use [FlClash](https://github.com/concord-net/FlClash/releases), a free open-source client. Menu names can differ slightly between versions.

1. Install FlClash and open it.
2. Go to **Profiles**, add a profile and choose **File**.
3. Select `clash.yaml`.
4. Leave the client disconnected. In access control, allow only a disposable test app or browser with a new, unsigned-in profile. Confirm other apps are excluded. If isolation is not available, do not enable the profile.

After checking the scope, start the VPN interface and open only the credential-free fixture you own. Disconnect after the test.

Other apps based on the Mihomo (Clash Meta) core read the same file. [Hiddify](https://github.com/hiddify/hiddify-app) also lists Clash among its supported formats.

## 4. Route only the apps you need

Keep the disposable test app as the only allowed app. Do not select your everyday browser, your email client or a messenger.

Verify the per-app rule before activation and again after importing a replacement profile. The desktop gateway’s sensitive-domain protection is not part of the exported file; the phone connects to its configured upstream directly.

## If something doesn't work

| Problem | Reason and fix |
| --- | --- |
| Worked yesterday, not today | Free proxies die quickly. Run the check again and import the new file |
| Proxies show a delay but the site doesn't open | The app tests a Google address, not your site. Pick another proxy in the `auto` group or run a new check with your URL |
| Everything is slow | Export fewer, faster proxies: add `--max-latency 1500` to `run` |
| Calls and games fail | They use UDP, which most free HTTP and SOCKS5 proxies don't carry |
| No internet with the VPN on | Every proxy in the file is dead. The config blocks traffic then and does not go around the proxy |

To choose countries, run `proxy-workbench update-geoip` once and add `--country DE,NL` to `run`.

## What about sing-box?

Workbench also exports `singbox.json`. That file opens a local proxy port and has no TUN section, so in the official Android app it won't capture traffic from other apps by itself. For a whole-phone setup, the Clash file is the easier choice.

## Is this a VPN?

Only on the phone's side. The app uses Android's VPN feature to collect traffic, but between the phone and the proxy there is no extra encryption. Sites on `https://` stay encrypted end to end. Plain `http://` pages can be read by the proxy owner.

If you have your own server, [Workbench VPN for Android](personal-vpn-android.md) is a separate app for that. It works with your own Trojan/TLS servers and doesn't use public proxies.

## Next

- [How to check a proxy against a specific website](check-proxies-against-website.md)
- [Why free proxies stop working](free-proxies-not-working.md)
