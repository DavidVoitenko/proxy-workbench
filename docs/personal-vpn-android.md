# Use a private Android VPN pool

[Workbench VPN](../native/android-vpn/README.md) is a standalone GPL-3.0
Android client for your own Trojan/TLS servers. The source builds an
**unsigned** arm64 APK for Android 10 and newer. An optional
[disposable test build](../native/android-vpn/README.md#build-a-disposable-test-apk)
has a separate package identifier and a one-time signing key. No publisher-signed release is provided.
The [Android instrumentation check](../native/android-vpn/README.md#reproducible-android-acceptance-b28)
can prepare a matched test pair without contacting a device. It requires
the build cache. The host checks verified the signatures and app payload.
The Android VPN consent, device routing and recovery tests on a phone remain
outstanding. See the [build and device checklist](../native/android-vpn/README.md).

## Export from Workbench

Use only [private servers and HTTPS test targets you operate](personal-nodes.md).
Install the [pinned desktop Mihomo](vpn-distribution.md) before checking.
The phone has its own embedded core. The imported pool is stored on the device. It needs no
connection to Desktop.

**The file contains plaintext passwords.** It does not carry desktop
destination restrictions. When you allow the VPN, other apps can send
traffic to any destination through the selected server. Use dedicated
credentials and a secure local transfer.

In the private node panel, run a check. Choose **Android pool**, review the
passed Trojan rows, and enter their numbers in import order, e.g. `2,1`.
Choose **Review Android pool**. Confirm ownership, credential export and
the broader device scope, then choose **Recheck and download pool.txt**.

For the command line, specify a new private output directory and preview first.

```sh
proxy-workbench node-port --data "$DATA" --conf "$CONF" --target "$TARGET" \
  --android-pool 2,1 --output "$OUTPUT"
```

Check the proposed rows and target. Set `APPROVAL` to the preview's
`confirm` value and repeat within five minutes with the same arguments.

```sh
proxy-workbench node-port --data "$DATA" --conf "$CONF" --target "$TARGET" \
  --android-pool 2,1 --output "$OUTPUT" --confirm "$APPROVAL" \
  --confirm-owner --confirm-credentials --confirm-device-pool
```

The result is `$OUTPUT/pool.txt` only if all selected rows pass again.
Each line contains one `trojan://PASSWORD@IPV4:PORT?sni=DNS_NAME` entry.
Use distinct public IPv4 and port pairs, a lowercase certificate name and
12–128 ASCII letters, digits, hyphens or underscores for the password.
Up to eight entries and 4,096 bytes are accepted. An incompatible row
rejects the entire export. You can also prepare this local file yourself.

## On the phone

1. Open **Открыть файл** and choose the private file. Review the servers,
   enter the public IPv4 of a DNS resolver you approve, and tap **Подтверждаю**.
   The resolver must accept TCP and UDP port 53 from your servers. The
   encrypted pool replaces any previous entries. Remove plaintext copies.
2. Choose a server. To allow trying the rest of the approved list after
   a failed DNS check, select **Если проверка DNS не пройдёт…** before
   connecting. Tap **Подключить**. Approve Android's VPN prompt.
   The phone checks a DNS answer through that server at startup and every
   15 minutes. No public checking service or proxy listener is required.
3. Use **Переподключить и проверить** for an immediate retry or choose
   another row and tap **Переключить сервер**. Recovery retries only the
   current server unless you approved the rest of the pool. With approval
   a failed DNS check advances through the list. If all fail, the service
   waits 15 minutes before trying again. A successful TCP DNS check does
   not verify UDP, IPv6 or every application.
4. Tap **Отключить** in the app or notification to return to ordinary
   networking. To forget the encrypted pool and its key tap **Удалить пул**.

The app routes both IP families through Android's
[VpnService](https://developer.android.com/develop/connectivity/vpn) and
excludes its own UID for the encrypted transport. Ordinary DNS can be
visible between your server and resolver. There is no always-on mode.
Revocation or termination of the app can restore ordinary networking.

## Verification scope

A Linux ARM64 guest without an external adapter ran Workbench with two
test servers. The CLI refused missing permissions, rejected a reordered
selection and issued no pool after an HTTP 429. After two 204 replies,
the private file was written with mode 0600. The Android Java parser
read the same bytes and found two servers. The [Desktop scenario](../tests/test_androidpool219.py)
checked the download in Chrome using simulated measurements.

The app's Go core was also compiled for Linux ARM64 and given a real TUN
descriptor over a Unix socket. Both approved servers delivered HTTPS over IPv4 and IPv6,
DNS over TCP and UDP, and a QUIC transfer. The isolated link recorded
238 packets with no unexpected egress and no capture drops. The wrong password failed the DNS check and did not reach the
service. Closing the control channel stopped the child. These tests cover
the shared code. They do not prove Android service startup, background
recovery, Keystore protection, the consent dialog, or device routing.
