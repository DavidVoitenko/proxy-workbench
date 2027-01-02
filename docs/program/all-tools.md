# The Tools page

[Русский](all-tools.ru.md) · [First steps](manual.en.md#check)

This page shows what the app can do, sorted by what you want. It is there in the simple view and in the advanced mode. In a narrow window the icon with four squares beside the gear opens it.

## Lock saved VPN keys

Under **Tools → Lock keys with the system**, choose **Turn lock on** to encrypt saved servers and passwords using your system key store. It starts off. **Turn lock off** restores ordinary files.

If the system store is locked, unlock it and press **Try again**. On a Mac this is also needed after an update of the app, because the system does not know the new version. Press **Try again**, type the password of your Mac and choose **Always Allow**. **Move aside and turn off** requires confirmation. Files that still open become ordinary files again. The others are set aside as `*.locked-*.vault`, and their keys will be missing from the list. Keep those files: once the system store opens again, quit the app, rename `nodes.locked-….vault` in the `unblock` folder of your data to `nodes.json`, and the servers are back.

## How to use it

1. Choose **Tools** on the left.
2. Type a simple word into **What do you want to do?**: TV, speed, Telegram. Or choose a tile in one of the groups: **Check**, **Connect**, **Find**, **Protection**, **This computer**, **Automatically**. At the bottom a border of its own holds **For experienced people**: these need some knowledge of networks or programs, and everything else works without them.
3. The tile opens the right place, unfolds it and puts the cursor on the right field or button. It starts nothing by itself.
4. The bar at the top says what to press. **All tools** in that bar leads back. The Back button of the browser does the same; in a panel it closes the panel first.

If something else is needed first, the tile leads there and says so. The settings of a browser, for example, need the gateway to be on, and downloading the list needs at least one checked proxy.

Some tools live in the advanced mode. The tile turns it on only for the visit. When you return, the simple view is back.

## Search

The field on the page and **Find a tool** in the header (**Ctrl+K**, on a Mac **⌘K**) search one list. The search knows related words, such as "chrome", "vps" or "autostart", and the names of countries: they lead to a server or to proxies there. Without an exact match it shows what comes closest.

Under the simple pages the line **Try this too** offers two fitting tools.

## Why a tile is missing

A tile appears only when the tool exists on your system:

- Without the desktop app, for example in Docker, there are no tiles about connecting to the internet.
- **For games** is shown where the whole computer can go through the connection.
- **Start with the computer** is shown where the app can turn that on.
- **Speed and cleanliness** measures the connection, asks the blocklists about its address and looks for leaks. It begins only after a press. For a port of your own there is the [privacy check](../vpn/connection-review.md).

## For developers

There is one list: `TOOL_TILES` in [all-tools.js](../../frontend/app/all-tools.js). A tile names the element of the page where the tool works. A new panel takes an existing tile over with the attribute `data-tool-for`, for example `data-tool-for="speed"`, `"clean"` or `"leaks"`. The test [test_all_tools.py](../../tests/web/test_all_tools.py) presses every tile in a wide and in a narrow window and goes back.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
