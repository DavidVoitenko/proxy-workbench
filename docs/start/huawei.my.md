---
layout: guide
lang: my
title: "Huawei ဖုန်း သို့မဟုတ် တက်ဘလက်တွင် VPN"
description: "Workbench VPN ထည့်သွင်းရန် သို့မဟုတ် ပရောက်စီသုံးရန် သင့် Huawei စက်သည် EMUI/HarmonyOS 2 မှ 4 လား သို့မဟုတ် HarmonyOS NEXT (5+) လား စစ်ဆေးပါ။"
entrance: open
order: 2.3
---

# Huawei ဖုန်း သို့မဟုတ် တက်ဘလက်တွင် VPN

[English](huawei.md)

Huawei စက်တွင် Workbench VPN ကို သုံးချင်သော်လည်း `.apk` ဖိုင် ထည့်သွင်း၍ ရမရ သို့မဟုတ် ကွန်ပျူတာပရောက်စီ လိုမလို မသေချာဖြစ်နေပါသလား။

## Android ကိုက်ညီမှုကို စစ်ဆေးရန်

Settings → About phone ကို စစ်ဆေးပါ ([Huawei ပံ့ပိုးမှု](https://consumer.huawei.com/en/support/) နှင့် [Huawei Developers](https://developer.huawei.com/consumer/en/) ကို ကြည့်ပါ):

| စနစ်ဗားရှင်း | Workbench VPN သုံးနိုင်သလား | ဘာလုပ်ရမလဲ |
| --- | --- | --- |
| EMUI 10 မှ 14 | စက်က Android 10 သို့မဟုတ် ပိုသစ်သည်ကို ပံ့ပိုးလျှင် ရသည် | အောက်တွင် Workbench VPN ကို တိုက်ရိုက်ထည့်သွင်းပါ |
| Android အက်ပ်ပံ့ပိုးမှုပါသော HarmonyOS 2 မှ 4 | စက်က Android 10 သို့မဟုတ် ပိုသစ်သည်ကို ပံ့ပိုးလျှင် ရသည် | အောက်တွင် Workbench VPN ကို တိုက်ရိုက်ထည့်သွင်းပါ |
| EMUI 9 သို့မဟုတ် ထို့ထက်ဟောင်း (Android 9 သို့မဟုတ် ထို့ထက်ဟောင်း) | မရပါ | [ကွန်ပျူတာ](tv-console-router.my.md#old-phone) သို့မဟုတ် [အခြားဖုန်း](share-from-phone.my.md) မှ Wi-Fi ပရောက်စီကို သုံးပါ |
| HarmonyOS NEXT / HarmonyOS 5+ | မရပါ | Android `.apk` ဖိုင်များကို မဖွင့်နိုင်ပါ; [ကွန်ပျူတာ](tv-console-router.my.md)၊ [အခြားဖုန်း](share-from-phone.my.md) သို့မဟုတ် [ရောက်တာ](home-router.my.md) မှ ပရောက်စီကို သုံးပါ |

## EMUI 10+ သို့မဟုတ် HarmonyOS 2 မှ 4 (Android) တွင် ထည့်သွင်းရန်

1. [ဒေါင်းလုဒ်စာမျက်နှာ](https://proxyworkbench.com/download.my.html#android) ကိုဖွင့်ပြီး `ARM64` `.apk` ဖိုင်ကို ဒေါင်းလုဒ်လုပ်ပါ။
2. Settings → Security (သို့မဟုတ် Security & privacy) → More settings → Install apps from external sources ကိုဖွင့်ပြီး သင့်ဘရောက်ဇာကို ခွင့်ပြုပါ။
3. ဒေါင်းလုဒ်လုပ်ထားသော `.apk` ကို ဖွင့်ပါ။ HarmonyOS App Guard က အက်ပ်သည် AppGallery မှ မဟုတ်ဟု သတိပေးပါက ကျွန်ုပ်တို့၏ တရားဝင်စာမျက်နှာမှ ဒေါင်းလုဒ်လုပ်ပြီး SHA-256 စစ်ဆေးထားမှသာ ဆက်လုပ်ပါ။
4. Workbench VPN ကိုဖွင့်ပြီး **စတင်ရန်** ကိုနှိပ်ကာ **ချိတ်ဆက်ရန်** ကိုနှိပ်ပြီး VPN ခွင့်ပြုချက်တောင်းဆိုမှုကို သဘောတူပါ။
5. အဆင့် 2 မှ ပြင်ပရင်းမြစ် ခွင့်ပြုချက်ကို ပြန်ပိတ်ပါ။ လိုချင်ပါက ဖုန်းက VPN ကို မပိတ်ပစ်စေရန် Settings → Battery → App launch ကိုဖွင့်ပြီး Workbench VPN ကို ရှာကာ Manage automatically ကို ပိတ်ပြီး Run in background ကို ဖွင့်ထားပါ။

အခမဲ့ဆာဗာများကို သူစိမ်းများက ပိုင်ဆိုင်ပြီး သင်ဝင်ကြည့်သော ဝဘ်ဆိုက်များကို မြင်နိုင်သည်။ ၎င်းတို့မှတစ်ဆင့် ဘဏ်လုပ်ငန်းနှင့် စကားဝှက်များကို ရှောင်ကြဉ်ပါ ([ဘယ်လောက် ဘေးကင်းသလဲ](is-it-safe.my.md))။

## အလုပ်မဖြစ်လျှင်

- ဖိုင်မပွင့်ပါ သို့မဟုတ် မကိုက်ညီဟု ပြောသည်။ သင့်စက်သည် HarmonyOS NEXT (5+) သို့မဟုတ် EMUI 9 သို့မဟုတ် ထို့ထက်ဟောင်း ဖြစ်နိုင်သည်။ [ကွန်ပျူတာ](tv-console-router.my.md) သို့မဟုတ် [Android ဖုန်း](share-from-phone.my.md) မှ Wi-Fi ပရောက်စီ၊ သို့မဟုတ် [ကိုယ်ပိုင်ဆာဗာပါသော ရောက်တာ](home-router.my.md) ကို သုံးပါ။
- စနစ်က malware သို့မဟုတ် ဗိုင်းရပ်စ်ဟု သတင်းပို့သည်။ ချက်ချင်းရပ်ပြီး သတိပေးချက်ကို မကျော်ပါနှင့်; ဒေါင်းလုဒ်စာမျက်နှာပေါ်တွင် ဖိုင်၏ SHA-256 ကို စစ်ဆေးပါ။
- မျက်နှာပြင် ပိတ်သွားသည့်အခါ VPN ပြတ်သွားသည်။ အဆင့် 5 မှ App launch ဘက်ထရီဆက်တင်ကို စစ်ဆေးပါ။

တစ်ခုခု အလုပ်မဖြစ်ဘူးလား။ ဉာဏ်ရည်တုကို မေးပါ၊ သို့မဟုတ် [Telegram](https://t.me/david1799) သို့မဟုတ် [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) တွင် ပရောဂျက်ထံ စာရေးပါ။
