---
layout: guide
lang: en
title: How to check if a proxy works with a specific website
description: An alive proxy can still fail on your site. Test a proxy list against your own URL, require the right status and page text, and see why each address failed.
---

# How to check if a proxy works with a specific website

Most proxy checkers ask one question: does this address answer? They request an IP echo page such as httpbin and mark the proxy as alive if anything comes back.

That says little about your site. The same proxy can load the echo page and then get a 403, a captcha or a different page from the site you need. To know whether a proxy works for you, send the test request to **your** URL and check **what** came back.

This guide does that with [Proxy Workbench](https://davidvoitenko.github.io/proxy-workbench/), a free open-source checker for Windows, macOS, Linux and Docker. Test only sites you own or have permission to test.

## 1. Install

Desktop builds are on the [home page](https://davidvoitenko.github.io/proxy-workbench/#install). For the command line you need Python 3.11+, Git and pipx:

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.3.3
proxy-workbench --version
```

## 2. Test a list against your URL

Put one proxy per line in `my-proxies.txt`:

```text
http://203.0.113.10:8080
socks5://203.0.113.11:1080
http://203.0.113.12:3128
```

Then run:

```sh
proxy-workbench test --input my-proxies.txt --url https://example.com/
```

By default each proxy gets up to three real requests and has to succeed in two of them. Any 2xx status counts as a success.

If your list has bare `ip:port` lines and you don't know the type, add `--detect-protocols`. Each address is then tried as HTTP, SOCKS4 and SOCKS5.

## 3. Check the page, not only the status

A captcha page, a login wall or an injected advert can also arrive with status 200. Describe what the correct page looks like in `shop.json`:

```json
{
  "targets": [
    {
      "url": "https://example.com/",
      "statuses": [200],
      "contains": "Example Domain",
      "not_contains": "captcha"
    }
  ]
}
```

```sh
proxy-workbench test --input my-proxies.txt --config shop.json
```

Pick a short text for `contains` that appears only on the real page, such as a product name or a footer line. List several objects in `targets` if a proxy has to work with several sites. It must pass all of them.

## 4. Read the reasons

The output shows one line per proxy, with an explanation before each new kind of failure:

```text
OK   http://203.0.113.10:8080  3/3  412 ms
HTTP_407. Check the access login and password and rotate it: an old check result is not carried over.
FAIL http://203.0.113.13:8080  0/2  —  HTTP_407
HTTP_403. Check the expected status and target headers: another response code may be required.
FAIL http://203.0.113.14:3128  0/2  —  HTTP_403
CONTENT_MISMATCH. The target served different content. Update the assertion or choose another target.
FAIL http://203.0.113.15:80  0/2  —  CONTENT_MISMATCH
ConnectError. Check that the port is open and that your provider or network does not block the address.
FAIL http://203.0.113.16:8080  0/2  —  ConnectError
```

A plain "alive" checker would accept the `CONTENT_MISMATCH` proxy, and often the 403 one too. [What each error means and what to do about it](free-proxies-not-working.md).

To get only the working addresses for another tool:

```sh
proxy-workbench test --input my-proxies.txt --config shop.json --passed-only --format hostport
```

## No list yet?

`run` collects candidates from 106 public lists, checks them against your URL and stops when it has enough. Every candidate sends real requests to that URL, so use a site you own or have permission to test:

```sh
proxy-workbench run --config shop.json --check-as-collected --want 20 --cancel-on-goal --rate 5
proxy-workbench get --top 5
```

`--rate 5` caps the run at five request starts per second. The default is 100, which is a lot for a small site. Add `--max-requests 2000` to limit the whole run. Stop if the site starts answering 429.

To filter by country, download the offline country database once:

```sh
proxy-workbench update-geoip
proxy-workbench run --config shop.json --want 10 --country DE,NL
```

## What a pass does and doesn't mean

- **It is a snapshot.** Free proxies disappear within minutes or hours. Results count as fresh for up to two hours by default. Add `--watch 30` to `run` to recheck working proxies every 30 minutes.
- **It applies to that URL.** A proxy that opens the home page can still be refused on another path or under heavier load.
- **It says nothing about trust.** The operator of a free proxy is unknown and can read plain HTTP traffic. Don't send passwords, payment details or personal data through one.
- **Expect a small yield.** In a [30-month study of 640,600 free proxies](https://arxiv.org/html/2403.02445v1), about 3.4% worked in an average test run.

## Next

- [Use the working proxies from Python through one rotating address](python-requests-rotating-proxy.md)
- [Scrapy](scrapy-rotating-proxies.md) · [Playwright](playwright-rotating-proxy.md) · [n8n](n8n-rotating-proxy.md) · [Android](free-proxies-android-clash.md)
- [See the results screen in the browser demo](https://davidvoitenko.github.io/proxy-workbench/demo.html)
