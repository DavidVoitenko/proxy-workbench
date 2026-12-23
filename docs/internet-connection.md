# Settings of the Internet connection

[Русский](internet-connection.ru.md) · [No key](start/no-key.md) · [It does not work](start/it-does-not-work.md)

What you can set after the first connection on a computer. The defaults are fine for most people.

It is on the page **Internet** under **All ways and settings**. The first two settings below are in **Choose which sites go through the connection**, the switch against ads is in the list itself.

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

## Let some programs go online without the VPN

Useful for a bank or work program that refuses a foreign address, a game launcher or a large download. **Choose a program** under **Programs without the VPN** opens the file window of the system. The program is saved at once, and a running connection takes it over without a new search.

These programs go online directly, so sites see your address. That also holds when **Stay offline if the connection drops** is on.

- A program is known by its file. If it starts another one, such as a game from a launcher, add that one too.
- **not found** means that the file is gone, often after an update into another folder. Remove the row and choose the program again.
- On Linux it works for the program whose file you have chosen, usually in `/usr/lib` or `/opt`. A file that only starts another one, such as the script `/usr/bin/firefox`, is refused. Snap, Flatpak and AppImage do not work this way. Restart a program after its update. Without **Entire computer** only programs of your own user are recognised. Python itself can be chosen, but then the choice covers every Python program. A program that is not recognised goes through the VPN, so your address stays hidden.
- The list waits while **Always hide my address** or **Double protection** is on. The page says so. What these programs have open past the connection ends at once.
- There is room for 50 programs.

**On a Mac** with macOS 27 the system no longer tells the app which program opened a connection. The page says so and shows no button. Choose **Everything except** and list the sites. The list works on Windows, on Linux and on a Mac with an earlier macOS. It has been tested there with automated tests only, not by hand on each system.

## Block ads and trackers

The switch **Block ads and trackers** is off at first. When you turn it on, the app downloads a public list of names. Without the list the switch goes back to off.

- It works while you are connected, for every browser and program that uses the connection, and also for phones that use this computer.
- Ads inside videos may stay, because they come from the same address as the video.
- Sites you need are never blocked: the ones that must open, your own lists of sites, AI services, and the addresses that updates and checks use.
- With **Whole computer** a program that uses its own encrypted DNS is recognised by the name it shows at the start of the connection.
- The list is loaded again once in 7 days while you are connected. If that fails, the old one stays.
- The DNS settings of the computer do not change.

The list is Steven Black's (MIT licence), published by the [AdGuard Hostlists Registry](https://github.com/AdguardTeam/HostlistsRegistry). The app asks `adguardteam.github.io` for it, through the connection when there is one. GitHub sees the address of the server then, and yours when you are not connected. Nothing about you or the sites you open is sent.

For your own lists and the personal gateway there is a separate [tool for domain lists](domain-blocklist.md).

## Double protection

Open **Choose which sites go through the connection** → **More settings** → **Double protection**. Choose two different servers and press **Save**. Sites see the address of the second server. To turn off double protection, choose **Do not use** in both lists and save.

The app asks before switching to a country or deleting a server used for double protection. Choosing a country turns off double protection. Deleting a server leaves the pair saved. If either server is missing, the app stops when you try to connect. Press **Choose another server**, choose a replacement and save.

## What country do sites see?

The **Internet** page shows the country only after a check through the server. Until then you see your server’s name or **Free server**, with **Country not checked yet** underneath. In a server list, the country may still come from the server’s name.

## Leave out some countries

**Don’t connect through…** stands at the end of the window **Countries**. Mark the countries where you do not want to be, for example your own, and press **Done**. The automatic choice then skips servers there: your own ones, free servers, free proxies and the reserve.

- A running connection in such a country moves to another server at once.
- The name of a server can be wrong. After connecting the app asks `1.1.1.1` where it sees the server, and switches at once if that country is on your list. A server whose country nobody knows yet may be tried.
- With **Double protection**, the pair you have chosen stays.
- What you pick by hand wins. A country that you choose under **Countries** leaves the list, and a server that you pick yourself is used.
- If nothing is left, the page says so and offers **Change countries**. A connection that works is not ended for it.

The way without a server shows your own address, so this list says nothing about it. Turn on **Always hide my address** if you do not want that way.

**Always hide my address** looks at a server before it gets your traffic. The app asks `1.1.1.1` through that server which address it sees. A server that shows your own address, for example one at your home, is not used, and neither is one without an answer. The same holds when the app changes the server by itself, takes one from the reserve or connects again after a restart. If no server is left, the page says why.

## The icon next to the clock

With the page closed only the icon is left. Its shape changes with the connection:

| | macOS | Windows and Linux |
| --- | --- | --- |
| Connected | a full disc | a white dot in the corner |
| Not connected | a ring | the plain picture |
| Connection lost | a ring with a gap | a yellow ring with a gap in the corner |

The menu says **Connected: Netherlands** only when a check through the server has seen that country. Until then it says **Connected, country not checked yet**. **Another server** goes on through another working server at once. If there is none, the page **Internet** opens. Point at the icon to read the state in words.

An icon of your own, set with `--tray-icon`, stays as it is.

Did it not work? Ask an AI, or write to the [support of the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
