---
layout: guide
lang: my
title: "iPhone တွင် ပါဝင်ပြီးသား VPN: ဘာလုပ်နိုင်ပြီး ဘာမလုပ်နိုင်သလဲ"
description: "iPhone Settings က ကိုယ်ပိုင် IKEv2 ဆာဗာကို ပံ့ပိုးသော်လည်း VLESS၊ WireGuard သို့မဟုတ် အဖွင့်ဆာဗာစာရင်းများကို ဘာကြောင့် မပံ့ပိုးသလဲ။"
entrance: open
order: 14.9
---

# iPhone တွင် ပါဝင်ပြီးသား VPN: ဘာလုပ်နိုင်ပြီး ဘာမလုပ်နိုင်သလဲ

[English](iphone-built-in-vpn.md)

App Store မှ မည်သည့်အက်ပ်မှ မထည့်ဘဲ Apple ၏ ပါဝင်ပြီးသား **Settings → VPN** သို့မဟုတ် `.mobileconfig` profile ကိုသာ သုံး၍ သင့် iPhone တွင် VPN ဖွင့်လိုသည်။

- **ဘာလုပ်နိုင်သလဲ:** ခေတ်မီ စာဝှက်စနစ် (ဥပမာ AES-256-GCM နှင့် SHA2-256)၊ အသုံးပြုသူအမည်နှင့် စကားဝှက် (EAP)၊ certificate သို့မဟုတ် shared secret၊ MOBIKE နှင့် On-Demand စည်းမျဉ်းများဖြင့် ကိုယ်တိုင်ထည့်ထားသော သို့မဟုတ် `.mobileconfig` profile မှတစ်ဆင့် ထည့်ထားသော **ကိုယ်ပိုင် IKEv2 ဆာဗာ** (ဥပမာ strongSwan) သို့ ချိတ်ဆက်နိုင်သည်။ iPhone သည် စာဝှက်ထားသော DNS (`proxy-workbench unblock share --dns`) အတွက် `.mobileconfig` profile ကိုလည်း လက်ခံသော်လည်း DNS တစ်ခုတည်းသည် VPN မဟုတ်ပါ။
- **ဘာမလုပ်နိုင်သလဲ:** Apple ၏ ပါဝင်ပြီးသား client သည် `VLESS`၊ `VMess`၊ `Trojan`၊ `Shadowsocks`၊ `Hysteria 2`၊ `TUIC` သို့မဟုတ် `WireGuard` တို့ကို မပံ့ပိုးပါ။ အဖွင့်ဆာဗာစာရင်းများကို ပါဝင်ပြီးသား VPN ဆက်တင်များမှတစ်ဆင့် ချိတ်ဆက်၍ မရပါ။ Proxy Workbench ၏ ကိုယ်ပိုင်ဆာဗာ တပ်ဆင်မှုသည် IKEv2 အစား Mihomo ကို ထည့်သွင်းပေးသဖြင့် အက်ပ်က အသင့်သုံး `.mobileconfig` VPN profile ကို မဖန်တီးပေးပါ။ IKEv2 တွင် traffic ဖုံးကွယ်မှုလည်း မပါရှိသဖြင့် VPN ပရိုတိုကောများကို စစ်ထုတ်သော ကွန်ရက်များတွင် အလွယ်တကူ ပိတ်ခံရနိုင်သည်။

1. သင့်တွင် ကိုယ်ပိုင် IKEv2 ဆာဗာ ရှိပြီးဖြစ်ပါက **Settings → General → VPN & Device Management → VPN → Add VPN Configuration** ကို ဖွင့်ပါ၊ **IKEv2** ကို ရွေးပါ၊ Server၊ Remote ID၊ Local ID နှင့် သင့်လော့ဂ်အင် သို့မဟုတ် certificate ကို ထည့်ပြီးနောက် ဖွင့်လိုက်ပါ။
2. သင့် IKEv2 ဆာဗာက `.mobileconfig` ဖိုင် ပေးလျှင် **Safari** တွင် ဖွင့်ပါ (အခြားဘရောက်ဇာများက ဖိုင်ကို သိမ်းရုံသာ သိမ်းပေးသည်)၊ **Allow** ကို နှိပ်ပြီး 8 မိနစ်အတွင်း **Settings → Profile Downloaded → Install** ကို ဖွင့်ပါ ([Apple](https://support.apple.com/102400))။
3. ကွန်ပျူတာမပါဘဲ iPhone တွင် ကျွန်ုပ်တို့၏ အဖွင့်ဆာဗာစာရင်း သို့မဟုတ် VLESS၊ Trojan၊ Shadowsocks သို့မဟုတ် WireGuard ကီးကို သုံးရန် အခမဲ့ App Store အက်ပ်တစ်ခုကို အစားထိုး ထည့်သွင်းပါ။ [သင့် iPhone: အသင့်တော်ဆုံး နည်းလမ်းတစ်ခု](iphone.my.md) နှင့် [iPhone အတွက် အခမဲ့အက်ပ် ငါးခု](iphone-apps.my.md) ကို ကြည့်ပါ။
4. အက်ပ်များ ထည့်၍မရဘဲ တူညီသော Wi-Fi ပေါ်တွင် ကွန်ပျူတာတစ်လုံး ရှိပါက တစ်ကြောင်းတည်း Wi-Fi ပရောက်စီ သို့မဟုတ် စာဝှက်ထားသော DNS profile ကို သုံးပါ။ [စာဝှက်ထားသော DNS နှင့် Wi-Fi ပရောက်စီ](iphone-dns-proxy.my.md) ကို ကြည့်ပါ။

## အလုပ်မဖြစ်လျှင်

- **ပါဝင်ပြီးသား IKEv2 က Connecting တွင် ရပ်နေသည် သို့မဟုတ် ပြတ်တောက်သွားသည်။** ကွန်ရက်က IKEv2 (UDP 500/4500) ကို ပိတ်ထားခြင်း ဖြစ်နိုင်သည်၊ သို့မဟုတ် ဆာဗာက iOS ဗားရှင်းအသစ်များက ပယ်ချထားသော စာဝှက်စနစ်ဟောင်းများကို သုံးနေခြင်း ဖြစ်နိုင်သည်။ [Hiddify သို့မဟုတ် Karing](iphone.my.md) တွင် ဖုံးကွယ်ထားသော ပရိုတိုကောသို့ ပြောင်းသုံးပါ။
- **ဒေါင်းလုဒ်လုပ်ထားသော `.mobileconfig` ပျောက်သွားသည်။** 8 မိနစ်အတွင်း **Settings → Profile Downloaded** တွင် ထည့်သွင်းပါ။ အဟောင်း profile များကို **Settings → General → VPN & Device Management** တွင် ဖယ်ရှားပါ။
- **သင့် iPhone အတွက် မည်သည့်နည်းလမ်း သင့်တော်မည်ကို မသေချာပါ။** [သင့် iPhone: အသင့်တော်ဆုံး နည်းလမ်းတစ်ခု](iphone.my.md) တွင် မေးခွန်းတို သုံးခုကို ဖြေကြည့်ပါ။

တစ်ခုခု အလုပ်မဖြစ်ဘူးလား။ ဉာဏ်ရည်တုကို မေးပါ၊ သို့မဟုတ် ပရောဂျက်ထံ [Telegram](https://t.me/david1799) သို့မဟုတ် [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) တွင် စာရေးပါ။
