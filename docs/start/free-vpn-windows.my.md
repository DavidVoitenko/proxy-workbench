---
layout: guide
lang: my
title: "Windows အတွက် အကောင့်မလိုသော အခမဲ့ VPN"
description: "Windows 10 သို့မဟုတ် 11 တွင် အကောင့်မလို၊ ကြော်ငြာမပါဘဲ Proxy Workbench ကို ထည့်သွင်းနည်း၊ ဖိုင်စစ်ဆေးနည်းနှင့် ခလုတ်တစ်ချက်ဖြင့် ချိတ်ဆက်နည်း။"
entrance: open
order: 61
---

# Windows အတွက် အကောင့်မလိုသော အခမဲ့ VPN

[English](free-vpn-windows.md)

Proxy Workbench သည် Windows 10 နှင့် 11 (64-bit) အတွက် အကောင့်မလို၊ ကြော်ငြာမပါ၊ စာရွက်စာတမ်းမလိုသော အခမဲ့ open-source VPN ဖြစ်သည်။ **Connect** (ချိတ်ဆက်ရန်) ကို နှိပ်လိုက်ရုံဖြင့် သင့်ဘရောက်ဇာဆက်တင်များကို ပြန်ပြင်ရလွယ်ကူအောင် ထားပေးရင်း အလုပ်လုပ်သော ဆာဗာ သို့မဟုတ် ပရောက်စီကို ရှာပေးသည်။

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.my.html">Proxy Workbench ဒေါင်းလုဒ်လုပ်ရန်</a></p>

## Windows တွင် ချိတ်ဆက်နည်း

