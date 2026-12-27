---
layout: guide
lang: my
title: "Mac ပေါ်ရှိ Safari ကို Proxy Workbench မှတစ်ဆင့် သုံးပါ"
description: "ဘရောက်ဇာ extension မလိုဘဲ macOS စနစ်ပရောက်စီ ဆက်တင်များဖြင့် Safari ကို Proxy Workbench မှတစ်ဆင့် ချိတ်ဆက်ပါ။"
entrance: open
order: 41
---

# Mac ပေါ်ရှိ Safari ကို Proxy Workbench မှတစ်ဆင့် သုံးပါ

[English](safari-mac.md)

ကျွန်ုပ်တို့၏ ဘရောက်ဇာ extension သည် Safari မဟုတ်ဘဲ Chrome နှင့် Firefox တွင်သာ အလုပ်လုပ်သဖြင့် Mac ပေါ်ရှိ Safari ကို Proxy Workbench မှတစ်ဆင့် သုံးလိုပါသည်။

ကွန်ပျူတာပရိုဂရမ်ကို မြန်မာဘာသာဖြင့် မရရှိသေးသဖြင့် အင်္ဂလိပ်လို ပြသထားသည်။ ထို့ကြောင့် ၎င်း၏ခလုတ်အမည်များကို ဤနေရာတွင် အင်္ဂလိပ်လိုရေးပြီး အဓိပ္ပာယ်ကို ကွင်းအတွင်း ထည့်ထားသည်။

1. Mac ပေါ်တွင် Proxy Workbench ကို ဖွင့်ပါ၊ ဘယ်ဘက်ရှိ **Internet** (အင်တာနက်) ကို ရွေးပြီး **Connect** (ချိတ်ဆက်ရန်) ကို နှိပ်ပါ။
2. **You are connected** (ချိတ်ဆက်ပြီးပြီ) သို့မဟုတ် **On, without a server** (ဆာဗာမပါဘဲ ဖွင့်ထားသည်) ဟု ပေါ်သည်အထိ စောင့်ပါ။ မူလ **Browser and most programs** (ဘရောက်ဇာနှင့် ပရိုဂရမ်အများစု) မုဒ်တွင် Proxy Workbench က သင့်လက်ရှိ ကွန်ရက်ဝန်ဆောင်မှုအတွက် macOS HTTP နှင့် HTTPS ပရောက်စီကို သတ်မှတ်ပေးပြီး Safari က ၎င်းကို အလိုအလျောက် အသုံးပြုသည် ([Apple ပရောက်စီ ဆက်တင်များ](https://support.apple.com/guide/mac-help/mchlp2591/mac))။
3. ကွန်ရက်ပရောက်စီ ဆက်တင်များ ပြောင်းရန် macOS က စီမံခန့်ခွဲသူ စကားဝှက် တောင်းလျှင် စနစ်ဝင်းဒိုးတွင် အတည်ပြုပေးပါ။
4. Safari ကို ဖွင့်ပြီး ဝဘ်ဆိုက်များက မည်သည့်လိပ်စာကို မြင်နေရကြောင်း စစ်ဆေးပါ ([အမြန်နှုန်းနှင့် လိပ်စာကို စစ်ဆေးပါ](check-connection.my.md))။ အက်ပ်တွင် **On, without a server** (ဆာဗာမပါဘဲ ဖွင့်ထားသည်) ဟု ပြနေလျှင် ဝဘ်ဆိုက်များက သင့်ကိုယ်ပိုင်လိပ်စာကို မြင်နေဆဲ ဖြစ်သည်။
5. သုံးပြီးသွားလျှင် အက်ပ်ထဲတွင် သို့မဟုတ် နာရီဘေးရှိ Mac မီနူးဘားမှ **Disconnect** (ချိတ်ဆက်မှုဖြုတ်ရန်) ကို နှိပ်ပါ။ Proxy Workbench က ယခင် macOS ပရောက်စီ ဆက်တင်များကို ပြန်ထားပေးမည်။

သူစိမ်းများ၏ အခမဲ့ဆာဗာများမှတစ်ဆင့် စကားဝှက်မထည့်ပါနှင့်၊ ဘဏ်ဝန်ဆောင်မှု မဖွင့်ပါနှင့် ([ဘယ်လောက် စိတ်ချရသလဲ](is-it-safe.my.md))။

## အလုပ်မဖြစ်လျှင်

- **Safari က ပရောက်စီကို လျစ်လျူရှုနေသည် သို့မဟုတ် နိုင်ငံအဟောင်းကို ပြနေသည်။** **System Settings → Apple Account → iCloud → Private Relay** ရှိ [iCloud Private Relay](https://support.apple.com/en-us/102602) ကို စစ်ဆေးပြီး Proxy Workbench သုံးနေစဉ် ခဏရပ်ထားပါ၊ သို့မဟုတ် [**Entire computer** (ကွန်ပျူတာတစ်ခုလုံး)](whole-computer.my.md) ကို ဖွင့်ပါ။
- **macOS က ဘာတွေ သတ်မှတ်ထားသည်ကို စစ်ချင်သည်။** Safari တွင် **Safari → Settings → Advanced → Proxies → Change Settings** ကို ဖွင့်ပါ ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac))။
- **အခြား VPN တစ်ခု ဖွင့်ထားပြီးသား ဖြစ်သည်။** ၎င်းကို ပိတ်လိုက်ပါ သို့မဟုတ် [Keep another VPN on while browsing](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) (အင်္ဂလိပ်လို) ကို ကြည့်ပါ။
- **အက်ပ်ပျက်ကျပြီးနောက် အင်တာနက် မရတော့ပါ။** ဆက်တင်များ ပြန်ထားပေးရန် Proxy Workbench ကို ပြန်ဖွင့်ပါ၊ သို့မဟုတ် [VPN သုံးပြီးနောက် အင်တာနက် ပြန်ပြင်ရန်](fix-internet.my.md) ကို ကြည့်ပါ။

တစ်ခုခု အလုပ်မဖြစ်ဘူးလား။ ဉာဏ်ရည်တုကို မေးပါ၊ သို့မဟုတ် ပရောဂျက်ထံ [Telegram](https://t.me/david1799) သို့မဟုတ် [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) တွင် စာရေးပါ။
