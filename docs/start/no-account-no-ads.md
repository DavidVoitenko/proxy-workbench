---
layout: guide
lang: en
title: "VPN without registration, ads or ID"
description: "Proxy Workbench needs no account, shows no ads, and asks for no passport, email or phone. Connect in steps and know what to check."
entrance: open
order: 4.2
---

# VPN without registration, ads or ID

[Русский](no-account-no-ads.ru.md)

Proxy Workbench and **Workbench VPN** need no registration, show no ads, and ask for no documents, email, phone number, bank card or age check. Download the app, open it and press **Connect**.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.html">Download Proxy Workbench</a></p>

## How to connect without registration

1. Download Proxy Workbench for your computer or **Workbench VPN** for Android from the [download page](https://proxyworkbench.com/download.html). On Windows and Mac, verify the SHA-256 checksum first ([download warnings](../program/download-warnings.md#if-your-system-warns-about-a-download)).
2. Open the app: there is no sign-up screen, email form or payment step. On the first launch, choose **Open blocked sites** (or **Internet** on the left) on a computer, or tap **Get started** on Android.
3. Press **Connect**. Read the first-time notice about free servers, then choose **Got it, connect** (or **Only without other people’s servers** on a computer / **Without strangers’ servers** on Android to skip them). On Android, allow the system VPN permission when asked.
4. Wait for **You are connected** (or **On, without a server** on a computer, **Connected** on Android). When finished, press **Disconnect**.

For iPhone or iPad, see [A free VPN on an iPhone without a computer](iphone-without-computer.md). For browser-only use without installing desktop software, see [Browser extension](extension.md).

## How it works here

- **No account.** There are no user profiles, logins or servers of our own.
- **No ads and no tracking.** There are no banners, ad networks, usage statistics or automatic crash reports. Every address the app contacts is listed in [Privacy](../privacy.md).
- **No documents.** No passport, ID, phone number, email or payment method is ever asked.
- **Open code and checked files.** The source code is open ([AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) on a computer, [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE) on Android) with SHA-256 release checksums.

## What to check in any free VPN

- **Why is it free?** A server costs money. Check whether an app earns from ads, selling browsing data, or paid plans. Proxy Workbench reads open lists of third-party servers instead of running a paid fleet.
- **App permissions.** On Android, **Workbench VPN** asks for the VPN permission and notifications (to show connection status), plus the camera only for QR codes, biometrics only if you lock the app, and permission to install its own updates. It never asks for contacts, microphone, messages or location ([permissions guide](android-permissions.md)).
- **Clean exit and ownership.** Prefer open-source tools that let you [turn off or remove the VPN](turn-off-vpn.md) cleanly and switch to [your own server](own-server.md) whenever you need trust.

## Why is it free without ads or an account?

Proxy Workbench is an open-source program that connects you through public lists of third-party servers and proxies, or through your own key. It has no subscription, no ad network and no user accounts to run.

## Does no registration mean I am invisible?

No. Whoever runs a free server still sees your IP address and the names of the sites you open. Never enter passwords, open online banking or send documents through strangers’ servers ([How safe is it?](is-it-safe.md)).

## Can I use it on a phone without an account too?

Yes. On Android 8 or newer, install **Workbench VPN** from the download page and connect without creating a profile ([Android guide](phone-android.md)).

## If it did not work

- **Your system warns about an unsigned download.** Compare SHA-256 on the download page before opening it ([details](../program/download-warnings.md#if-your-system-warns-about-a-download)).
- **No free server answered.** Press **Try again**, try another country, or read [It does not work](it-does-not-work.md).
- **You need banking or account logins.** Free servers belong to strangers; use [your own server](own-server.md) instead.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
