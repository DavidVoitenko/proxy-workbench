# What you use the VPN for, a trial call and a faster server

[Русский](test-call.ru.md)

One server loads video quickly but lets no calls through. Another one is fine for a talk but slow. This page shows how to get a server for what you do, how to learn in ten seconds whether a voice gets through, and what to do when a download crawls.

## Say what the VPN is for

On the **Internet** tab, under the country, there is a line **What for**: **Everything**, **Video**, **Calls**, **Games**, **AI**.

- **Everything** is set from the start. The app works as before and checks nothing extra.
- **Video** compares the speed. Up to 1 MB is loaded from Cloudflare or CacheFly through each of the five best servers, one after the other. A server suits if it gives at least 2 Mbit/s. In a network that counts traffic there is no such comparison.
- **Calls** and **Games** look at the delay, its unevenness and the losses. Ten short questions go through each server to servers of Cloudflare and Google. Games ask for more.
- **AI** looks which AI services open through each server and takes the one with the most. If you have named the services you need in the settings, only those are checked.

Only the servers of the present connection are compared. They work anyway, and their owners see your address anyway. Cloudflare, Google and CacheFly see the address of the server and not yours.

The best server is used at once. What is open already ends on the old one. The choice is saved: for the next connection, and for the moment when a server stops answering. Then the next one that suits takes its place. The Android app chooses by the same numbers.

If none suits, the connection stays as it was, and the line says so. The app changes nothing when you have fixed a server or an order of servers, when double protection, Tor or game mode is on, and while you are talking.

## Make a trial call

Connect and open **Internet → Speed and cleanliness → Trial call**. Press **Try a call**.

The app opens two channels of its own and for ten seconds sends as much as a voice takes between them, both ways. If there is a second suitable server, the far end stands behind it, as with a real friend. The answer is one of three:

- **Voice passes cleanly.** No more than 1% is lost, and the delay one way is no more than 150 ms.
- **Voice with gaps.** You can talk, but words will get lost or come late.
- **Voice cannot pass.** More than a fifth is lost, the delay is more than a second, or the server lets no data of calls through.

If the result is not clean, the button **Another server** appears. The server that it finds is pinned. You can return to the automatic choice in the list of servers.

When it went badly with the second server, the app tries yours alone for five more seconds, so that it is not blamed for the losses of another one. All of it takes no more than 1 MB. A server of Cloudflare or Google tells the address of each channel, one question for each. The stream itself does not go to them.

Some servers let nobody in from outside. Then the app says so and makes a short check with 20 questions. Calls through such a server often work all the same, because the apps have servers of their own in the middle.

A trial call is about the way for the voice. The app makes no real call with your account and does not know whether the other app will allow one. If only sites from a list go through the VPN, the check does not start: it would go past the server.

## Check Telegram, WhatsApp, Discord and Zoom

The card **Apps for calls** stands below the trial call. Choose an app or **All** and press **Check**. The app looks whether the addresses of that service answer through your server and whether the data of calls gets through. No account is needed.

If there is a server through which everything passes, a button **Switch to** with its name appears. Separate programs go through the VPN only when it is on for the whole computer.

## When a download is slow

The app sees the speed of what you are loading anyway. If it stays below 2 Mbit/s for 20 seconds in a row, the app compares your server with three spare ones: up to 0.5 MB through each, no more than 2 MB together.

If a spare one is at least twice as fast and gives at least 2.5 Mbit/s, one line appears below **What for**: which server is faster, and by how much. **Switch** uses it for everything new. The download in progress ends quietly on the old server. To make it faster, start it again or resume it in the browser. The cross removes the line, and it does not come back for this server until the next connection.

There is no line when your own internet or the site itself is slow: another server would not help. Nothing is compared during a call or a game, with a pinned server, with two servers in a row, and in a network that counts traffic. Browsers make some downloads in the same way as calls (QUIC). The app cannot tell them apart and then keeps quiet.

The app does not change the server by itself. If you want it to switch without asking, turn that on in the card **When a download is slow** under **Speed and cleanliness**.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
