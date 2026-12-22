# Settings of the Internet connection

[Русский](internet-connection.ru.md) · [No key](start/no-key.md) · [It does not work](start/it-does-not-work.md)

What you can set after the first connection on a computer. The defaults are fine for most people.

All of it is on the page **Internet**: **All ways and settings → Choose which sites go through the connection**.

## Learn that the connection is lost

**Tell me if the connection is lost** is on from the start. You can close the page, and the computer shows a message when something changes:

| Message | What it means |
| --- | --- |
| Connection lost. The internet is closed while we look for another server. | Nothing opens for now, and your address stays hidden. |
| Connection lost. Sites can see your address. | Sites open directly. Turn on **Stay offline if the connection drops** if you never want that. |
| Connection lost. Looking for another server. | You chose **Only programs that I set up myself**. Those programs wait, the browser was never part of the connection. |
| Sites can see your address. Open the app. | The app is connected in a way that does not hide the address. |
| Connected again. | Comes only after a message about a loss. |

The app waits 10 seconds, so a short dip stays silent. After sleep and in another network it waits 30 seconds. The same message comes at most once in 5 minutes. While the page **Internet** is open and visible there are no messages, because the page shows the same. Without any internet at all there is no message either: another server would not help.

A message never names a country, an address, a server or a site. Nothing about it goes over the network.

- **macOS** shows the message under the name **Script Editor**, because the system program `osascript` sends it. If nothing appears, look at **System Settings → Notifications**.
- **Windows** shows it under the name **Windows PowerShell**.
- **Linux** needs `notify-send` from the package `libnotify`. Without it no message appears, and everything else works.
