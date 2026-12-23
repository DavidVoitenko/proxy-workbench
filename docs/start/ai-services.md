---
layout: guide
lang: en
title: "ChatGPT and other AI services do not open"
description: "Choose the services you need. The app looks for a way through which they really let you in, and connects."
entrance: open
order: 5
---

# ChatGPT and other AI services do not open

[Русский](ai-services.ru.md)

An AI service may show its page and still refuse your country or your address. The app asks each service by its own rule, so a page that says “not available in your country” does not count as open. It knows ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney and Mistral.

**The button you need: Find a way and connect**

## On a computer

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://davidvoitenko.github.io/proxy-workbench/download.html) and [open it safely](../download-warnings.md#if-your-system-warns-about-a-download).
2. Press **All ways and settings**, then **For AI services: ChatGPT, Claude, Gemini**.
3. Choose the services you need. ChatGPT, Claude and Gemini are already chosen: press one to leave it out. The more you choose, the harder it is to find one address for all of them.
4. Press **Check from here**. If everything says **works**, the problem is not the network, and you need nothing else.
5. Press **Find a way and connect**. The app tries your own servers first and asks before it uses servers of strangers.
6. Wait for **You are connected** or **On, without a server**. The app connects only when every service you chose lets you in. Then open the service and sign in as usual.

<img src="../assets/screenshots/open/ai-services.webp" alt="The list of AI services with the result of the check" width="440">

## On an Android phone

1. In [Workbench VPN](phone-android.md), tap **More**, then **For AI services**.
2. Choose the services you need. The app looks for a server that lets you into all of them and connects.

## What the results mean

- **Works.** The service lets this address in. The app does not sign in, so it cannot see limits of your account.
- **Not available in the country of this address.** You need a server in another country.
- **Refuses this address.** The country is fine, but the service has blocked this very address. Another one may work.
- **The service itself is down.** Wait and try again.
- **Not clear.** Open the service in the browser and look.

**One thing to know.** Another country does not change the terms of the service, and the service may limit an account. OpenAI and Anthropic publish their lists of countries: [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## If it did not work

- **“These sites did not open through anything the app has.”** Choose fewer services and try again. The message names the ones that refused.
- **The app says “works”, but the browser asks whether you are human.** Confirm it yourself in the browser. The app never does that for you.
- **It worked and stopped.** The service has blocked the address. Press **Find a way and connect** again.
- **It happens often.** These services block many free addresses. [Your own proxy](own-proxy.md) is steadier, and the address stays the same.
- **You prefer a terminal.** With the Python package, `proxy-workbench unblock check` looks from here, and `proxy-workbench unblock up --auto --for chatgpt --system-proxy` finds a way and connects the browser. For all services, write `ai`. With the Windows installer the command is `proxy-workbench-cli`.
