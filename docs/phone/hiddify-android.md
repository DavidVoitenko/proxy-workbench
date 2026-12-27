# Import and refresh a private subscription in Hiddify for Android

Use **Personal proxy links · Base64** for this workflow. The list carries
HTTPS exits without routing rules. Base64 is readable. Keep the invitation,
profile and subscription address private. If you need site rules or UDP
blocking, use the corresponding structured profile in its intended client.
[Hiddify Core can discard rules during conversion](device-bundle.md#check-a-hiddify-core-import).

If you only want to open blocked sites, start with
[Workbench VPN](personal-vpn-android.md#open-blocked-sites). It takes a key from a
link, a QR code or a file, chooses a working one itself and also works without
a server.

## Add one device

1. Install the [official Hiddify app](https://hiddify.com/app/How-to-install-Hiddify-app/)
   and complete first launch. Join the agreed private network. The phone
   must already trust the HTTPS certificate. Stop on any certificate warning.
2. In Workbench, [configure private HTTPS sharing](../vpn/vpn-share-tls.md#invite-one-device).
   Open **Sources → VPN setup**, choose your own checked HTTPS exits and
   **Personal proxy links · Base64**. Check the lifetime and credentials
   decision. Confirm **Invite a device via HTTPS** for this device alone.
3. Scan the one-time QR with the phone camera. On the invitation page choose
   **Android** and **Hiddify · Android** explicitly. **Match the profile**
   keeps Base64 import manual. Tap **Activate invitation**, then
   **Check subscription**. A successful check confirms the current file.
4. Within one minute of activation, tap **Open in Hiddify**. The registered
   app receives the private address. Check the app name and the server
   address in **Add profile?** before tapping **OK**. Cancel if either
   differs. Look for **Proxy Workbench** on the home screen. You can leave
   the VPN disconnected while checking the profile.

If your browser blocks the [Hiddify import link](https://hiddify.com/app/URL-Scheme/),
use **Copy subscription URL** after verification. Add it as a remote
subscription in Hiddify and clear the clipboard. Never paste the URL into
a search box or a support message. If the invitation page has cleared the
link, ask the owner to revoke it before issuing another.

## Update and revoke

In **Sources → Device subscription updates**, match the device ID and
[edit the selection and interval](../vpn/vpn-subscription.md#refresh-an-activated-device).
Confirm **Save for the next update**. Keep Workbench reachable and the
original exits freshly checked.

On the same Hiddify profile tap **Update profile** next to the name. In
[Edit → Config Editor](https://hiddify.com/app/Import-export-settings-and-edit-profile/)
inspect the expected exits without changing the file. Keep the screen
private. On the desktop, use **Refresh devices** to check the last response.
A server response alone cannot confirm what the app saved.

**Revoke** in VPN setup stops future downloads. Delete the saved profile
separately in Hiddify. Change any exposed proxy credentials as well.

## With Workbench VPN on the same phone

Android runs one VPN at a time. Connecting in Hiddify stops Workbench VPN, and the
other way round. The profiles and keys of both apps stay. While Hiddify is
connected, **A site does not open?** in Workbench VPN asks you to turn
the other VPN off, because the answer would describe its route.

## Проверка на Android

Чтобы просто открыть заблокированные сайты, удобнее
[Workbench VPN](personal-vpn-android.md#коротко-по-русски). Одновременно на телефоне
работает только один VPN: подключение в Hiddify остановит Workbench VPN и наоборот.

В **Источники → Настройки VPN** выберите свои проверенные HTTPS-выходы и
**Ссылки на личные прокси · Base64**. Проверьте срок и решение о передаче
учётных данных. Подтвердите отдельное приглашение для телефона. На телефоне
выберите **Android → Hiddify · Android**, активируйте приглашение и нажмите
**Проверить подписку**, затем **Открыть в Hiddify**. Сверьте адрес сервера
перед подтверждением. При ошибке сертификата остановитесь.

После изменения состава в **Источники → Обновления подписок устройств**
нажмите **Update profile** у того же профиля **Proxy Workbench**. Проверьте
состав в приложении. Отзыв прекращает загрузки. Удалите сохранённую копию
на телефоне отдельно.

## Verification scope

The [official Hiddify 5.9.15 ARM64 APK](https://github.com/hiddify/hiddify-app/releases/tag/v5.9.15)
ran on disposable ReDroid 13 with no external network. A test Android
WebView opened a decoded Workbench QR image, verified the profile over
TLS and passed the user-selected link to the installed app. Hiddify asked
for confirmation and made its own HTTPS request. Omitting the optional
name fragment let Hiddify display the server's **Proxy Workbench** title
without a literal `%20`.

A manual refresh on the same record changed two synthetic HTTPS exits to
one. The saved interval changed from one hour to four. The remaining exit
kept TLS enabled. After revocation the server returned empty HTTP 404
responses. Hiddify displayed **Subscription not found** and kept its last
configuration. The [offline regression tests](../../tests/vpn/sharing/test_hiddify246.py)
exercise the web handoff and HTTPS contract without installing an app.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
