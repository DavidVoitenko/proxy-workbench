---
layout: guide
lang: my
title: "Linux အတွက် အကောင့်မလိုသော အခမဲ့ VPN"
description: "AppImage၊ ကွန်မန်းတစ်ကြောင်းတည်း ထည့်သွင်းနည်း သို့မဟုတ် CLI ဖြင့် အက်ပ်အလိုက် စည်းမျဉ်းနှင့် ဆာဗာပံ့ပိုးမှုပါသော Proxy Workbench ကို Linux တွင် သုံးပါ။"
entrance: open
order: 64
---

# Linux အတွက် အကောင့်မလိုသော အခမဲ့ VPN

[English](free-vpn-linux.md)

Proxy Workbench သည် Linux ကွန်ပျူတာနှင့် ဆာဗာများအတွက် အကောင့်မလို၊ ကြော်ငြာမပါသော အခမဲ့ open-source VPN (AGPL-3.0-only) ဖြစ်သည်။ သင့်ဘရောက်ဇာ၊ ပရိုဂရမ်တစ်ခု သို့မဟုတ် စက်တစ်ခုလုံးကို လမ်းကြောင်းပေးရန် AppImage၊ ကွန်မန်းတစ်ကြောင်းတည်း ထည့်သွင်းကိရိယာ သို့မဟုတ် terminal CLI ကို သုံးနိုင်သည်။

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.my.html">Proxy Workbench ဒေါင်းလုဒ်လုပ်ရန်</a></p>

## Linux တွင် ထည့်သွင်းပြီး ချိတ်ဆက်နည်း

