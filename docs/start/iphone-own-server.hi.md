---
layout: guide
lang: hi
title: "Apple डिवाइस के लिए अपना IKEv2 सर्वर"
description: "Apple डिवाइस के लिए अपना IKEv2 सर्वर · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# Apple डिवाइस के लिए अपना IKEv2 सर्वर

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

होस्टिंग पैनल से फ़िंगरप्रिंट मिलाएँ। पता, SSH कुंजी की फ़ाइल का पथ और सर्वर की सार्वजनिक कुंजी बदलें। इंस्टॉल करने की पुष्टि से पहले बदलाव पढ़ें।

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

उसी वाई-फ़ाई पर कोड स्कैन करें। इसे किसी को न दिखाएँ। VPN सेटिंग से कनेक्ट करें। सिर्फ़ खुद कनेक्ट करने के लिए प्रोफ़ाइल बनाते समय `--no-always` जोड़ें।

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

अगर आपका IKEv2 सर्वर `.mobileconfig` फ़ाइल देता है, तो उसे **Safari** में खोलें (बाकी ब्राउज़र सिर्फ़ फ़ाइल सहेजते हैं), **Allow** पर टैप करें और 8 मिनट के अंदर **Settings → Profile Downloaded → Install** खोलें ([Apple](https://support.apple.com/102400))।

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

iPhone की पहुँच रद्द करने के लिए VPN बंद करें, प्रोफ़ाइल हटाएँ और आखिरी कमांड चलाएँ।

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[iPhone का इनबिल्ट VPN: यह क्या कर सकता है और क्या नहीं](iphone-built-in-vpn.hi.md) · [iPhone पर अपने आप सर्वर बदलने वाला VPN](iphone-auto-switch.hi.md)

कुछ काम नहीं कर रहा? AI से पूछें या [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर प्रोजेक्ट को लिखें।
