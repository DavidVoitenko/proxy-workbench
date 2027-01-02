# Settings of the Internet connection

[Русский](internet-connection.ru.md) · [No key](../start/no-key.md) · [It does not work](../start/it-does-not-work.md)

What you can set after the first connection on a computer. The defaults are fine for most people.

It is on the page **Internet** under **All ways and settings**. Messages, unfamiliar networks and programs are in **Choose which sites go through the connection**, the switch against ads is in the list itself.

## After sleep or a network change

With a connection running, the app can retry sooner when the computer wakes up or changes networks. This needs no extra setting. Wait for the connection status and [check the exit again](../start/check-connection.md) before resuming work. A previous check describes the old network. Press **Disconnect** to stop the session.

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

## Turn the VPN on in unfamiliar networks

In a café, a hotel or an airport your laptop joins a network that you do not know. The app can turn the VPN on there by itself. This is off until you want it.

1. Open the page **Internet** and press **All ways and settings**.
2. Press **Choose which sites go through the connection**.
3. Under **Unfamiliar networks**, tick **Turn the VPN on in networks I have not marked as mine**.
4. At home, press **This network is mine**. Do the same in other networks that you trust.

What happens then:

- In a network that is not on your list the VPN turns itself on, as if you had pressed **Connect**, and the computer shows a message. In your own networks nothing happens.
- In the network where you tick the box you decide yourself. The app begins with the next unfamiliar one.
- After you press **Disconnect**, the app does nothing until the computer comes to another network.
- Back at home the VPN stays on. If it should end there, tick **Turn it off again in my networks**. Only a VPN that has turned itself on ends, never one that you turned on.
- While another VPN is on, the app does nothing.
- Many hotels want you to sign in on a page first. The app waits for that.

Good to know:

