---
layout: guide
lang: my
title: "Apple စက်များအတွက် ကိုယ်ပိုင် IKEv2 ဆာဗာ"
description: "Apple စက်များအတွက် ကိုယ်ပိုင် IKEv2 ဆာဗာ · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# Apple စက်များအတွက် ကိုယ်ပိုင် IKEv2 ဆာဗာ

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

ဆာဗာထိန်းချုပ်မှုစာမျက်နှာမှ လက်ဗွေနှင့် တိုက်စစ်ပါ။ လိပ်စာ၊ SSH ကီးဖိုင်လမ်းကြောင်းနှင့် ဆာဗာ၏ အများသုံးကီးကို အစားထိုးပါ။ မတပ်ဆင်မီ အပြောင်းအလဲများကို စစ်ပါ။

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

တူညီသော Wi-Fi မှ ကုဒ်ကို စကင်ဖတ်ပါ။ မည်သူ့ကိုမျှ မပြပါနှင့်။ VPN ဆက်တင်မှ ချိတ်ပါ။ ကိုယ်တိုင်သာ ချိတ်လိုလျှင် ပရိုဖိုင်ဖန်တီးချိန်တွင် `--no-always` ထည့်ပါ။

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

သင့် IKEv2 ဆာဗာက `.mobileconfig` ဖိုင် ပေးလျှင် **Safari** တွင် ဖွင့်ပါ (အခြားဘရောက်ဇာများက ဖိုင်ကို သိမ်းရုံသာ သိမ်းပေးသည်)၊ **Allow** ကို နှိပ်ပြီး 8 မိနစ်အတွင်း **Settings → Profile Downloaded → Install** ကို ဖွင့်ပါ ([Apple](https://support.apple.com/102400))။

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

iPhone ခွင့်ပြုချက် ရုပ်သိမ်းရန် VPN ဖြုတ်ပြီး ပရိုဖိုင်ဖျက်ပါ။ နောက်ဆုံးအမိန့်ကို သုံးပါ။

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[iPhone တွင် ပါဝင်ပြီးသား VPN: ဘာလုပ်နိုင်ပြီး ဘာမလုပ်နိုင်သလဲ](iphone-built-in-vpn.my.md) · [ဆာဗာကို အလိုအလျောက် ပြောင်းပေးသည့် iPhone VPN](iphone-auto-switch.my.md)

အဆင်မပြေဘူးလား။ AI ကို မေးပါ သို့မဟုတ် [Telegram](https://t.me/david1799) သို့မဟုတ် [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) မှတစ်ဆင့် ပရောဂျက်ထံ စာရေးပါ။