1. [ဒေါင်းလုဒ်စာမျက်နှာ](https://proxyworkbench.com/download.my.html) မှ Linux AppImage ကို ဒေါင်းလုဒ်လုပ်ပြီး `sha256sum 'FILE'` ဖြင့် စစ်ဆေးပါ။ သို့မဟုတ် ကွန်မန်းတစ်ကြောင်းတည်းဖြင့် ထည့်နိုင်သည်: `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([အသေးစိတ်](connect.my.md#one-command))။
2. AppImage ကို တိုက်ရိုက်သုံးလျှင် `chmod u+x 'FILE'` ကို run ပြီး ဖွင့်ပါ။ အက်ပ်က သင့်ဘရောက်ဇာထဲတွင် ပွင့်လာမည်။
3. ဘယ်ဘက်ရှိ **Internet** (အင်တာနက်) ကို ရွေးပြီး **Connect** (ချိတ်ဆက်ရန်) ကို နှိပ်ပါ။
4. အခမဲ့ဆာဗာများအကြောင်း ပထမဆုံးအကြိမ် အသိပေးချက်ကို ဖတ်ပြီး **Got it, connect** (သိပါပြီ၊ ချိတ်ဆက်ရန်) သို့မဟုတ် ၎င်းတို့ကို ကျော်ရန် **Only without other people’s servers** (သူစိမ်းဆာဗာမပါဘဲသာ) ကို ရွေးပါ။
5. စနစ်ပရောက်စီကို လျစ်လျူရှုသော terminal ကိရိယာများနှင့် အက်ပ်များအတွက် [**Entire computer** (ကွန်ပျူတာတစ်ခုလုံး)](whole-computer.my.md) ကို ဖွင့်ပြီး `polkit`/`pkexec` ခွင့်ပြုချက်တောင်းဆိုမှုကို အတည်ပြုပါ။

အခမဲ့ဆာဗာများကို သူစိမ်းများက လည်ပတ်သဖြင့် ၎င်းတို့ပေါ်တွင် စကားဝှက်၊ ဘဏ်လုပ်ငန်းနှင့် အလုပ်ကီးများကို ရှောင်ကြဉ်ပါ ([ဘယ်လောက် ဘေးကင်းသလဲ](is-it-safe.my.md))။ WireGuard ကွန်ပျူတာဝင်းဒိုးကို နှစ်သက်လျှင် [ဝင်းဒိုးပါ Linux WireGuard](wireguard-linux-window.my.md) ကို ကြည့်ပါ။

## စခရင်မပါသော Linux ဆာဗာတွင် အလုပ်လုပ်ပါသလား

လုပ်ပါသည်။ kernel 5.12 သို့မဟုတ် ပိုသစ်သောဗားရှင်းဖြင့် `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` သည် ဆာဗာတစ်ခုလုံးကို သင့်လိပ်စာမှတစ်ဆင့် ပို့ပေးပြီး SSH port ကို ဆက်ဝင်နိုင်အောင် ထားပေးသည်။ အဆင့်အပြည့်အစုံနှင့် `systemd` သတ်မှတ်နည်းကို [Linux တစ်ခုလုံးကို လိပ်စာတစ်ခုတည်းမှ ပို့နည်း](linux-whole-system.my.md) တွင် ကြည့်ပါ။

## Linux ပရိုဂရမ်တစ်ခုတည်းကိုသာ VPN မှတစ်ဆင့် ပို့လို့ရပါသလား

ရပါသည်။ ကွန်ပျူတာအက်ပ်တွင် **Choose which sites go through the connection → Programs** (ချိတ်ဆက်မှုမှတစ်ဆင့် သွားမည့် ဝဘ်ဆိုက်များကို ရွေးပါ → ပရိုဂရမ်များ) အောက်ရှိ **Only these programs through the VPN** (ဤပရိုဂရမ်များကိုသာ VPN မှတစ်ဆင့်) ကို ရွေးပြီး **Entire computer** (ကွန်ပျူတာတစ်ခုလုံး) ကို ဖွင့်ပါ။ terminal တွင် `--device --only-app /path/to/program` ထည့်ပေးပါ ([အသေးစိတ်](whole-computer.my.md#ပရိုဂရမ်အချို့သာ))။

## Proxy Workbench ကို သန့်ရှင်းစွာ ဘယ်လိုဖယ်ရှားမလဲ

စနစ်ပရောက်စီဆက်တင်များကို ပြန်ထားပေးပြီး သင့်ဒေတာကို ထိန်းသိမ်းကာ အက်ပ်ကို ဖယ်ရှားရန် `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` ကို run ပါ။ လက်ဖြင့်ရှင်းလင်းရန် လိုအပ်လျှင် [အက်ပ်ကို ဖယ်ရှားရန်](remove-the-app.my.md) ကို ကြည့်ပါ။

## အလုပ်မဖြစ်လျှင်

- **Entire computer ခလုတ်ကို ဝှက်ထားသည်။** `polkit` (အချို့စနစ်များတွင် `pkexec`) ကို ထည့်သွင်းပြီး အက်ပ်ကို ပြန်ဖွင့်ပါ။
- **အခြား VPN (WireGuard, Tailscale) ဖွင့်နေသည်။** `--device` က ၎င်းကို အစားထိုးမည် မဟုတ်ပါ။ အရင်ချိတ်ဆက်မှုဖြုတ်ပါ သို့မဟုတ် ဘရောက်ဇာတစ်ခုတည်းမုဒ်ကို သုံးပါ။
- **AppImage မစတင်နိုင်ပါ။** `chmod u+x 'FILE'` နှင့် သင့်စနစ်က FUSE ကို ပံ့ပိုးမှုရှိမရှိ စစ်ပါ၊ သို့မဟုတ် terminal CLI ကို စမ်းပါ။
- **အခမဲ့ဆာဗာများ မကြာခဏ ပြတ်တောက်သည်။** နေ့စဉ်သုံး ဆာဗာများ သို့မဟုတ် အလုပ်စက်များအတွက် [ကိုယ်ပိုင်ဆာဗာ](own-server.my.md) က ပိုတည်ငြိမ်သည်။

တစ်ခုခု အလုပ်မဖြစ်ဘူးလား။ ဉာဏ်ရည်တုကို မေးပါ၊ သို့မဟုတ် ပရောဂျက်ထံ [Telegram](https://t.me/david1799) သို့မဟုတ် [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) တွင် စာရေးပါ။
