---
layout: guide
lang: my
title: "VPN မှတစ်ဆင့် Samsung နှင့် LG တီဗီများ"
description: "Tizen သို့မဟုတ် webOS တွင် ကျွန်ုပ်တို့၏ VPN အက်ပ်ကို ထည့်၍မရပါ။ အိမ်သုံးဂိတ်ဝေး သို့မဟုတ် တီဗီဘေးရှိ ကွန်ပျူတာ၊ ဖုန်းကို သုံးပါ။"
entrance: open
order: 20.3
---

# VPN မှတစ်ဆင့် Samsung နှင့် LG တီဗီများ

[English](tv-samsung-lg.md)

Samsung တီဗီများတွင် Tizen စနစ်နှင့် LG တီဗီများတွင် webOS စနစ် သုံးထားသည်။ ကျွန်ုပ်တို့၏ အက်ပ်ကို ၎င်းတို့ပေါ်တွင် ထည့်၍မရပါ။ ၎င်းတို့၏ ကွန်ရက်ဆက်တင်များတွင် IP လိပ်စာ၊ mask၊ gateway နှင့် DNS ကို ထည့်နိုင်သော်လည်း ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/), [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)) HTTP ပရောက်စီအတွက် မီနူးမရှိသဖြင့် ကျွန်ုပ်တို့ပရိုဂရမ်မှ လိပ်စာနှင့် ပို့တ်ကို ထည့်၍မရပါ။

## အိမ်သုံးဂိတ်ဝေးမှတစ်ဆင့်

**လိုအပ်သည်များ:** အမြဲဖွင့်ထားပြီး ရောက်တာနှင့် ကြိုးဖြင့် ချိတ်ဆက်ထားသော Linux ကွန်ပျူတာတစ်လုံး။ [ဂိတ်ဝေးကို အရင်စနစ်ထည့်ပါ](home-gateway.my.md)။ ၎င်းက တီဗီအတွက် ဂဏန်းလေးခု ပြပေးမည်။

1. Samsung: Settings → General (သို့မဟုတ် Connection) → Network → Network Status → IP Settings ကို ဖွင့်ပါ။ IP setting နှင့် DNS setting ကို Enter manually ထားပါ။
2. webOS 6 သို့မဟုတ် ပိုသစ်သော LG: All Settings → General → Network ကိုဖွင့်ပြီး ကြိုးတပ် သို့မဟုတ် Wi-Fi ချိတ်ဆက်မှုကို ရွေးကာ Edit (Wi-Fi အတွက်: Advanced Wi-Fi Settings) ကို နှိပ်ပါ။ Set Automatically ကို ပိတ်ပါ။ မော်ဒယ်ဟောင်းများတွင် All Settings → Network သို့မဟုတ် Connection မှ စပါ။
3. ဂိတ်ဝေးမှ ရသော IP address၊ subnet mask၊ gateway နှင့် DNS ကို ရိုက်ထည့်ပြီး ချိတ်ဆက်ပါ။
4. မူလအတိုင်း ပြန်ထားရန် အားလုံးကို automatic ပြန်ထားပါ။

