---
layout: guide
lang: ar
title: "خادم IKEv2 خاص بك لأجهزة Apple"
description: "خادم IKEv2 خاص بك لأجهزة Apple · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# خادم IKEv2 خاص بك لأجهزة Apple

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

طابق البصمة مع لوحة الاستضافة. استبدل العنوان ومسار مفتاح SSH والمفتاح العام للخادم. راجع الخطة قبل تأكيد التثبيت.

```sh
proxy-workbench unblock server host-key SERVER_IP
```

**1.** `preview`

```sh
proxy-workbench unblock ikev2 preview --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..."
```

**2.** `install` · strongSwan

```sh
proxy-workbench unblock ikev2 install --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..." --output iphone.mobileconfig
```

## 2. iPhone / iPad · QR

امسح الرمز على شبكة Wi-Fi نفسها ولا تشاركه. اتصل من إعدادات VPN. للاتصال يدويًا فقط أضف ‎`--no-always`‎ عند إنشاء الملف.

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

إذا أعطاك خادم IKEv2 ملف `.mobileconfig`، فافتحه في **Safari** (المتصفحات الأخرى تحفظ الملف فقط)، واضغط **السماح**، وخلال 8 دقائق افتح **الإعدادات ← تم تنزيل ملف التعريف ← تثبيت** ([Apple](https://support.apple.com/102400)).

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

لإلغاء وصول iPhone افصل VPN واحذف ملف التعريف ثم نفّذ الأمر الأخير.

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[VPN المدمج في iPhone: ما الذي يمكنه فعله وما الذي لا يمكنه فعله](iphone-built-in-vpn.ar.md) · [VPN على iPhone يبدّل الخوادم تلقائيًا](iphone-auto-switch.ar.md)

هل واجهت مشكلة؟ اسأل مساعدًا بالذكاء الاصطناعي أو راسل فريق المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
