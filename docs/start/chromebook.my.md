---
layout: guide
lang: my
title: "Chromebook ပေါ်ရှိ VPN: ပရောက်စီ သို့မဟုတ် Android အက်ပ်"
description: "ဖုန်း သို့မဟုတ် ကွန်ပျူတာ ပရောက်စီမှတစ်ဆင့် Chromebook ကို ချိတ်ဆက်ပါ၊ သို့မဟုတ် စီမံခန့်ခွဲမှုမရှိသော စက်တွင် Linux နှင့် ADB မှတစ်ဆင့် Workbench VPN ကို ထည့်သွင်းပါ။"
entrance: open
order: 3.6
---

# Chromebook ပေါ်ရှိ VPN: ပရောက်စီ သို့မဟုတ် Android အက်ပ်

[English](chromebook.md)

Chromebook တွင် VPN သုံးချင်သော်လည်း ChromeOS သည် Android ဖုန်းကဲ့သို့ `.apk` ဖိုင်များကို နှိပ်ရုံဖြင့် မထည့်သွင်းနိုင်ပါ။

## အရိုးရှင်းဆုံးနည်းလမ်း: ဖုန်း သို့မဟုတ် ကွန်ပျူတာမှ ပရောက်စီ

Linux သို့မဟုတ် ဆော့ဖ်ဝဲရေးသားသူခလုတ်များ မလိုအပ်ပါ ([ChromeOS Wi-Fi ဆက်တင်များ](https://support.google.com/chromebook/answer/1047420)):

1. တူညီသော Wi-Fi (ဧည့်သည်ကွန်ရက်မဟုတ်) တွင် ချိတ်ထားသော [Android ဖုန်း](share-from-phone.my.md) သို့မဟုတ် [ကွန်ပျူတာ](tv-console-router.my.md) မှ မျှဝေခြင်းကို စတင်ပါ။
2. Chromebook တွင် ညာဘက်အောက်ခြေရှိ အချိန်ကို နှိပ်ပြီး Settings → Network → Wi-Fi → သင့်ကွန်ရက်အမည် သို့ သွားပါ။
3. Proxy ကို ဖွင့်ပြီး Manual proxy configuration ကို ရွေးကာ Use the same proxy for all protocols ကို ဖွင့်ပါ (သို့မဟုတ် ပေးထားလျှင် `/proxy.pac` လင့်ခ်ကို ကူးထည့်ပါ)။
4. Android ဖုန်း သို့မဟုတ် ကွန်ပျူတာတွင် ပြထားသော **လိပ်စာ** (Address) နှင့် **ပို့တ်** (Port) ကို ရိုက်ထည့်ပါ၊ အကောင့်အမည်နှင့် စကားဝှက်ကို ဗလာထားပါ။
5. ဝဘ်ဆိုက်တစ်ခု ဖွင့်ပြီး Android ဖုန်း သို့မဟုတ် ကွန်ပျူတာတွင် **ခွင့်ပြုရန်** (Yes, allow) ကို နှိပ်ပါ။

ပြီးသွားလျှင် Proxy ကို Direct internet connection သို့ ပြန်ပြောင်းပါ၊ မဟုတ်ပါက Chromebook တွင် အင်တာနက် ပြတ်သွားမည်။ ပရောက်စီကို သုံးသော အက်ပ်များ၏ ဒေတာသာ ၎င်းမှတစ်ဆင့် သွားမည်။

## Linux နှင့် ADB မှတစ်ဆင့် Android အက်ပ် ထည့်သွင်းရန်

[Android အက်ပ်များ](https://support.google.com/chromebook/answer/7021273) နှင့် [Linux](https://support.google.com/chromebook/answer/9145439) ကို ပံ့ပိုးပေးသော ကိုယ်ပိုင် (စီမံခန့်ခွဲမှုမရှိသော) Chromebook တွင် [ADB debugging](https://chromeos.dev/en/android-environment/deploying-apps) မှတစ်ဆင့် Workbench VPN ကို ထည့်သွင်းနိုင်သည်:

ADB မဖွင့်မီ စက်တွင်းဖိုင်များကို မိတ္တူကူးသိမ်းထားပါ။ နောက်မှ ပြန်ပိတ်လျှင် စက်ရုံထုတ်အတိုင်း ပြန်သတ်မှတ်ခြင်း (Powerwash) လိုအပ်နိုင်သည်။

1. Settings → Developers → Linux development environment ကိုဖွင့်ပြီး Turn on ကို ရွေးပါ။
2. Linux development environment အောက်တွင် Develop Android apps ကိုဖွင့်ပြီး ADB debugging ကို ဖွင့်ပါ။ Chromebook ပြန်စတင်မည်။
3. [ဒေါင်းလုဒ်စာမျက်နှာ](https://proxyworkbench.com/download.my.html#android) မှ `.apk` ကို ဒေါင်းလုဒ်လုပ်ပါ: Intel/AMD Chromebook အတွက် `x86-64` ကို ရွေးပါ၊ ARM Chromebook အတွက် `ARM64` ကို ရွေးပါ။ ၎င်းကို Linux files ထဲတွင် သိမ်းပါ။
4. Linux terminal တွင် လိုအပ်ပါက `adb` ပက်ကေ့ဂျ်ကို ထည့်သွင်းပါ။ `adb connect arc` ကို ရိုက်ပြီး အတည်ပြုချက်ကို လက်ခံကာ `adb install filename.apk` ကို နှိပ်၍ စတင်ပါ။
5. Launcher မှ Workbench VPN ကို ဖွင့်ပြီး **စတင်ရန်** နှင့် **ချိတ်ဆက်ရန်** ကို နှိပ်ပါ။

ကျောင်း သို့မဟုတ် အလုပ်သုံး Chromebook များသည် ပရောက်စီပြောင်းလဲခြင်းနှင့် ADB နှစ်မျိုးလုံးကို ပိတ်ထားတတ်သည်။

## အလုပ်မဖြစ်လျှင်

- ADB ရွေးချယ်စရာ မရှိပါ သို့မဟုတ် နှိပ်မရအောင် မှိန်နေသည်။ စီမံခန့်ခွဲထားသော ကျောင်း သို့မဟုတ် အလုပ်သုံး Chromebook များက စက်တွင်း ADB ကို ပိတ်ထားသည်: ခွင့်ပြုထားလျှင် ပရောက်စီနည်းလမ်းကို သုံးပါ၊ သို့မဟုတ် [ကိုယ်ပိုင်ဆာဗာပါသော ရောက်တာ](home-router.my.md) ကို သုံးပါ။
- အက်ပ် ထည့်သွင်းမရပါ။ ဖိုင်သည် ပရိုဆက်ဆာ (`x86-64` သို့မဟုတ် `ARM64`) နှင့် ကိုက်ညီကြောင်း သေချာစစ်ပါ။
- ကိုယ်ရေးလုံခြုံမှု သတိပေးချက်။ သူစိမ်းများ၏ အခမဲ့ဆာဗာများမှတစ်ဆင့် စကားဝှက်မထည့်ပါနှင့်၊ ဘဏ်ဝန်ဆောင်မှု မဖွင့်ပါနှင့် ([လုံခြုံပါသလား။](is-it-safe.my.md))။

တစ်ခုခု အလုပ်မဖြစ်ဘူးလား။ ဉာဏ်ရည်တုကို မေးပါ သို့မဟုတ် [Telegram](https://t.me/david1799) သို့မဟုတ် [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) တွင် ပရောဂျက်ထံ စာရေးပါ။
