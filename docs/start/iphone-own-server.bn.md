---
layout: guide
lang: bn
title: "Apple ডিভাইসের জন্য নিজের IKEv2 সার্ভার"
description: "Apple ডিভাইসের জন্য নিজের IKEv2 সার্ভার · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# Apple ডিভাইসের জন্য নিজের IKEv2 সার্ভার

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

হোস্টিং প্যানেলে ফিঙ্গারপ্রিন্ট মিলিয়ে নিন। ঠিকানা, SSH কী ফাইলের পথ ও সার্ভারের পাবলিক কী বদলে নিন। ইনস্টল করার আগে পরিকল্পনাটি দেখুন।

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

একই Wi-Fi নেটওয়ার্কে কোড স্ক্যান করুন। কাউকে দেখাবেন না। VPN সেটিংস থেকে সংযোগ করুন। শুধু নিজে চালু করতে চাইলে প্রোফাইল তৈরির সময় `--no-always` যোগ করুন।

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

আপনার IKEv2 সার্ভার থেকে `.mobileconfig` ফাইল পেলে সেটি **Safari**-তে খুলুন (অন্য ব্রাউজার শুধু ফাইলটি সংরক্ষণ করে), **Allow** চাপুন এবং ৮ মিনিটের মধ্যে **Settings → Profile Downloaded → Install** খুলুন ([Apple](https://support.apple.com/102400))।

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

iPhone-এর অনুমতি বাতিল করতে VPN বন্ধ করে প্রোফাইলটি মুছুন এবং শেষ কমান্ডটি চালান।

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[iPhone-এর বিল্ট-ইন VPN: কী পারে আর কী পারে না](iphone-built-in-vpn.bn.md) · [iPhone-এর জন্য এমন VPN যা নিজে থেকেই সার্ভার বদলায়](iphone-auto-switch.bn.md)

কিছু কাজ করছে না? AI-কে জিজ্ঞেস করুন বা [Telegram](https://t.me/david1799) অথবা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পের টিমকে লিখুন।
