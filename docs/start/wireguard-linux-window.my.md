---
layout: guide
lang: my
title: "ဝင်းဒိုးပါသော Linux ပေါ်ရှိ WireGuard"
description: "Linux ပေါ်ရှိ Proxy Workbench ဝင်းဒိုးတွင် သင့် WireGuard သို့မဟုတ် AmneziaWG .conf ဖိုင်ကို ချိတ်ဆက်ပါ။"
entrance: expert
order: 37
---

# ဝင်းဒိုးပါသော Linux ပေါ်ရှိ WireGuard

[English](wireguard-linux-window.md)

Linux ပေါ်တွင် WireGuard `.conf` ဖိုင် ရှိပြီး `wg-quick` ကို ကိုယ်တိုင် run မည့်အစား Proxy Workbench ဝင်းဒိုးမှ ချိတ်ဆက်လိုပါသည်။

Proxy Workbench သည် Linux ပေါ်တွင် `.conf` ဖိုင်ကို နည်းလမ်းနှစ်မျိုးဖြင့် ပံ့ပိုးပြီးဖြစ်သည်: **Internet** (အင်တာနက်) ဝင်းဒိုးတွင် ကူးထည့်ခြင်း (WireGuard နှင့် AmneziaWG နှစ်ခုစလုံး ရသည်) သို့မဟုတ် NetworkManager တွင် ယာယီပရိုဖိုင် မှတ်ပုံတင်ခြင်း ဖြစ်သည်။

ကွန်ပျူတာပရိုဂရမ်ကို မြန်မာဘာသာဖြင့် မရရှိသေးသဖြင့် အင်္ဂလိပ်လို ပြသထားသည်။ ထို့ကြောင့် ၎င်း၏ခလုတ်အမည်များကို ဤနေရာတွင် အင်္ဂလိပ်လိုရေးပြီး အဓိပ္ပာယ်ကို ကွင်းအတွင်း ထည့်ထားသည်။

