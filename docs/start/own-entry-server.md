---
layout: guide
lang: en
title: "Your own entry server for a network with approved sites"
description: "Test an address before you pay for more, then join two servers into one way out."
entrance: expert
order: 32
---

# Your own entry server for a network with approved sites

[Русский](own-entry-server.ru.md)

First read [Only approved sites open](allowed-sites-only.md): it says what this costs, who will know you and why nobody can promise the result.

So far the app knows the approved sites of one country only, and this way needs them. Elsewhere the first check gives no clear answer.

You need [your own server abroad](own-server.md) and money for a second server inside the country, the entry server. The app checks whether the network lets its address through before you go on.

**The button you need: Check from this computer**

## What to do

Open Proxy Workbench and choose **Internet** on the left. No app yet? [Download it](https://proxyworkbench.com/download.html) and [open it safely](../program/download-warnings.md#if-your-system-warns-about-a-download). Press **All ways and settings → Find out why a site does not open**, then **Only a few sites open here**. The app leads you through seven steps.

1. **Check the network.** Turn off any VPN and connect the computer to the [hotspot of your phone](allowed-sites-only.md#on-a-computer). Press **Check from this computer**.
2. **A server abroad.** Choose your server abroad and press **Continue**.
3. **Whose name is on the server.** Read the warning. Go on only if you accept it: tick **I understand that the provider knows who I am** and press **Continue**.
4. **Rent a server inside the country.** Order the cheapest one, by the hour. The app shows a line that starts with `ssh-ed25519`: paste it where the order asks for an SSH key. Type the address of the new server and press **Continue**.
5. **Check its address.** On the phone’s hotspot again, press **Check from this computer**. This check decides.
   - **The address opens.** Go to step 6.
   - **It does not.** If the server did not answer at all and the app cannot be sure it is blocked, first check in the hosting panel that it is running and port 443 is open, then check again. Otherwise order a new address first and delete the old server after that (or you may get the same one back). Type the new address and press **Take another address**.
6. **Set the server up.** Connect the computer to its usual internet, check the SSH **User** (usually `root`) and **SSH port** (usually `22`), and press **Start setting up**. Compare the fingerprint with the one on the hosting site. The same? Press **They are the same**, read the list of changes that appears and press **Set up the server**.
7. **Check both servers together.** Go back to the hotspot and press **Check from this computer**. When you see **Everything works**, press **Connect**.

<!-- screenshot: ../assets/screenshots/open/entry-check.png | alt: The app shows whether the network lets the address of the entry server through -->

**One thing to know.** Decide beforehand how much you are ready to lose. If you enter the price in **What you paid, if you want to count**, the app adds up what you spent.

## If it did not work

- **Three addresses in a row did not pass.** Press **Another provider** (it becomes the first button after three failed addresses at the same provider) or stop here. More tries at the same place rarely help.
- **You cannot check from this computer.** **Ask someone who is there** makes a link (valid for 30 minutes). That person opens **Only a few sites open here → Somebody asked me to check** in their copy of the app, pastes the link into **Link with the task**, presses **Check**, and sends back the answer. You paste it into **Answer from the device** and press **Accept the answer**.
- **It worked and then stopped.** Open the same section and check again. The app says which of the two servers does not answer.
- **You give up.** Delete both servers on the hosting sites, or you will keep paying.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
