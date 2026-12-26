---
layout: guide
lang: my
title: "Linux တစ်ခုလုံးကို လိပ်စာတစ်ခုတည်းမှ ပို့ဆောင်ရန်"
description: "စမ်းသပ်ချိန်နှင့် စစ်ဆေးမှုတို့ဖြင့် Linux စနစ်တစ်ခုလုံးကို ပရောက်စီ သို့မဟုတ် ဆာဗာလိပ်စာ တစ်ခုတည်းမှတစ်ဆင့် လွှဲပေးပါ။"
entrance: expert
order: 36
---

# Linux တစ်ခုလုံးကို လိပ်စာတစ်ခုတည်းမှ ပို့ဆောင်ရန်

[English](linux-whole-system.md)

ဘရောက်ဇာ ပရောက်စီ ဆက်တင်များကြောင့် terminal ကိရိယာများ၊ နောက်ခံဝန်ဆောင်မှုများနှင့် Linux အက်ပ်အများအပြားက တိုက်ရိုက်သွားနေဆဲ ဖြစ်သည်။ အသင့်သုံး command နှင့် စစ်ဆေးမှုတို့ဖြင့် Linux စက်တစ်ခုလုံးကို လိပ်စာတစ်ခုတည်းမှတစ်ဆင့် လွှဲပေးနိုင်သည်။

ကာကွယ်မှု အပြည့်အစုံ (`--device --kill-switch`) သည် root အဖြစ် အလုပ်လုပ်ပြီး Linux kernel 5.12 သို့မဟုတ် အသစ်กว่า လိုအပ်သည် (အလိုအလျောက် စတင်ရန် `systemd` လည်း လိုသည်)။ အသုံးပြုသူတစ်ဦးချင်းစီက သီးခြားကီးများကို သိမ်းထားသဖြင့် အဆင့်တိုင်းတွင် `sudo` ထည့်ထားပါ။

ကွန်ပျူတာပရိုဂရမ်ကို မြန်မာဘာသာဖြင့် မရရှိသေးသဖြင့် အင်္ဂလိပ်လို ပြသထားသည်။ ထို့ကြောင့် ၎င်း၏ခလုတ်အမည်များကို ဤနေရာတွင် အင်္ဂလိပ်လိုရေးပြီး အဓိပ္ပာယ်ကို ကွင်းအတွင်း ထည့်ထားသည်။

1. root အတွက် Mihomo အစိတ်အပိုင်းကို ထည့်သွင်းပါ: `sudo proxy-workbench unblock install`။
2. သင့်လိပ်စာ (`socks5://user:pass@host:port`၊ `http://...` ကဲ့သို့ ပရောက်စီ သို့မဟုတ် `vless://...`၊ `wireguard://...` ကဲ့သို့ ဆာဗာလင့်ခ်) ကို သိမ်းပါ: `sudo proxy-workbench unblock add` ကို ရိုက်ပါ၊ လိုင်းကို ကူးထည့်ပြီး Ctrl+D ကို နှိပ်ပါ။ scheme မပါသော ရိုးရိုး `host:port` ပရောက်စီအတွက် `--kind socks5` သို့မဟုတ် `--kind http` ထည့်ပါ။
3. ချိတ်ဆက်မှု ပြတ်သွားလျှင် အားလုံး အလိုအလျောက် ပြန်ကောင်းစေရန် ငါးမိနစ် စမ်းသပ်မှုဖြင့် အရင်စပါ:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   SSH မှတစ်ဆင့် သုံးလျှင် အက်ပ်က SSH ပို့တ်ကို ရှာဖွေပြီး ဆက်ဖွင့်ထားပေးသည်။ ပို့တ်ကို ရှာမတွေ့ပါက `--open-port 22` ထည့်ပါ။ စစ်ဆေးပြီးနောက် `--try-minutes 5` ကို ဖယ်ပါ (သို့မဟုတ် အများပြည်သူသုံး ဆာဗာများအတွက် `--own` ကို `--auto --agree` ဖြင့် အစားထိုးပါ)။
4. ဒုတိယ terminal တစ်ခုတွင် အခြေအနေနှင့် မြင်ရသော အထွက်လိပ်စာကို စစ်ဆေးပါ:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. `Ctrl+C` သို့မဟုတ် `sudo proxy-workbench unblock down` ဖြင့် ချိတ်ဆက်မှုဖြုတ်ပါ။ Linux နှင့်အတူ အလိုအလျောက် စတင်ရန်:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

ဝင်းဒိုးပါသော Linux desktop တွင် ထိုအစား **Internet → All ways and settings → Entire computer** (အင်တာနက် → နည်းလမ်းများနှင့် ဆက်တင်အားလုံး → ကွန်ပျူတာတစ်ခုလုံး) ကို ဖွင့်ပါ (`polkit`/`pkexec` လိုအပ်သည်၊ [VPN မှတစ်ဆင့် သွားမည့်အရာကို ရွေးချယ်ရန်](whole-computer.my.md) ကို ကြည့်ပါ)။

## အလုပ်မဖြစ်လျှင်

- **အခြား VPN (WireGuard၊ Tailscale) ဖွင့်ထားသည်။** ထို tunnel မပျက်စေရန် `--device` က ငြင်းပယ်သည်။ အရင်ပိတ်လိုက်ပါ သို့မဟုတ် တိုက်ရိုက် SSH ဖြင့် ဝင်ပါ။
- **ကီးမရှိကြောင်း root က ပြောသည်။** `sudo` မပါဘဲ `add` လုပ်မိလျှင် ကီးများကို ပုံမှန်အသုံးပြုသူထံ သိမ်းသွားသည်။ `sudo proxy-workbench unblock add` ကို ထပ်လုပ်ပါ။
- **အဝင်ဝန်ဆောင်မှု ပို့တ်တစ်ခု ဆက်ဖွင့်ထားရန် လိုသည်။** `--open-port PORT` ထည့်ပါ (host ကိုယ်တိုင်ပေါ်ရှိ TCP ဖြစ်ပြီး Docker container များကို kill switch က ဆက်ပိတ်ထားသည်)။
- **အသေးစိတ်အချက်အလက်များ။** [မျက်နှာပြင်မပါသော Linux ဆာဗာ](../vpn/linux-server.md) ကို ကြည့်ပါ။

တစ်ခုခု အလုပ်မဖြစ်ဘူးလား။ ဉာဏ်ရည်တုကို မေးပါ၊ သို့မဟုတ် ပရောဂျက်ထံ [Telegram](https://t.me/david1799) သို့မဟုတ် [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) တွင် စာရေးပါ။
