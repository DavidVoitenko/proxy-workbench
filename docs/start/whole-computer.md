---
layout: guide
lang: en
title: "Choose what goes through the VPN"
description: "The whole computer or only the browser, all sites or only some of them."
entrance: open
order: 8
---

# Choose what goes through the VPN

[Русский](whole-computer.ru.md)

At the start the VPN serves the browser and most programs. Some programs ignore it and go online as before. One switch takes every program along.

**The switch you need: Entire computer**

## The whole computer

1. Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Press **Connect** and wait for **You are connected**.
3. Press **All ways and settings** and turn on **Entire computer**. You see **On, without a server** and no such switch? The app works without a server now. Press **Connect through a server**, then turn on **Entire computer**. To go through a server every time, choose **All ways and settings → Choose which sites go through the connection**, tick **Always hide my address**, press **Save** and connect again.
4. The system asks for permission. Enter your password on a Mac or Linux, or press **Yes** on Windows. If your Windows account has no administrator rights, Windows asks an administrator of this computer for a password. Without it the VPN still works for the browser. The window belongs to the system, and the app does not see the password.
5. Wait for the words **All browsers and apps** under the switch.

![The page All ways and settings with the switch Entire computer and the words All browsers and apps](../assets/screenshots/open/whole-computer.webp)

While the switch is on, the app uses only ways through a server. Turn it off, and the VPN again serves only the browser and most programs. Nothing is installed in the system, so it asks for permission again after you restart the app. You can [give the permission once](#connect-without-a-question-each-time).

## Connect without a question each time

After you have used **Entire computer** once, the same page offers **Do not ask any more**. Accept it, and the VPN for all programs turns on without a question, also after a restart of the computer.

1. Press **All ways and settings**, then **Do not ask any more**.
2. Read what will change and press **Allow**.
3. Answer in the window of the system. Wait for **Done. The VPN for the whole computer now turns on without a question.**
4. The VPN should also connect when you turn the computer on? Press **Choose which sites go through the connection**, tick **Connect when the computer starts** and press **Save**.

What you agree to:

- The app puts a helper into a folder that only an administrator can change. It works only while the VPN for the whole computer is on.
- The helper serves only your account of this computer. It starts only the network component whose checksum the app knows. If the app closes or crashes, the helper gives the internet settings back.
- Unsigned builds are not verified by a publisher certificate. Allow installation only if you got the app from a trusted source.
- Any program that you have started can then change the route of the whole computer's internet traffic without a password, including other users' traffic, open access from the local network, view connection details, or block the internet while that program runs. Your sites would then open through somebody else's server. If that worries you, keep the question.

To take the permission back, turn off **Entire computer** first, then open the same place, now called **No more questions**, and press **Ask me every time again**. It cannot be removed while the whole-computer VPN is active; if the helper is damaged, the system asks for a password. After an update of the app the system asks once more when you connect by hand (until then a compatible older helper may still work in the background). A helper with a known fault (including pre-generation legacy installs) is removed automatically when the repaired app starts (or once a busy session ends) and offers re-installation explicitly rather than reinstalling silently on a normal connect. [Removing the app](remove-the-app.md) the right way also removes the helper. Using a portable copy? Remove the helper first before deleting its folder. Going back to a version before 4.8.0 (such as 4.7.0)? Press the button first: that version does not know the helper and would leave it.

You do not see the offer? It appears after the first use of **Entire computer**. On a Mac and on Windows it needs the downloaded app, and on Linux a system with systemd. On a computer with several accounts only one of them can have this permission.

## Only some sites

1. Press **All ways and settings**, then **Choose which sites go through the connection**.
2. Choose one of three:
   - **Everything.**
   - **Only sites from my list.** All others open directly, as without a VPN.
   - **Everything except.** Good for your bank and other sites that refuse a VPN.
3. Type the sites, one per line.
4. Press **Save**.

Sites that open directly always see your own address.

Under **Ready-made site rules**, select sets, check which sites go directly and save. Sites outside the VPN see your IP. Agree only if that is what you want. Your own rules take priority. Clear the sets and save to keep just your rules.

## Only some programs

On Windows and Linux you can choose how the program list works:

1. Press **All ways and settings**, then **Choose which sites go through the connection**.
2. Under **Programs**, pick one of two:
   - **These programs without the VPN.** They go directly while everything else uses the VPN.
   - **Only these programs through the VPN.** Everything else goes directly, including its DNS.
3. Add the programs with **Choose a program**. If a program starts another one, such as a game launcher or a helper, add that file too.
4. For **Only these programs through the VPN**, turn on **Whole computer, every program (VPN)** as well and press **Save**. A system proxy cannot tell programs apart.

When **Only these programs through the VPN** is on and no server answers, only the listed programs lose connection. Keep **Stay offline if the connection drops** ticked: then they do not go directly either while the VPN restarts. A browser that is sent to the local port of the app by hand uses the VPN in this mode too. With an empty list, the **Connect** button stays off until you add a program.

On macOS, the system does not reliably tell the app which program opened a connection, so this choice is hidden there. Use the site lists above instead.

In the command line, pass `--device` and one or more `--only-app` paths:

```sh
proxy-workbench unblock up --device --only-app /usr/lib/firefox/firefox
```

## If the VPN breaks

So that sites do not see your real address when the VPN breaks off, open **All ways and settings → Choose which sites go through the connection**, tick **Stay offline if the connection drops** and press **Save**. Sites in the browser then wait until the VPN is back. Programs that ignore the VPN still go past it: for them turn on **Entire computer** as well. Quitting the app or pressing **Disconnect** ends this protection.

## If it did not work

- **You closed the window of the system.** Turn the switch on again and agree.
- **You allowed the helper, but the system still asks.** On a Mac open **System Settings → General → Login Items** and let Proxy Workbench run in the background. If that does not help, open **No more questions** and press **Ask me every time again**, then allow it anew.
- **You use a computer of your company or school.** It may not let you. Leave the switch off: the browser works without it.
- **Another VPN is on.** Turn the other one off first.
- **Linux does not show the switch.** The desktop needs `pkexec`. Install the package `polkit` (on some systems `pkexec`) and start the app again.
- **A site refuses to open.** Add it to **Everything except**.
- **The printer or the TV at home is not found.** Open [Use home devices with the VPN on](../vpn/nearby-devices.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
