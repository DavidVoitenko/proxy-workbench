# Private subscriptions in FlClash for Android

A Clash profile keeps routing rules and proxy groups, which this guide is about.
To open blocked sites with a key, a QR code or without any server use
[Workbench VPN](personal-vpn-android.md#open-blocked-sites) instead. It refuses
Clash files and says so.

## Import a Clash profile

1. Install [FlClash from the publisher](https://github.com/concord-net/FlClash/releases/tag/v0.9.6).
   Open the app and read its first-run notice. Leave the VPN stopped for
   this check. The phone must be on the permitted network. Both the browser
   and FlClash must trust the [private HTTPS server](../vpn/vpn-share-tls.md).
   Stop on a certificate warning.
2. In **Sources → VPN setup**, choose **Clash** and two of your own
   checked HTTPS exits. Leave credentials out for this check. Select
   [**Invite a device via HTTPS**](../vpn/vpn-share-tls.md#invite-one-device)
   and confirm the selection. Keep Workbench running.
3. Scan the invitation QR on Android. On the page, select **Android**
   and **Match the profile**. Tap **Activate invitation → Check
   subscription → Open in Clash**. Check the offered app before continuing.
   Cancel if the handler is unfamiliar. Keep the QR, address and any
   screenshots private.
4. In FlClash, check the HTTPS address in **Add profile**. Select
   **Confirm** to let FlClash download its own copy. The browser check
   alone cannot add a profile to the app.

## Refresh the same subscription

1. In **Sources → Device subscription updates**, [edit the activated
   device](../vpn/vpn-subscription.md#refresh-an-activated-device). Select one
   of the original exits, set the number to one and confirm **Save for the
   next update**.
2. In FlClash, open **Profiles**. With a single remote subscription, look
   for **Remote** under the server's IP address and tap **Update** in the
   toolbar. If you have other subscriptions, check which ones a bulk
   update will contact before using it.
3. In Workbench, choose **Refresh devices** and compare the latest
   successful response with the selected exit. The server can confirm
   sending the file. Check the imported selection in FlClash too.

Keep [successful checks](../vpn/vpn-personal.md#eligibility-and-invalidation)
for **all** originally approved exits less than 15 minutes old. A phone
refresh does not run those checks. If the server refuses the request,
check the original selection, access deadline and revocation status.
Issue a fresh invitation if the old access has ended.

## With Workbench VPN on the same phone

Android runs one VPN at a time. Starting FlClash stops Workbench VPN, and
connecting there stops FlClash. Turn FlClash off before you check a site or a
server address in Workbench VPN.

## Stop downloads

Choose **Revoke** for this device in **VPN setup**. Delete the saved
profile in FlClash separately. The last download can still provide
working exits. Change any exposed proxy credentials at the provider.

## Android verification

[FlClash 0.9.6 ARM64](https://github.com/concord-net/FlClash/releases/tag/v0.9.6)
ran in ReDroid 13 on a closed virtual network. Android WebView opened
a rendered QR invitation and sent the checked link directly to the
installed FlClash package. The app displayed the private URL in the
confirmation dialog, then named the **Remote** profile after the
server IP address. Its YAML file matched the Workbench HTTPS response
byte for byte, first with two synthetic HTTPS exits and then with one.
A further **Update** fetched the unchanged file again. After revocation
the running listener returned an empty 404 and FlClash kept the last
one-exit profile.

Run
`python -m unittest -v tests.native.test_flclash246` for the Workbench side over
loopback HTTPS. That command needs no Android device.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
