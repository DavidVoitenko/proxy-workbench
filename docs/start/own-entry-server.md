---
layout: guide
lang: en
title: "Your own entry server for a network with allowed sites"
description: "Test an address before you pay for more, then join two servers into one way out."
entrance: open
order: 10
---

# Your own entry server for a network with allowed sites

[Русский](own-entry-server.ru.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **You need a version newer than 3.3.3.** The number is at the bottom of the app page. If the [list of releases](https://github.com/DavidVoitenko/proxy-workbench/releases) has nothing newer, these buttons are not in the app yet.
<!-- {% endcomment %} -->

First read [Only a few allowed sites open](allowed-sites-only.md): it says what this costs, who will know you and why nobody can guarantee the result.

You need [a key to a server abroad](own-server.md) and money for a second server inside the country. The app checks whether the network lets its address through before you go on.

**The button you need: Check from this computer**

## What to do

Choose **Open internet**, then **Why does this site not open?** and **Only a few sites open here**. The app leads you through seven steps.

1. **Check the network.** Turn off any VPN and connect the computer to the [hotspot of your phone](allowed-sites-only.md#what-to-check-first). Click **Check from this computer**.
2. **A server abroad.** Choose the key to your server abroad and click **Continue**.
3. **Whose name is on the server.** Read the warning. Go on only if you accept it: tick **I understand that the provider knows who I am** and click **Continue**.
4. **Rent a server inside the country.** Order the cheapest one, by the hour. The app shows a line that starts with `ssh-ed25519`: paste it where the order asks for an SSH key. Type the address of the new server and what you paid, then click **Continue**.
5. **Check its address.** On the phone's hotspot again, click **Check from this computer**. This check decides.
   - **The address opens.** Go to step 6.
   - **It does not.** Order a new address first and delete the old server after that. Otherwise you may get the same one back. Then type the new address and click **Take another address**.
6. **Set the server up.** Connect the computer to its usual internet and click **Start setting up**. Compare the fingerprint with the one on the hosting site. The same? Click **They are the same**, read the list of changes and click **Set up the server**.
7. **Check both servers together.** Go back to the hotspot and click **Check from this computer**. When you see **Everything works**, click **Connect**.

<!-- screenshot: ../assets/screenshots/open/entry-check.png | alt: The app shows whether the network lets the address of the entry server through -->

The app adds up what you paid, so you see what you have spent.

## If it did not work

- **Three addresses in a row did not pass.** Choose **Another provider** or stop here. More tries at the same place rarely help.
- **You cannot check from this computer.** **Ask someone who is there** makes a link. That person opens it in their copy of the app and sends you the answer.
- **It worked and then stopped.** Open the same section and check again. The app says which of the two servers does not answer.
- **You give up.** Delete both servers on the hosting sites, or you will keep paying.

Did it not work? Ask an AI, or write to the [support of the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).
