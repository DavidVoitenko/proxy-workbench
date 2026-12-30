---
layout: guide
lang: my
title: "Fire TV Stick: ကျွန်ုပ်တို့၏ VPN အက်ပ်ကို ထည့်သွင်းရန်"
description: "Fire OS 7 သို့မဟုတ် ပိုသစ်သော Fire TV တွင် Workbench VPN ကို ထည့်သွင်းပြီး အဝေးထိန်းခလုတ်ဖြင့် သုံးကာ ပြန်ဖယ်ရှားနည်း။"
entrance: open
order: 20.6
---

# Fire TV Stick: ကျွန်ုပ်တို့၏ VPN အက်ပ်ကို ထည့်သွင်းရန်

[English](fire-tv.md)

**လိုအပ်သောခလုတ်: ချိတ်ဆက်ရန်**

## ကျွန်ုပ်၏ Fire TV နှင့် ကိုက်ညီပါသလား

Settings → My Fire TV (သို့မဟုတ် Device & Software) → About ကို ဖွင့်ပြီး စနစ်ဗားရှင်းကို ရှာပါ။

- **Fire OS 7 သို့မဟုတ် ပိုသစ်:** အက်ပ်ကို ထည့်သွင်းနိုင်သည်။ [Amazon ၏ စာရင်း](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) အရ ၎င်းတို့တွင် Fire TV Stick 4K (2023), 4K Max (2023) နှင့် 4K Plus (2025) တို့ ပါဝင်သည်။ ၎င်းတွင် 3rd generation Stick, Stick Lite နှင့် ပထမ 4K Max တို့ ပါဝင်သည်။
- **Fire OS 6 သို့မဟုတ် ပိုဟောင်း:** ထည့်သွင်းမရပါ၊ ကျွန်ုပ်တို့၏ အက်ပ်သည် Android 8 လိုအပ်ပြီး [Fire OS 6 သည် Android 7.1 ဖြစ်သည်](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html)။
- **Vega OS:** ကျွန်ုပ်တို့၏ Android ဖိုင်ကို ထိုနေရာတွင် ထည့်သွင်းမရပါ။ ဥပမာ 4K Select နှင့် 2026 stick များ ဖြစ်သည်၊ [စာရင်းကို ကြည့်ပါ](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html)။

မကိုက်ညီပါက ကွန်ပျူတာမှ HDMI ကြိုးကို သုံးပါ သို့မဟုတ် [ကိုယ်ပိုင်ဆာဗာပါသော ရောက်တာ](tv-console-router.my.md#အတွေ့အကြုံရှိသူများအတွက်-ရောက်တာ) ကို သုံးပါ။

## ကျွန်ုပ်တို့၏ Android အက်ပ်ကို ထည့်သွင်းရန်

1. Settings → My Fire TV → About ကို ဖွင့်ပြီး စက်အမည်ကို ရွေးကာ အလယ်ခလုတ်ကို 7 ကြိမ် နှိပ်ပါ။ Developer Options ပေါ်လာမည်။
2. Amazon Appstore တွင် Downloader ကဲ့သို့ လိပ်စာမှ ဖိုင်ဒေါင်းလုဒ်လုပ်ပေးသော အက်ပ်တစ်ခုကို ထည့်သွင်းပါ။
3. Developer Options တွင် ထိုအက်ပ်အတွက် [အမည်မသိရင်းမြစ်မှ အက်ပ်များ ခွင့်ပြုရန်](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (သို့မဟုတ် Install unknown apps) ကို ဖွင့်ပါ။
4. ၎င်းထဲတွင် [ဒေါင်းလုဒ်စာမျက်နှာ](https://proxyworkbench.com/download.my.html) ကို ဖွင့်ပြီး `android-armv7.apk` ဖိုင်ကို ယူပါ ([ဘယ်ဖိုင်ယူရမလဲ](../phone/personal-vpn-android.md#which-file-to-take))။ Fire TV က ငြင်းပယ်လျှင် `android-arm64.apk` ကို ယူပါ။
5. ထည့်သွင်းပြီး **Workbench VPN** ကို ဖွင့်ကာ အဆင့် 3 မှ ခွင့်ပြုချက်ကို ပြန်ပိတ်ပါ။
6. **ချိတ်ဆက်ရန်** ကို နှိပ်ပြီး **သိပါပြီ၊ ချိတ်ဆက်ရန်** (သူစိမ်းများ၏ ဆာဗာများလည်း ပါ) သို့မဟုတ် **သူစိမ်းများ၏ ဆာဗာမပါဘဲ** ကို ရွေးကာ VPN တောင်းဆိုချက်ကို သဘောတူပါ။

သူစိမ်းများ၏ ဆာဗာများမှတစ်ဆင့် စကားဝှက်မထည့်ပါနှင့်၊ ဘဏ်ဝန်ဆောင်မှု မဖွင့်ပါနှင့်။

## ကျွန်ုပ်တို့၏ Android အက်ပ်တွင် အဝေးထိန်းခလုတ် သုံးနည်း

- မြှားခလုတ်များက တောက်ပသောဘောင်ကို ရွှေ့ပေးသည်၊ အလယ်ခလုတ်က နှိပ်သည်၊ Back က ယခင်စာမျက်နှာသို့ ပြန်သွားသည်။
- **ပင်မ**, **နိုင်ငံများ** နှင့် **နောက်ထပ်** သို့ ရောက်ရန် နောက်ဆုံးစာကြောင်းအောက် အောက်မြှားကို နှိပ်ပါ။
- တီဗီတွင် ကင်မရာမပါပါ: ကိုယ်ပိုင်ဆာဗာ၏ QR ကုဒ်ကို ထိုနေရာတွင် စကန်ဖတ်မရပါ။
- Android က ခွင့်ပြုချက်ဝင်းဒိုး မပြပါဟု အက်ပ်က ပြောလျှင် VPN မစတင်နိုင်ပါ။ အမြဲတမ်းဖွင့်ထားသော အခြား VPN ကို ပိတ်ပါ: မရသေးလျှင် ကြိုး သို့မဟုတ် ရောက်တာကို သုံးပါ။

## အက်ပ်ကို ဖယ်ရှားရန်

**ချိတ်ဆက်မှုဖြုတ်ရန်** ကို နှိပ်ပြီး Fire TV ပေါ်တွင် Settings → Applications → Manage Installed Applications → Workbench VPN → [Uninstall](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48) ကို ဖွင့်ပါ။

တစ်ခုခု အလုပ်မဖြစ်ဘူးလား။ ဉာဏ်ရည်တုကို မေးပါ သို့မဟုတ် [Telegram](https://t.me/david1799) သို့မဟုတ် [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) တွင် ပရောဂျက်ထံ စာရေးပါ။
