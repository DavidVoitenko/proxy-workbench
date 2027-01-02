---
layout: guide
lang: en
title: "Certificate error: tampering or a normal network?"
description: "What to check when the browser warns about a certificate, so you can tell spoofing from a clock, Wi-Fi or work network issue."
entrance: both
order: 2.5
---

# Certificate error: tampering or a normal network?

[Русский](certificate-error.ru.md)

Your browser warns about a site certificate or says the connection is not private, and you need to know whether it is safe to continue.

1. Stop and do not click through. Never enter passwords, card details or codes on a page with a certificate warning.
2. Check your device date and time. A wrong clock or time zone makes valid certificates look expired or not yet valid ([Chrome help](https://support.google.com/chrome/answer/6098869), [Firefox help](https://support.mozilla.org/kb/troubleshoot-security-error-codes-secure-websites)). Set automatic time and reload.
3. Check public Wi-Fi and strangers’ servers. If a hotel or cafe requires sign-in, open it from your Wi-Fi settings. If you use a free server or proxy, try a different server. Read about [certificate checks](../vpn/certificate-errors.md) and how the app handles public servers ([Protection from strangers’ servers](../vpn/strangers-servers.md)).
4. Check for a work network or antivirus HTTPS scanner. Open the warning details to see the certificate issuer and ask your IT administrator. To test your own internal HTTPS service manually in **My proxies**, approve only the administrator’s SHA-256 verified root for that single site — browser and system trust stay unchanged ([Corporate CA for one service](../gateway/personal-ca.md), [Corporate CA](../gateway/corporate-ca.md), in Russian).
5. Check who is sharing the app over Wi-Fi. When you use [Pass the app on without internet](without-internet.md), the browser may warn you about the local certificate. Only use a QR code shown by someone you trust. Check the address on their screen before entering the number.
6. Check if only this one site fails across networks. If other HTTPS sites open normally on different networks, the site owner may have an expired or misconfigured certificate.

## If it did not work or you already continued

Close the page. Switch to a trusted connection or [your own server](own-server.md). If you entered a password or card number after a warning, follow the recovery steps in [How safe is it?](is-it-safe.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