ရောက်တာတွင် [IPv6 ကိုလည်း စစ်ပါ](home-gateway.my.md#ipv6-ကို-စစ်ဆေးရန်)။ မစစ်လျှင် ဒေတာအချို့က VPN ကို ကျော်သွားမည်။

<a id="through-a-windows-computer"></a>

## Windows ကွန်ပျူတာမှတစ်ဆင့်

တီဗီသည် ကွန်ပျူတာ၏ Wi-Fi ကို ချိတ်ဆက်မည်။

ကွန်ပျူတာပရိုဂရမ်ကို မြန်မာဘာသာဖြင့် မရရှိသေးသဖြင့် အင်္ဂလိပ်လို ပြသထားသည်။ ထို့ကြောင့် ၎င်း၏ခလုတ်အမည်များကို ဤနေရာတွင် အင်္ဂလိပ်လိုရေးပြီး အဓိပ္ပာယ်ကို ကွင်းအတွင်း ထည့်ထားသည်။

1. Proxy Workbench တွင် **Internet** (အင်တာနက်) ကို ရွေးပြီး **Connect** (ချိတ်ဆက်ရန်) ကို နှိပ်ပါ။ **All ways and settings** (နည်းလမ်းများနှင့် ဆက်တင်များအားလုံး) ကိုဖွင့်ပြီး **Entire computer** (ကွန်ပျူတာတစ်ခုလုံး) ကို ဖွင့်ပါ။ Windows က မေးလျှင် **Yes** ကို နှိပ်ပါ။
2. Windows တွင် Settings → Network & internet → Mobile hotspot ကိုဖွင့်ပြီး ဖွင့်လိုက်ပါ။
3. တီဗီပေါ်တွင် ထို Wi-Fi ကွန်ရက်သို့ ချိတ်ဆက်ပါ။

အချို့ Windows ဗားရှင်းများသည် ပုံမှန်ချိတ်ဆက်မှုကို VPN ကျော်၍ မျှဝေတတ်သည်။ တီဗီက သင့်ပုံမှန်နိုင်ငံကို ဆက်ပြနေလျှင် ဂိတ်ဝေး သို့မဟုတ် [ကွန်ပျူတာမှ ကြိုး](xbox.my.md#ethernet-cable-from-a-windows-computer) ကို သုံးပါ။

## ကွန်ပျူတာ သို့မဟုတ် ဖုန်းမျက်နှာပြင်ကို ပြသရန်

ထိုအခါ ဗီဒီယိုသည် သင့်စက်ပေါ်တွင် VPN မှတစ်ဆင့် ပွင့်မည်ဖြစ်ပြီး တီဗီက ပုံရိပ်ကိုသာ ပြသမည်။

- ကွန်ပျူတာမှ HDMI ကြိုးဖြင့် ချိတ်ဆက်ခြင်းက အရိုးရှင်းဆုံး ဖြစ်သည်။
- ကြိုးမပါဘဲ: Windows မှ [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display) ကိုနှိပ်ပါ၊ Mac မှ [မျက်နှာပြင်ထပ်ဟပ်မှု](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac) ကိုသုံးပါ၊ ဖုန်းမှ [Samsung ထပ်ဟပ်မှု](https://www.samsung.com/us/support/answer/ANS10001896/) သို့မဟုတ် [LG ထပ်ဟပ်မှု](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809) ကိုသုံးပါ။ မော်ဒယ်တိုင်းက နည်းလမ်းအားလုံးကို မပံ့ပိုးပါ။
- မျက်နှာပြင်တစ်ခုလုံးကို ထပ်ဟပ်ပြသပါ။ ဗီဒီယိုအတွင်းရှိ cast ခလုတ်ကို နှိပ်လျှင် တီဗီက ဗီဒီယိုကို VPN ကျော်၍ ကိုယ်တိုင် ဆွဲယူလိမ့်မည်။
- ထပ်ဟပ်ပြသချိန်တွင် VPN ဆက်တင်အမှား ပြလျှင် VPN ပိတ်ရန် Samsung က အကြံပြုသည်။ ထိုသို့ဖြစ်လျှင် ကြိုးကို သုံးပါ။ အခပေးဝန်ဆောင်မှုအချို့က မျက်နှာပြင်ထပ်ဟပ်မှုကို ခွင့်မပြုပါ။

ဖုန်းဟော့စပေါ့က မကူညီပါ။ ကျွန်ုပ်တို့၏ ဖုန်းအက်ပ်က VPN ကို လိပ်စာနှင့် ပို့တ်ဖြင့် မျှဝေပေးသော်လည်း ဤတီဗီများတွင် ထိုအချက်အလက်များကို ရိုက်ထည့်ရန် နေရာမရှိပါ။

တစ်ခုခု အလုပ်မဖြစ်ဘူးလား။ ဉာဏ်ရည်တုကို မေးပါ၊ သို့မဟုတ် [Telegram](https://t.me/david1799) သို့မဟုတ် [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) တွင် ပရောဂျက်ထံ စာရေးပါ။
