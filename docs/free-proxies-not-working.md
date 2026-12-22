---
layout: guide
lang: en
title: Free proxies not working? What each error means
description: Why most free proxies fail and what timeout, connection refused, 407, 403, 429, certificate and wrong-content errors mean, with a fix for each one.
---

# Free proxies not working? What each error means

If you copied a free proxy list and nothing loads, the list is probably not broken in any special way. This is how public lists normally behave.

- A [30-month study of 640,600 free proxies](https://arxiv.org/html/2403.02445v1) found that 34.5% were active at least once, and that on average only 3.36% worked in a given test run.
- [ScrapeOps tested 78 free proxies](https://scrapeops.io/web-scraping-playbook/free-proxies-tested/) from four public lists in 2025. Two connected.

So the useful question is which few addresses work for your site right now, and what the other errors tell you.

## Quick reference

| What you see | What happened | What to do |
| --- | --- | --- |
| `ConnectError`, connection refused | Nothing listens on that port any more | Drop the address |
| Timeout | The proxy is dead, overloaded or very slow | Drop it. Raise the timeout only if you accept slow proxies |
| `HTTP_407` | The proxy wants a login | Drop it, unless it is your paid proxy and the password is wrong |
| `HTTP_403` | The site or the proxy refused the request | Stop. Check that you are allowed to request this page and what the site expects. Switching addresses to get past a refusal is not a fix |
| `HTTP_429` | Too many requests | Slow down and wait. Switching proxies to push past a limit is not a fix |
| `TLS_CERT_INVALID` | The certificate doesn't match the site | Drop it. Never turn certificate checks off to make a proxy "work" |
| `CONTENT_MISMATCH` | A page arrived, but not the right one | Drop it. Typical causes are captchas, adverts and block pages |
| `RemoteProtocolError` | The answer made no sense | You may be using HTTP with a SOCKS proxy or the other way round |

The names in the first column are the ones [Proxy Workbench](https://davidvoitenko.github.io/proxy-workbench/) prints. Other tools word them differently, but the causes are the same.

## Wrong proxy type

Lists often give `ip:port` with no type. An address that is really SOCKS5 fails every HTTP test. Try all types before you drop it:

```sh
proxy-workbench test --input list.txt --detect-protocols --url https://example.com/
```

With curl, the type goes into the scheme:

```sh
curl -x http://203.0.113.10:8080 https://example.com/
curl -x socks5h://203.0.113.11:1080 https://example.com/
```

`socks5h` lets the proxy resolve the host name. With plain `socks5`, your own computer does the lookup.

An `https://` page does not need an `https://` proxy. Most proxies labelled "HTTPS" in public lists are plain HTTP proxies that support `CONNECT`, so write them as `http://ip:port`.

## It works in a checker but not on my site

The checker probably tested a different site. Sites block data-centre ranges and addresses with a bad history, and free proxies have both. Test against the page you need and check its text as well. [How to check a proxy against a specific website](check-proxies-against-website.md).

## It worked an hour ago

That is common. Free proxies are often misconfigured servers or home routers, and they vanish when someone fixes or restarts them. Checking once in the morning isn't enough. Recheck on a schedule:

```sh
proxy-workbench run --url https://example.com/ --want 20 --watch 30
```

This looks for 20 working proxies and rechecks them every 30 minutes. In a second terminal, start one local address that skips the dead ones:

```sh
proxy-workbench gateway
curl -x http://127.0.0.1:8899 https://example.com/
```

If an address stops answering, the gateway tries the next one and rests the failed one for five minutes.

## When free proxies are the wrong tool

- **Logins, payments, email.** You don't know who runs the proxy. The gateway refuses many banking, email and sign-in domains through its public pool for this reason.
- **Steady jobs with a deadline.** Use a paid provider or your own server. You can [import those proxies](personal.md) and check them the same way.
- **UDP traffic.** Voice calls and most online games won't work through HTTP proxies or this gateway.

Free proxies suit learning, testing how your own site opens from other places, and small jobs that can wait and retry.

## Next

- [Check a list against your own site](check-proxies-against-website.md)
- [Rotate working proxies in Python](python-requests-rotating-proxy.md)
- [Install Proxy Workbench](https://davidvoitenko.github.io/proxy-workbench/#install)
