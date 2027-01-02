# Give others access
[Русский](access-for-others.ru.md)

You can share your internet with someone you trust or use a friend’s connection by invitation. With Snowflake, your computer can also relay encrypted traffic to Tor for people who cannot reach it directly.

## Decide how much to share and for how long

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Under **With other people**, choose **Share internet with someone close** (the button is also inside **Share the app**).
4. Under **Number of people**, enter how many guests to invite, from 1 to 20. Choosing a smaller number next time won’t remove existing guests.
5. Under **Traffic per day, MB**, enter a limit from 50 to 1,000,000. Each guest gets that much every day. Uploads and downloads both count.
6. Under **For how many days**, choose a term from 1 to 365 days. Access ends automatically.

## Check which ports will open and send an invitation

Sites see your IP address when a guest visits them. Your provider can see which sites they visit. Check that your provider allows sharing.

1. In **Share internet with someone close**, press **See what will change**. Sharing is still off.
2. Check the proposed ports for your computer and router. The router may assign a different port at startup.
3. If you agree, tick **I trust these people and understand the risk**.
4. Press **Start sharing**. Keep the app running and the computer awake.
5. Press **Copy invitation** in one guest’s row. Right after you start sharing, the button below the list copies all the invitations together.
6. Send that guest the invitation in a private message. Anyone who has it can use your connection.

## Share without an open port

Does the app say that your provider does not let others connect to this computer? Then your computer and your guest can find each other through a meeting point. It introduces both sides and neither carries nor sees the traffic.

1. In **Share internet with someone close**, open **Without an open port: through a meeting point**.
2. Press **Check this way**. Nothing opens yet.
3. If this network can do it, press **See what will change** in the form above and go on as usual. To return to a port on the router, press **Back to a port on the router**.
4. Send the new invitation. Your guest needs Proxy Workbench, Workbench VPN on Android or another app that knows Hysteria 2 with a meeting point (Realms).

When your address changes, the invitations go on working. The meeting point learns the addresses of both sides. The public one promises nothing, UDP has to work, and some networks cannot meet. [All the details and a meeting point of your own](../start/home-exit.md#meeting).

If you have chosen to hide your address, the app asks before it starts sharing: your guests and the sites they open will see it.

## Go online through a friend’s computer

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Expand **For experienced people**.
4. Choose **Internet from somebody close**.
5. Paste the whole invitation into **Invitation**.
6. Press **Add**. One invitation can add two ways to connect.
7. Press **Connect** if it appears. If you are already connected, adding the invitation does not switch servers.

Have several servers? Under **For experienced people**, open **My servers**. Look for **In use** beside the server your friend sent you. To switch to it, press **Use** in its row.

If only certain sites use the connection, **Use my servers for all sites** lets you include the rest. Never enter passwords or use online banking through a stranger’s server or proxy.

## Check each guest’s usage or give their place to someone else

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Under **With other people**, open **Share internet with someone close**. The number beside each guest is their total usage so far. The figure above the list is today’s usage for all guests together.
4. To revoke one invitation, press **Turn off** in that guest’s row. Other guests keep access. Those using Hysteria 2 may need to reconnect.
5. Press **Invite somebody new** to fill the vacant place.
6. Press **Copy invitation** in the new guest’s row. This invitation is for that person alone.

To disconnect everyone at once, press **Stop sharing**. The app keeps the guest list. Old invitations may work again when you restart sharing. To remove a guest for good, use **Turn off** before you stop.

## Set hours and data limits for Snowflake

Install the Tor Project’s `snowflake-proxy` program separately before you begin.

1. Open Proxy Workbench and choose **Internet** on the left.
2. Press **All ways and settings**.
3. Under **With other people**, choose **Help people you do not know**.
4. If the app hasn’t found `snowflake-proxy`, use **Choose…** to select it. If you do not have it yet, the section shows **Open the Snowflake site**.
5. Under **People at the same time**, enter a number from 1 to 100.

- **Traffic per day, MB**. Enter a daily limit or leave this blank for no limit. Snowflake reports usage once a minute, so you may go over the limit before it pauses.
- **From what time** and **Until what time**. Use local time. You can start in the evening and finish the next morning. Leave both blank for all day.
- **Also on battery**. Leave this unchecked to pause when the system reports that the computer is on battery power.
- **Also when the internet is paid by traffic**. Leave this unchecked to pause when the system detects a metered connection. If the system cannot tell, Snowflake may keep running.

## Start or stop helping people reach Tor

1. In **Help people you do not know**, press **See what will change**.
2. Read the warnings. The people you help and the Tor Project see your IP address. Websites see a Tor exit server’s address. Relaying traffic can slow down your uploads.
3. If you agree, tick **I have read this and want to help**.
4. Press **Start helping**. Snowflake starts again with Proxy Workbench and follows your schedule.
5. When you want to turn it off or change the limits, press **Stop helping**. The settings appear again.

## If it did not work

- **This does not look like a link or a proxy. Copy it once more, from the first letter to the last.** Ask your friend to use **Copy invitation** in your row and send you the whole text.
- **Your provider does not let others connect to this computer. Try another provider or set up your own server.** Try sharing from a network that allows incoming connections.
- **Many homes behind one address, or two routers at home?** Try to [share without an open port](#share-without-an-open-port).
- **Your friend’s computer does not answer.** If the invitation goes through a meeting point, open **Family and friends → A home that does not answer** and press **Find out why**.
- **The earlier invitation no longer works. Copy it again and send the new one.** Press **Copy invitation** beside the affected guest and send it privately.
- **The program was not found or is not the right one. Check the full path to the file.** Use **Choose…** to select the installed `snowflake-proxy` file.
- **Fill in both times or leave both empty.** For help around the clock, clear both time fields.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
