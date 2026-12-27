---
layout: guide
lang: my
title: "Terminal မှတစ်ဆင့် Proxy Workbench ကို ထိန်းချုပ်ပါ"
description: "အက်ပ်ဝင်းဒိုး မဖွင့်ဘဲ ချိတ်ဆက်ပါ၊ အခြေအနေနှင့် ဝဘ်ဆိုက်များကို စစ်ဆေးပြီး ချိတ်ဆက်မှုဖြုတ်ပါ။"
entrance: expert
order: 35
---

# Terminal မှတစ်ဆင့် Proxy Workbench ကို ထိန်းချုပ်ပါ

[English](terminal-control.md)

ဝင်းဒိုးမဖွင့်ဘဲ Terminal မှတစ်ဆင့် ချိတ်ဆက်ရန်၊ ဝဘ်ဆိုက်ဖွင့်မဖွင့် စစ်ဆေးရန်နှင့် ချိတ်ဆက်မှုဖြုတ်ရန်၊ သို့မဟုတ် ဖွင့်ထားပြီးသား ချိတ်ဆက်မှုကို ထိန်းချုပ်ရန် လိုအပ်ပါသည်။

Python package တွင် ကွန်မန်းမှာ `proxy-workbench` ဖြစ်သည်။ Windows installer ဖြင့် ထည့်သွင်းထားလျှင် `proxy-workbench-cli` ကို သုံးပါ။

1. ချိတ်ဆက်မှု အစိတ်အပိုင်း မရှိသေးလျှင် တစ်ကြိမ် ထည့်သွင်းပါ: `proxy-workbench unblock install`။ ဒေါင်းလုဒ်လုပ်ခြင်း ပိတ်ထားလျှင် သိမ်းထားသော Mihomo archive သို့မဟုတ် `.pwopen` ဖိုင်ကို `--file FILE` ဖြင့် ပေးပါ။
2. ရွေးချယ်စရာ: ကိုယ်ပိုင်ကီး သို့မဟုတ် ပရောက်စီကို `proxy-workbench unblock add` (စာကြောင်းကို ကူးထည့်ပြီး Ctrl+D နှိပ်ပါ) သို့မဟုတ် `proxy-workbench unblock add --file FILE` ဖြင့် သိမ်းပါ။ အလိုအလျောက်မုဒ်အတွက် ဤအဆင့်ကို ကျော်နိုင်သည်။
3. ချိတ်ဆက်ပြီး ဤ Terminal ကို ဆက်ဖွင့်ထားပါ:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   အများသုံးဆာဗာများကို မမေးဘဲ ခွင့်ပြုရန် `--agree` ကို ထည့်ပါ၊ သို့မဟုတ် ကိုယ်ပိုင်ကီးများကိုသာ သုံးရန် `--own` ကို သုံးပါ။ `--system-proxy` ကို ချန်ထားလျှင် ဒေသတွင်း `127.0.0.1:PORT` ပရောက်စီ (HTTP နှင့် SOCKS5) ကိုသာ ရမည်။ ငါးမိနစ်အကြာတွင် အလိုအလျောက် ချိတ်ဆက်မှုဖြုတ်ရန် `--try-minutes 5` ကို ထည့်ပါ။
4. ဒုတိယ Terminal တစ်ခုတွင် အခြေအနေနှင့် ဝဘ်ဆိုက်များကို စစ်ဆေးပါ:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   ဝဘ်ဆိုက်အမည် မထည့်လျှင် `check` က ဉာဏ်ရည်တု ဝန်ဆောင်မှုများကို စစ်ဆေးသည်။
5. ပထမ Terminal တွင် `Ctrl+C` နှိပ်၍၊ သို့မဟုတ် အခြား Terminal တစ်ခုမှ `proxy-workbench unblock down` run ၍ ချိတ်ဆက်မှုဖြုတ်ပါ။
6. script များအတွက် `up`, `status`, `check` သို့မဟုတ် `down` တွင် `--json` ကို ထည့်ပါ။

## အလုပ်မဖြစ်လျှင်

- **အစိတ်အပိုင်း မရှိပါ (`core_missing`)။** `proxy-workbench unblock install` ကို အရင် run ပါ၊ သို့မဟုတ် `up` တွင် `--archive FILE` ထည့်ပါ။
- **သိမ်းထားသော ကီး မရှိပါ။** `proxy-workbench unblock add` ကို run ပါ၊ သို့မဟုတ် `up` တွင် `--auto --agree` ထည့်ပါ။
- **အခြား Terminal က ချိတ်ဆက်မှုကို မမြင်ပါ။** ကွန်မန်းနှစ်ခုစလုံးတွင် တူညီသော `--data FOLDER` ကို ထည့်ပေးပါ။
- **အက်ပ်ပျက်ကျပြီးနောက် ကွန်ရက်ဆက်တင်များ ပြောင်းနေဆဲ ဖြစ်သည်။** `proxy-workbench unblock recover` ကို run ပါ။
- **အသေးစိတ် ရွေးချယ်စရာများ။** [Everything about the connection](../vpn/connection-control.md) နှင့် [A Linux server without a screen](../vpn/linux-server.md) (အင်္ဂလိပ်လို) ကို ကြည့်ပါ။

တစ်ခုခု အလုပ်မဖြစ်ဘူးလား။ ဉာဏ်ရည်တုကို မေးပါ၊ သို့မဟုတ် ပရောဂျက်ထံ [Telegram](https://t.me/david1799) သို့မဟုတ် [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) တွင် စာရေးပါ။
