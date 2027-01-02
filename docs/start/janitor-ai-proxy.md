---
layout: guide
lang: en
title: "Proxy for Janitor AI: a model address, not a network proxy"
description: "Why IP:port proxies do not fit the Janitor AI Proxy tab and what to enter instead."
entrance: open
order: 6.5
---

# Proxy for Janitor AI: a model address, not a network proxy

[Русский](janitor-ai-proxy.ru.md)

You searched for a "proxy for Janitor AI" and got `IP:port` addresses, or pasted Proxy Workbench's `127.0.0.1` address into the `Proxy` tab of Janitor AI and got an error.

In Janitor AI (`API Settings → Proxy`), the word `Proxy` means an OpenAI-compatible AI model API address (an `https://` URL of a model service such as OpenRouter), not an HTTP or SOCKS5 network proxy.

1. Keep network access separate from the model URL. If the Janitor AI website itself does not open on your network, first connect with [one button](connect.md) in Proxy Workbench on a computer (or [Workbench VPN](phone-android.md) on Android). Do not paste `127.0.0.1` or a network proxy into Janitor AI settings.
2. Pick an official AI model provider with an OpenAI-compatible chat completions API (for example, [OpenRouter](https://openrouter.ai/) or another service you trust) and create an API key in your account there. Keep this key private.
3. Copy the exact `Model Name` (model ID) from the provider's model list without changing a single character.
4. In a Janitor AI chat, open the menu → `API Settings → Proxy`, add a configuration and fill in:
   - `Model Name`: the exact model ID from step 3.
   - `Proxy URL` (API URL): the provider's chat completions endpoint (for OpenRouter: `https://openrouter.ai/api/v1/chat/completions`, with nothing extra after it).
   - `API Key`: your API key from step 2.
5. Press `Save Settings` and reload the browser tab (`F5`). Without reloading, Janitor AI may ignore the new settings.

## If it did not work

- **Error `401` or `403`.** Paste the API key again without extra spaces and confirm it is active in your provider account.
- **Error `404` or model not found.** Make sure the URL ends with `/chat/completions` (for OpenRouter) and the model ID matches the provider's page exactly.
- **Error `429` (rate limit).** Free model tiers have strict request limits; wait a bit or pick another model ID.
- **The Janitor AI site itself does not open.** Check its address through [A site or messenger does not open](site-does-not-open.md) (the built-in list in [ChatGPT and other AI services](ai-services.md) does not include Janitor AI). Never send API keys through strangers' free servers or proxies ([How safe is it?](is-it-safe.md)).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
