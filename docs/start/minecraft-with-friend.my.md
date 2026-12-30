---
layout: guide
lang: my
title: "သူငယ်ချင်းနှင့် Minecraft ကစားခြင်း"
description: "ကွန်ပျူတာကို ဖွင့်ထားပါ။ HOST နေရာတွင် အပြင်မှ ချိတ်နိုင်သည့် လိပ်စာထည့်ပါ။ အကြိုကြည့်လျှင် ပေါ့တ်မပွင့်ပါ။ CGNAT ဖြစ်လျှင် ကြားခံလိုနိုင်ပါသည်။"
entrance: open
order: 34.5
---

# သူငယ်ချင်းနှင့် Minecraft ကစားခြင်း

[English](minecraft-with-friend.md)

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## 1. WireGuard · UDP 51820

ကွန်ပျူတာကို ဖွင့်ထားပါ။ HOST နေရာတွင် အပြင်မှ ချိတ်နိုင်သည့် လိပ်စာထည့်ပါ။ အကြိုကြည့်လျှင် ပေါ့တ်မပွင့်ပါ။ CGNAT ဖြစ်လျှင် ကြားခံလိုနိုင်ပါသည်။

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
```

## 2. CODE → WireGuard

ထိုကွန်ပျူတာတွင် နှစ်မိနစ်အတွင်း CODE အစား အတည်ပြုကုဒ်ထည့်ပါ။ ဒုတိယအမိန့်က စောင့်နေချိန်တွင် တစ်ခါသုံး ဖိတ်ကြားချက်ကို ထည့်ပါ။

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

အခြားစက်သို့ ကလိုင်းယင့်ပရိုဖိုင်ကိုသာ သီးသန့်ပို့ပါ။ နောက်ပရိုဖိုင်ကို အိမ်တွင် သုံးပါ။ နှစ်ဖက်စလုံးတွင် WireGuard နှင့် ဖိုင်ယားဝေါကို သတ်မှတ်ပါ။ တိုက်ရိုက်ချိတ်ဆက်မှုသည် VPN ပြင်ပမှ သွားပါသည်။

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

လိုဏ်ခေါင်းကို ပိတ်ပါ။ PEER_ID အစား စက် ID ထည့်ပါ။ ခွင့်ပြုချက်ရုပ်သိမ်းလျှင် သို့မဟုတ် သက်တမ်းကုန်လျှင် အိမ်တွင် ပရိုဖိုင်အသစ်ကို သုံးပါ။

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Minecraft ဆာဗာက VPN သို့မဟုတ် ပရောက်စီကို ငြင်းပယ်နေသည်](minecraft.my.md) · [ခရီးသွားစဉ် အိမ်က အင်တာနက်ကို သုံးခြင်း](home-exit.my.md)

အဆင်မပြေဘူးလား။ AI ကို မေးပါ သို့မဟုတ် [Telegram](https://t.me/david1799) သို့မဟုတ် [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) မှတစ်ဆင့် ပရောဂျက်ထံ စာရေးပါ။