- The app has to be running. [Let it start with the computer](connection-control.md#reconnect-when-i-start-the-computer).
- The first seconds in a new network go without the VPN, because the app has to notice the network first. If that is too much, stay connected all the time with **Stay offline if the connection drops**.
- **Stay offline if the connection drops** and **Always hide my address** count here as well. If no server answers, no site opens until one does or until you press **Disconnect**.
- **Whole computer, every program (VPN)** needs the password of the computer, so at first only the browser is protected, and the message says so. With [no more questions](../start/whole-computer.md#connect-without-a-question-each-time) all programs are protected at once. With **Only these programs through the VPN** the app only reminds you, for the same reason.
- The app needs a server that it may use: one of your own, or your earlier yes to free servers. Without one it only reminds you.
- The app knows a network by its router and keeps a protected print of it on this computer, without a name or an address. There is room for 64 networks. A network without a router cannot be marked and counts as unfamiliar. The same holds in some offices and hotels where two routers stand in for each other, and inside a virtual machine: their address is the same in many places. Somebody who copies your router on purpose can pass for your home. Then the VPN does not turn itself on, as without this setting.

## When a server stops answering

The app usually notices it and changes to another server in about three seconds. It does not hurry more than that, because a weak Wi-Fi also loses an answer now and then. While you use the connection, it asks the best spare server one small question a minute (every 5 minutes on a metered network or with **Weak connection**), so it knows who can take over. Your traffic does not go there before the change. With **Game mode** on, the app keeps the current server instead of switching automatically and asks you what to do if it stays silent.

- What was loading at that moment may break off or hang for about five seconds. Load the page again.
- Sites see another address after the change, so a call can drop and a site can ask you to sign in again.
- A server that you chose yourself gets a second more, in case it is only starting again.
- With **Always hide my address** only a server that has shown another address can take over. If there is none, sites wait. **Double protection** needs longer, because the next pair of servers has to prove itself first.

## Let some programs go online without the VPN

Useful for a bank or work program that refuses a foreign address, a game launcher or a large download. Under **Programs**, keep **These programs without the VPN** selected and press **Choose a program** to open the file window of the system. The program is saved at once, and a running connection takes it over without a new search.

These programs go online directly, so sites see your address. That also holds when **Stay offline if the connection drops** is on.

- A program is known by its file. If it starts another one, such as a game from a launcher, add that one too.
- **not found** means that the file is gone, often after an update into another folder. Remove the row and choose the program again.
- On Linux it works for the program whose file you have chosen, usually in `/usr/lib` or `/opt`. A file that only starts another one, such as the script `/usr/bin/firefox`, is refused. Snap, Flatpak and AppImage do not work this way. Restart a program after its update. Without **Whole computer, every program (VPN)** only programs of your own user are recognised. Python itself can be chosen, but then the choice covers every Python program. A program that is not recognised goes through the VPN, so your address stays hidden.
- The list waits while **Always hide my address** or **Double protection** is on. The page says so. What these programs have open past the connection ends at once.
- There is room for 50 programs.

**On a Mac** with macOS 27 the system no longer tells the app which program opened a connection. The page says so and shows no button. Choose **Everything except** and list the sites. The list works on Windows, on Linux and on a Mac with an earlier macOS.

## Block ads and trackers

The switch **Block ads and trackers** is off at first. When you turn it on, the app downloads a public list of names. Without the list the switch goes back to off.

- It works while you are connected, for every browser and program that uses the connection, and also for phones that use this computer.
- Ads inside videos may stay, because they come from the same address as the video.
- Sites you need are never blocked: the ones that must open, your own lists of sites, AI services, and the addresses that updates and checks use.
- With **Whole computer, every program (VPN)** a program that uses its own encrypted DNS is recognised by the name it shows at the start of the connection.
- The list is loaded again once in 7 days while you are connected. If that fails, the old one stays.
- The DNS settings of the computer do not change.

The list is Steven Black's (MIT licence), published by the [AdGuard Hostlists Registry](https://github.com/AdguardTeam/HostlistsRegistry). The app asks `adguardteam.github.io` for it, through the connection when there is one. GitHub sees the address of the server then, and yours when you are not connected. Nothing about you or the sites you open is sent.

For your own lists and the personal gateway there is a separate [tool for domain lists](domain-blocklist.md).

## Double protection

Open **Choose which sites go through the connection** → **More settings** → **Double protection with two servers you choose**. Choose two different servers and press **Save**. Sites see the address of the second server. To turn off double protection, choose **Do not use** in both lists and save.

The app asks before switching to a country or deleting a server used for double protection. Choosing a country turns off double protection. Deleting a server leaves the pair saved. If either server is missing, the app stops when you try to connect. Press **Choose another server**, choose a replacement and save.

## What country do sites see?

The **Internet** page shows the country only after a check through the server. Until then you see your server’s name or **Free server**, with **Country not checked yet** underneath. In a server list, the country may still come from the server’s name.

## Leave out some countries

**Don’t connect through…** stands at the end of the window **Countries**. Mark the countries where you do not want to be, for example your own, and press **Done**. The automatic choice then skips servers there: your own ones, free servers, free proxies and the reserve.

- A running connection in such a country moves to another server at once.
- The name of a server can be wrong. After connecting the app asks `1.1.1.1` (or `www.cloudflare.com`) where it sees the server, and switches at once if that country is on your list. A server whose country nobody knows yet may be tried.
- With **Double protection**, the pair you have chosen stays.
- What you pick by hand wins. A country that you choose under **Countries** leaves the list, and a server that you pick yourself is used.
- If nothing is left, the page says so and offers **Change countries**. A connection that works is not ended for it.

The way without a server shows your own address, so this list says nothing about it. Turn on **Always hide my address** if you do not want that way.

**Always hide my address** looks at a server before it gets your traffic. The app asks `1.1.1.1` (or `www.cloudflare.com`) through that server which address it sees. A server that shows your own address, for example one at your home, is not used, and neither is one without an answer. The same holds when the app changes the server by itself, takes one from the reserve or connects again after a restart. If no server is left, the page says why.

## The icon next to the clock

With the page closed only the icon is left. Its shape changes with the connection:

| | macOS | Windows and Linux |
| --- | --- | --- |
| Connected | a full disc | a white dot in the corner |
| Not connected | a ring | the plain picture |
| Connection lost | a ring with a gap | a yellow ring with a gap in the corner |

The menu says **Connected: Netherlands** only when a check through the server has seen that country. Until then it says **Connected, country not checked yet**. **Another server** goes on through another working server at once. If there is none, the page **Internet** opens. Point at the icon to read the state in words.

An icon of your own, set with `--tray-icon`, does not show the connection dot or ring (it can still be tinted for gateway, checking or error states).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