1. [ဒေါင်းလုဒ်စာမျက်နှာ](https://proxyworkbench.com/download.my.html) မှ Windows installer (သို့မဟုတ် portable archive) ကို ဒေါင်းလုဒ်လုပ်ပြီး မဖွင့်မီ SHA-256 checksum ကို တိုက်စစ်ပါ။ PowerShell ဖြင့်လည်း ထည့်နိုင်သည်: `irm https://proxyworkbench.com/install.ps1 | iex` ([ကွန်မန်းတစ်ကြောင်းတည်း အသေးစိတ်](connect.my.md#one-command))။
2. ဖိုင်ကို ဖွင့်ပါ။ Windows က “Windows protected your PC” ဟု ပြလျှင် **More info** နှင့် **Run anyway** ကို နှိပ်ပါ ([ဘာကြောင့် သတိပေးသလဲ](../program/download-warnings.md#if-your-system-warns-about-a-download))။
3. Proxy Workbench ကို ဖွင့်ပြီး ဘယ်ဘက်ရှိ **Internet** (အင်တာနက်) ကို ရွေးကာ **Connect** (ချိတ်ဆက်ရန်) ကို နှိပ်ပါ။
4. အခမဲ့ဆာဗာများအကြောင်း ပထမဆုံးအကြိမ် အသိပေးချက်ကို ဖတ်ပါ။ သူစိမ်းများက လည်ပတ်ပြီး သင်ဖွင့်သော ဝဘ်ဆိုက်များကို မြင်နိုင်သည်။ **Got it, connect** (သိပါပြီ၊ ချိတ်ဆက်ရန်) သို့မဟုတ် ၎င်းတို့ကို ကျော်ရန် **Only without other people’s servers** (သူစိမ်းဆာဗာမပါဘဲသာ) ကို နှိပ်ပါ။
5. **You are connected** (ချိတ်ဆက်ပြီးပြီ) သို့မဟုတ် **On, without a server** (ဆာဗာမပါဘဲ ဖွင့်ထားသည်) ပေါ်လာသည်အထိ စောင့်ပါ။ ဘရောက်ဇာပြင်ပရှိ အက်ပ်များအတွက် [**Entire computer** (ကွန်ပျူတာတစ်ခုလုံး)](whole-computer.my.md) ကို ဖွင့်ပါ။ သုံးပြီးလျှင် **Disconnect** (ချိတ်ဆက်မှုဖြုတ်ရန်) ကို နှိပ်ပါ။

အခမဲ့ဆာဗာများသည် သူစိမ်းများပိုင် ဖြစ်သည်။ အများသုံးစာမျက်နှာများနှင့် ဗီဒီယိုအတွက် အဆင်ပြေသော်လည်း စကားဝှက်၊ ဘဏ်လုပ်ငန်း သို့မဟုတ် အလုပ်စာရွက်စာတမ်းများအတွက် မသင့်တော်ပါ ([ဘယ်လောက် ဘေးကင်းသလဲ](is-it-safe.my.md))။ အရင်းအမြစ်ကုဒ်ကို AGPL-3.0-only ဖြင့် ဖွင့်ပေးထားသည်။

## Windows SmartScreen က installer ကို ဘာကြောင့် သတိပေးသလဲ

Windows ဗားရှင်းတွင် အခပေးထုတ်ဝေသူလက်မှတ် မပါသေးသဖြင့် ဖိုင်အစစ်ဖြစ်နေလည်း SmartScreen က “Unknown publisher” ဟု ပြသည်။ ဒေါင်းလုဒ်စာမျက်နှာရှိ SHA-256 checksum ကို အရင်စစ်ပါ၊ Smart App Control သို့မဟုတ် ဗိုင်းရပ်စ်ကာကွယ်ရေး သတိပေးချက်များကို ဘယ်တော့မှ မပိတ်ပါနှင့်။

## Windows 7 သို့မဟုတ် Smart App Control နှင့် အလုပ်လုပ်ပါသလား

Proxy Workbench သည် Windows 7 တွင် အလုပ်မလုပ်ပါ။ ကွန်ပျူတာအဟောင်းတစ်လုံးသည် တူညီသော အိမ်ကွန်ရက်ပေါ်ရှိ ကွန်ပျူတာအသစ်ထံမှ ချိတ်ဆက်မှုကို ငှားသုံးနိုင်သည် ([Windows 7 လမ်းညွှန်](windows-7.my.md))။ Smart App Control သည် လက်မှတ်မပါသော အက်ပ်များကို ပိတ်ထားသဖြင့် ၎င်းကို ဖွင့်ထားဆဲထားပြီး အခြားကွန်ပျူတာ သို့မဟုတ် [Android ဖုန်း](phone-android.my.md) ကို သုံးပါ။

## Windows ပရိုဂရမ်တစ်ခုတည်းကိုသာ VPN မှတစ်ဆင့် ပို့လို့ရပါသလား

ရပါသည်။ **All ways and settings → Choose which sites go through the connection → Programs** (နည်းလမ်းများနှင့် ဆက်တင်အားလုံး → ချိတ်ဆက်မှုမှတစ်ဆင့် သွားမည့် ဝဘ်ဆိုက်များကို ရွေးပါ → ပရိုဂရမ်များ) အောက်တွင် **Only these programs through the VPN** (ဤပရိုဂရမ်များကိုသာ VPN မှတစ်ဆင့်) ကို ရွေးပါ၊ ပရိုဂရမ်ကို ထည့်ပြီး **Whole computer, every program (VPN)** (ကွန်ပျူတာတစ်ခုလုံး၊ ပရိုဂရမ်တိုင်း (VPN)) ကို ဖွင့်ပါ ([အသေးစိတ်](one-program.my.md))။

## အလုပ်မဖြစ်လျှင်

- **ဗိုင်းရပ်စ်ကာကွယ်ရေးက `mihomo-` ကို ဖျက်ပစ်သည်။** ထိုသည်မှာ အက်ပ်ထဲတွင် ပါဝင်သော open-source ကွန်ရက်အကူပရိုဂရမ် ဖြစ်သည်။ ဗိုင်းရပ်စ်ကာကွယ်ရေးကို ပိတ်မည့်အစား [တိကျသော အဆင့်များ](../program/download-warnings.md#the-antivirus-removes-only-the-network-component) ကို လိုက်နာပါ။
- **ဘရောက်ဇာတစ်ခုတည်းသာ VPN သုံးနေသည်။** [**Entire computer** (ကွန်ပျူတာတစ်ခုလုံး)](whole-computer.my.md) ကို ဖွင့်ပြီး Windows ခွင့်ပြုချက်ဝင်းဒိုးကို အတည်ပြုပါ။
- **အက်ပ်ပျက်ကျပြီးနောက် အင်တာနက်မရတော့ပါ။** ပရောက်စီဆက်တင်များ ပြန်ထားပေးရန် Proxy Workbench ကို ပြန်ဖွင့်ပါ၊ သို့မဟုတ် [VPN သုံးပြီးနောက် အင်တာနက် ပြန်ပြင်နည်း](fix-internet.my.md) ကို ဖတ်ပါ။

တစ်ခုခု အလုပ်မဖြစ်ဘူးလား။ ဉာဏ်ရည်တုကို မေးပါ၊ သို့မဟုတ် ပရောဂျက်ထံ [Telegram](https://t.me/david1799) သို့မဟုတ် [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) တွင် စာရေးပါ။
