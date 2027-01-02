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

1. On a computer, install `snowflake-proxy` from the Tor Project using the [Snowflake standalone setup guide](https://community.torproject.org/relay/setup/snowflake/). If you prefer not to install a separate program, you can help in your browser from [Snowflake](https://snowflake.torproject.org/) instead. The remaining steps are for the standalone program in Proxy Workbench.
2. Open Proxy Workbench and go to **Internet → All ways and settings → With other people → Help people you do not know**.
3. Select the program file. If Proxy Workbench did not find `snowflake-proxy` automatically, press **Choose…** and pick the file. If you do not have it yet, the section shows **Open the Snowflake site**.
4. Choose limits. Set **People at the same time** (1 to 100; default is 5), **Traffic per day, MB** (default is 2000; clear it for no limit), and optional local hours (**From what time** and **Until what time**; can cross midnight). Leave **Also on battery** and **Also when the internet is paid by traffic** unchecked so it pauses automatically when your system reports battery power or a metered connection.
5. Review warnings and turn it on. Press **See what will change**, read the warnings (the people you help and the Tor Project see your IP address; your provider sees the traffic; websites see another Tor server, not your address; your internet may get slower; helping starts again with Proxy Workbench until you turn it off), tick **I have read this and want to help**, and press **Start helping**.
6. Stop or change limits at any time. Press **Stop helping** to turn it off (it will not restart with the app) and show the settings again. To help a friend directly or pass the app offline instead, see [Share your internet with someone close](help-relatives.md) and [Pass the app on without internet](without-internet.md).

## If it did not work

Make sure you picked the actual `snowflake-proxy` executable. Fill both time fields or leave both empty for round-the-clock help. Strict NAT or firewalls can block relays; see more options in [Give others access](../vpn/access-for-others.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
