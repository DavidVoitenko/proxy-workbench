# Purpose choice, trial call, and faster server offer

Choose what you need the VPN for, run a 10-second trial voice call before ringing someone, check Telegram, WhatsApp, Discord and Zoom endpoints in the window, and switch when a faster server is available during a slow download.

All new options stay off or at their defaults until you choose them. Nothing changes for people who keep **Everything**.

## What for: Everything, Video, Calls, Games, AI

Right under the country selector on the **Internet** tab you can choose one of five targets:

- **Everything** (default): no extra probes are run, connection speed is unchanged.
- **Video**: compares up to 5 working servers with a bounded download (at most 1 MB each). Skipped on a metered network.
- **Calls**: checks UDP delay, spread and packet loss, giving extra weight to stability (spread).
- **Games**: checks UDP delay, spread and packet loss with tighter limits than calls.
- **AI**: uses the existing AI service selection and keeps one steady exit address.

The rules match the Android app (`native/android-vpn/engine/task.go`), so both programs rank servers the same way. Your existing protections (hidden address, double protection, country bans, checked-only filter) always win.

If no server meets the target, the app connects as usual and says so under the selector. Your choice stays saved when servers change.

## Trial call (10 seconds)

Open **Internet → Speed and cleanliness → Trial call** and press **Run trial call**.

- Sends a 10-second voice-sized UDP stream (160 bytes every 20 ms, hard cap of 512 KB total) between two own UDP channels through your server (and through a second working UDP server when available).
- Uses at most one STUN Binding Request per channel per echo server for address discovery, putting no repeated load on foreign STUN servers.
- Counts packet loss, round-trip delay, unevenness (jitter) and spread, then answers in three words: **Voice passes cleanly**, **Voice with interruptions**, or **Voice cannot pass**.
- If the result is not clean and switching is allowed, offers **Another server**.
- If the server lets no inbound UDP packets in, the window says so honestly and falls back to the short 20-packet STUN check.

A real voice or video call with an account was not tried. The trial call only tests whether a voice-sized UDP stream gets through your connection.

## Call apps: Telegram, WhatsApp, Discord, Zoom

In the **Call apps** card under **Speed and cleanliness**, choose **All** or one app (**Telegram**, **WhatsApp**, **Discord**, **Zoom**) and press **Check**.

- Checks UDP/STUN and official signaling endpoints through your current server without an account.
- If another working server answers better and switching is allowed, a button offers to switch to it.
- Desktop call apps need **Whole computer** mode so their UDP traffic actually goes through the tunnel.

## There is a faster server

While you are connected, the app watches only downloads that are already running. It never starts traffic on idle browsing.

When an ongoing download stays slow (below 2 Mbit/s) for long enough (20 seconds), the app compares 2 or 3 spare servers with a short capped download (up to 512 KB each). If a spare is significantly faster (at least 2.5 Mbit/s, at least 2x faster and at least 1 Mbit/s faster than now), one line appears under the purpose selector with **Switch** and **Dismiss** buttons.

- Never runs or offers during a call or game, with a pinned server, with double/sealed protection, or on a metered network.
- Appears at most once per server and never interrupts the running download.
- If your own internet line is slow, no offer appears because no spare is meaningfully faster.
- Never switches by itself unless you turn on **Switch to a faster server automatically when downloads stay slow** (off by default).
