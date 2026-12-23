---
layout: guide
lang: en
title: "ChatGPT and other AI services do not open"
description: "Choose the services you need. The app finds a way through which they really let you in, and connects."
entrance: open
order: 4.5
---

# ChatGPT and other AI services do not open

[Русский](ai-services.ru.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **You need a version newer than 3.3.3.** The number is at the bottom of the app page. If the [list of releases](https://github.com/DavidVoitenko/proxy-workbench/releases) has nothing newer, these buttons are not in the app yet.
<!-- {% endcomment %} -->

An AI service may show its page and still refuse your country or your address. The app asks each service by its own rule, so a page that says “not available in your country” does not count as open. It knows ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney and Mistral.

**The button you need: Find a way and connect**

## What to do

1. Open Proxy Workbench and choose **Open internet** on the left. No app yet? [Download it](https://davidvoitenko.github.io/proxy-workbench/download.html) and [open it safely](../download-warnings.md#if-your-system-warns-about-a-download).
2. Click **Open AI services**.
3. Tick the services you need. Tick only those: the more you choose, the harder it is to find one address for all of them.
4. Click **Check from here**. If everything says **Works**, the problem is not the network, and you need nothing else.
5. Click **Find a way and connect**. The app tries your keys first. It asks before it uses servers of strangers.
6. Wait until every service you chose says **Works**, then open it and sign in as usual.

## What the results mean

- **Works.** The service lets this address in. The app does not sign in, so it cannot see limits of your account.
- **Not available in the country of this address.** The app needs an exit in another country.
- **Refuses this address.** The country is fine, but the service has blocked this very address or asks it to prove that you are human. Another address may work.
- **The service itself is down.** Wait and try again.
- **Not clear.** The answer was not what the app expected. Open the service in the browser and look.

## Good to know

- **One address.** The app tries to keep the same address: when it changes, such services end the session or ask you to sign in again.
- **The terms stay the same.** An exit in a supported country does not change the terms of the service, and it may limit an account. OpenAI and Anthropic publish the countries where their services may be used: [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).
- **Free addresses are often blocked** by these services. A [key](i-have-a-key.md) or a [server of your own](own-server.md) is more reliable. Do not type passwords through servers of strangers.

## If it did not work

- **“No server opened all the sites you need.”** Tick fewer services and try again. The list shows which one refused.
- **The app says “Works”, but the browser asks whether you are human.** Confirm it yourself in the browser. The app never does that for you.
- **It worked and stopped.** The service has blocked the address. Click **Find a way and connect** again.
- **You prefer a terminal.** `proxy-workbench unblock check` looks from here, and `proxy-workbench unblock up --auto --for chatgpt` finds a way. For all services, write `ai`.
- **Something else.** Read [It does not work: what now](it-does-not-work.md).

Did it not work? Ask an AI, or write to the [support of the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