1. Linux ပေါ်တွင် Proxy Workbench ကို ဖွင့်ပြီး ဘယ်ဘက်ရှိ **Internet** (အင်တာနက်) ကို ရွေးပါ။ အက်ပ်မရှိသေးဘူးလား။ [ဒေါင်းလုဒ်လုပ်ပါ](https://proxyworkbench.com/download.my.html)၊ ထို့နောက် [ဘေးကင်းစွာ ဖွင့်ပါ](../program/download-warnings.md#if-your-system-warns-about-a-download)။
2. `.conf` ဖိုင်ကို စာသားတည်းဖြတ်ကိရိယာဖြင့် ဖွင့်ပြီး အားလုံး (`[Interface]` နှင့် `[Peer]` နှစ်ခုစလုံး) ကို ကူးယူပါ။ Terminal မှ တစ်ကြိမ်သာ ဖတ်လိုလျှင် `proxy-workbench unblock add --file tunnel.conf` ကို run ပြီး အဆင့် 3 ကို ကျော်ပါ။
3. **I have my own proxy** (ကျွန်ုပ်တွင် ကိုယ်ပိုင် ပရောက်စီရှိသည်) ကို နှိပ်ပါ၊ ပါဝင်သည်များကို အကွက်ထဲ ကူးထည့်ပြီး **Check and connect** (စစ်ဆေးပြီး ချိတ်ဆက်ရန်) ကို နှိပ်ပါ။
4. **You are connected** (ချိတ်ဆက်ပြီးပြီ) ဟု ပေါ်သည်အထိ စောင့်ပါ။ ဘရောက်ဇာပြင်ပရှိ အက်ပ်များကိုပါ WireGuard မှတစ်ဆင့် သွားစေရန် **All ways and settings** (နည်းလမ်းများနှင့် ဆက်တင်များအားလုံး) ကို ဖွင့်ပြီး **Entire computer** (ကွန်ပျူတာတစ်ခုလုံး) ကို ဖွင့်ပါ ([VPN မှတစ်ဆင့် သွားမည့်အရာကို ရွေးပါ](whole-computer.my.md) ကို ကြည့်ပါ)။
5. ပုံမှန်အင်တာနက်ကို ပြန်လိုချင်လျှင် **Disconnect** (ချိတ်ဆက်မှုဖြုတ်ရန်) ကို နှိပ်ပါ။

## စာသားအကွက်ထဲ ကီးမထည့်ဘဲ NetworkManager မုဒ်

စာသားအကွက်ထဲ ကီးမထည့်ဘဲ Linux NetworkManager ကို ဥမင်လမ်းကြောင်း ထိန်းခိုင်းလိုလျှင် Desktop ကို `PROXY_WORKBENCH_HOST_VPN=1` ဖြင့် စတင်ပါ (NetworkManager, `nmcli`, JSON ပါသော `busctl` နှင့် PyGObject လိုအပ်သည်)။ ဂိတ်ဝေးသို့ LAN ဝင်ခွင့်ကို ပိတ်ပါ၊ **Gateway → Temporary WireGuard** (ဂိတ်ဝေး → ယာယီ WireGuard) ကို ဖွင့်ပါ၊ `.conf` ဖိုင်၏ လမ်းကြောင်းအပြည့်အစုံ (ခွင့်ပြုချက် `0400` သို့မဟုတ် `0600`) ကို ထည့်ပြီး **Review registration → Register profile** (မှတ်ပုံတင်ခြင်းကို စစ်ဆေးရန် → ပရိုဖိုင် မှတ်ပုံတင်ရန်) နှင့် **Preview connect → Connect VPN** (ချိတ်ဆက်မှု အကြိုကြည့်ရန် → VPN ချိတ်ဆက်ရန်) ကို နှိပ်ပါ။ လိုအပ်ချက်အပြည့်အစုံ: [WireGuard ပရိုဖိုင် လမ်းညွှန်](../vpn/wireguard-profile.md) (ရုရှားဘာသာဖြင့်)။

## အလုပ်မဖြစ်လျှင်

- **စာသားကို မမှတ်မိပါ။** `[Interface]` (`PrivateKey`, `Address`) နှင့် `[Peer]` (`PublicKey`, `Endpoint`) နှစ်ခုစလုံးကို အပြည့်အစုံ ကူးယူထားကြောင်း စစ်ဆေးပါ။
- **Linux တွင် Entire computer (ကွန်ပျူတာတစ်ခုလုံး) ကို မမြင်ရပါ။** `polkit` (`pkexec`) ကို ထည့်သွင်းပြီး Proxy Workbench ကို ပြန်ဖွင့်ပါ။
- **Temporary WireGuard (ယာယီ WireGuard) က ဖိုင်ကို ငြင်းပယ်သည်။** `chmod 600 file.conf` ကို run ပါ၊ LAN ဂိတ်ဝေး ဝင်ခွင့်ကို ပိတ်ပြီး `PreUp`/`PostUp` ကွန်မန်းများ သို့မဟုတ် AmneziaWG အကွက်များကို ဖယ်ပါ။ AmneziaWG အတွက် အထက်ပါ **Internet** (အင်တာနက်) တက်ဘ် အဆင့်များကို သုံးပါ။
- **ကီးများကို လျှို့ဝှက်ထားရန် လိုသည်။** `.conf` ဖိုင် သို့မဟုတ် ၎င်း၏ကီးများကို ချတ် သို့မဟုတ် အများမြင်နိုင်သော အစီရင်ခံစာများတွင် ဘယ်တော့မှ မပို့ပါနှင့်။

တစ်ခုခု အလုပ်မဖြစ်ဘူးလား။ ဉာဏ်ရည်တုကို မေးပါ၊ သို့မဟုတ် ပရောဂျက်ထံ [Telegram](https://t.me/david1799) သို့မဟုတ် [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) တွင် စာရေးပါ။
