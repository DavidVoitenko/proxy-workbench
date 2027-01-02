# If something breaks while the VPN is on

[Русский](when-it-breaks.ru.md) · [Fix internet after a VPN](../start/fix-internet.md)

The app, a server, your network or the computer itself can stop at the worst moment. This page says what happens then, when the internet is back and what sites see meanwhile.

Protection in the table means the box **Stay offline if the connection drops** or **Always hide my address**, or the protection **Double** or **Through Tor**. With **Entire computer** the first one turns on by itself unless you untick it.

| What has happened | Without protection | With protection |
| --- | --- | --- |
| The network component of the app has crashed | Pages wait for a second or two, and the connection is back. With **Entire computer** sites open directly in that time. | Pages wait for a second or two. Nothing goes past the server. |
| One server has fallen silent | Another one from your list takes over after a few seconds. | The same. |
| All servers have fallen silent | After 5 to 20 seconds sites open directly, and the page says so. The app goes on asking the servers and returns by itself. | The internet stays closed until a server answers or you press **Disconnect**. |
| The network was gone, the Wi-Fi changed or the computer slept | The connection is back by itself, usually within ten seconds after the network. | The same, and nothing goes past the server. |
| The app itself has ended | The old settings are back in less than a second, and sites open directly. | The same: the protection works while the app is running. Open the app again, and it connects by itself. |
| **Entire computer** was ended by the system or a fault | Sites open directly. Connect again, and the system asks for the password. | The browser is closed within a second. Other programs go out directly, and the page says so. |
| The power was cut | After the start of the computer **Entire computer** is off and the internet is as usual. The browser may open no sites until you open the app, which puts the settings back within seconds. | The same. Then the app connects again and closes the way past the server. |

## What to do

1. Open the app. It repairs almost everything in the table by itself within seconds.
2. Does it say that the settings are not back? Press **Details**, then **Restore the settings**.
3. Is the app no longer on the computer? Open [Fix internet after a VPN](../start/fix-internet.md).

Do you want the VPN back by itself after the computer starts? Turn on **Connect when the computer starts**. For the first seconds sites still see your address.

## What the protection cannot do

- It lives with the app. When you quit the app or end it in the task manager, the internet opens directly. Nobody else would be left to open it.
- Without **Entire computer** it closes the browser and the programs that follow the system settings. All others go past the VPN at any time.
- An ordinary update closes the app and opens it again. For these seconds sites see your address.

## How we check it

The real app connects on Windows, macOS and Linux through a server of ours. Then something breaks at every moment: while connecting, connected, changing the server, pausing, disconnecting and right after a crash. We kill the app, its network component, the helper that puts the settings back, the process with administrator rights, one server, all servers, and everything at once. We freeze everything for 20 seconds like a sleep and turn the network card off.

An observer stands beside it. Five times a second it opens a page and writes down who has answered: our server, the internet itself or nobody. As often it asks the window of the app what it says. The check fails when pages do not open for more than 10 seconds, or 25 when all servers are silent. It fails when a page goes past the server under protection, when the window says something untrue for more than 7 seconds, and when any setting is left behind after disconnecting.

One gap is known and measured: when the process with administrator rights of **Entire computer** dies under protection, pages can go past the server for up to 0.7 seconds on Windows and Linux, until the browser is closed. More than 1.5 seconds is a fault. When the app itself is ended, the protection ends with it, and the check does not count that as a leak.

A whole virtual computer with Ubuntu checks the power cut, the sleep and the change of the network: it loses its power, falls asleep and gets another cable.

To run it yourself, open **Actions → Nobody stays without internet → Run workflow**. The scripts `packaging/native_checks/neverdark*.py` change real settings, so they work only on the disposable machines of GitHub.
