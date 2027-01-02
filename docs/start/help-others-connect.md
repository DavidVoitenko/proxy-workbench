---
layout: guide
lang: en
title: "Help others reach the internet"
description: "Run a Snowflake helper for Tor from Proxy Workbench with daily limits and hours."
entrance: expert
order: 33.5
---

# Help others reach the internet

[Русский](help-others-connect.ru.md)

Your internet is open and you want to help people in restricted networks reach Tor without websites seeing your IP address.

1. Install `snowflake-proxy` from the Tor Project. Follow the [Snowflake standalone setup guide](https://community.torproject.org/relay/setup/snowflake/). If you prefer not to install a separate program, you can use the browser extension from [Snowflake](https://snowflake.torproject.org/) instead. The remaining steps are for the standalone program.
2. Open the helper page in Proxy Workbench. Go to **Internet → All ways and settings → With other people → Help people you do not know**.
3. Select the program file. If Proxy Workbench did not find `snowflake-proxy` automatically, press **Choose…** and pick the file. If you do not have it yet, the section shows **Open the Snowflake site**.
4. Choose limits. Enter **People at the same time** (1 to 100), an optional **Traffic per day, MB** limit, and optional local hours (**From what time** and **Until what time**). Leave the battery and metered-network boxes unchecked to pause automatically.
5. Review warnings and turn it on. Press **See what will change**, read the warnings (the people you help and the Tor Project see your IP address; websites see a Tor exit server; uploads may slow down), tick **I have read this and want to help** and press **Start helping**.
6. Stop or change limits at any time. Press **Stop helping** to pause and edit settings. To help a friend directly or pass the app offline instead, see [Share your internet with someone close](help-relatives.md) and [Pass the app on without internet](without-internet.md).

## If it did not work

Make sure you picked the actual `snowflake-proxy` executable. Fill both time fields or leave both empty for round-the-clock help. Strict NAT or firewalls can block relays; see more options in [Give others access](../vpn/access-for-others.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
