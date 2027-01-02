---
layout: guide
lang: my
title: "ကိုယ်ပိုင် VPN ဆာဗာအတွက် ရောက်တာဖိုင် ပြင်ဆင်ရန်"
description: "ရောက်တာအမျိုးအစား ခြောက်မျိုးအတွက် WireGuard ပရိုဖိုင် သို့မဟုတ် OpenClash အတွက် VLESS ပရိုဖိုင် ဖန်တီးပါ။ ဖိုင်ကို အော့ဖ်လိုင်းစစ်ဆေးပြီး ပြန်ပြောင်းနည်းကို သိမ်းထားပါ။"
entrance: open
order: 34.1
---

# ကိုယ်ပိုင် VPN ဆာဗာအတွက် ရောက်တာဖိုင် ပြင်ဆင်ရန်

[English](home-router.md)

[ကိုယ်ပိုင်ဆာဗာ](own-server.my.md) နှင့် ရောက်တာအတွက် သီးခြား client ပရိုဖိုင်တစ်ခု လိုအပ်သည်။ WireGuard client တစ်ခုတည်းကို ဖုန်းပေါ်တွင် တစ်ပြိုင်တည်း ပြန်မသုံးပါနှင့်။ အခမဲ့ အများသုံးစာရင်းများကို ရောက်တာပေါ် မတင်ပါနှင့်။ ကွန်မန်းသည် စက်တွင်းဖိုင်တစ်ခုကိုသာ ယူပြီး ဆာဗာကို မည်သူပိုင်ဆိုင်ကြောင်း အတည်မပြုနိုင်ပါ။

## ဖိုင်ကို ပြင်ဆင်ရန်

1. **အရင်ဆုံး ကွန်ပျူတာတွင် အရန်သိမ်းဆည်းမှု (backup) တစ်ခု သိမ်းပါ။** လက်ရှိ DNS၊ route များ၊ စက်စည်းမျဉ်းများနှင့် VPN ဆက်တင်များကို မှတ်သားထားပါ။ စမ်းသပ်နေစဉ် ရောက်တာနှင့် ကြိုးဖြင့် ချိတ်ထားပါ။ ပရိုဖိုင်အမည်အသစ်တစ်ခု သုံးပါ။
2. Proxy Workbench ထည့်သွင်းထားသော Linux သို့မဟုတ် macOS ပေါ်တွင် သင့်ကိုယ်ပိုင်ပရိုဖိုင်ကို သီးသန့်စက်တွင်းဖိုဒါတစ်ခုထဲ၌ `input.conf` အဖြစ် သိမ်းပါ။ အရွယ်အစားကန့်သတ်ချက်မှာ 16 KiB ဖြစ်သည်။ ပုံမှန်ဖိုင်ကိုသာ သုံးပြီး key ကို ကွန်မန်းလိုင်းထဲ မထည့်ပါနှင့်။
3. အောက်ပါ ပထမကော်လံမှ အမည်တစ်ခုကို ရွေးပါ။ ဥပမာ Keenetic အတွက် အောက်ပါအတိုင်း run ပါ:

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. ထည့်သွင်းခြင်း (import) မပြုမီ `router-kit/steps.txt` ကို ဖွင့်ဖတ်ပါ။ ပရိုဂရမ်က ပရိုဖိုင်ကို အော့ဖ်လိုင်းစစ်ဆေးပြီး import ဖိုင်ကို ခွင့်ပြုချက် `0600` ဖြင့် ရေးပေးကာ ရောက်တာကို မပြောင်းလဲဘဲ ထားသည်။ အကြိမ်တိုင်း ဖိုဒါအသစ်တစ်ခု ရွေးပါ။ ဖိုဒါနှင့် အရန်သိမ်းဆည်းမှုကို လျှို့ဝှက်ထားပါ။

WireGuard သည် interface တစ်ခု၊ peer တစ်ခု၊ IPv4 လိပ်စာတစ်ခုနှင့် `AllowedIPs = 0.0.0.0/0` ပါသော စံ client ဖိုင်တစ်ခု လိုအပ်သည်။ IPv6 လိပ်စာ ထည့်ထားပါက `::/0` ကိုပါ ထည့်ပေးပါ။ IPv4 သီးသန့် ပရိုဖိုင်တွင်လည်း IPv6 အသွားအလာ တန်နယ်ကို မကျော်ဖြတ်စေရန် `::/0` ကို ထည့်ထားနိုင်သည်။ စခရစ်များ၊ search domain များ၊ AmneziaWG နှင့် ထပ်နေသော route များကို ငြင်းပယ်သည်။ ပရိုဂရမ်က သန့်ရှင်းသော `home.conf` တစ်ခု ရေးပြီး ပြန်ဖတ်စစ်ဆေးသည်။ import မလုပ်မီ သင့်မော်ဒယ်၏ IPv6၊ DNS နှင့် အပိုအကွက်များ ပံ့ပိုးမှုကို စစ်ဆေးပါ။

VLESS သည် [OpenClash](https://github.com/vernesong/OpenClash) နှင့် ကိုက်ညီသော Mihomo core ပါသည့် `openwrt` အတွက် ဖြစ်သည်။ TLS လက်မှတ်စစ်ဆေးမှု သို့မဟုတ် Reality ပါသော VLESS လင့်ခ်တစ်ခုတည်းကို input ဖိုင်ထဲတွင် သိမ်းပါ။ ကွန်မန်းက `home.yaml` ကို ထုတ်ပေးသည်။ OpenClash ထဲတွင် **Config Manage → Upload** ကို သုံးပါ။ ဖွင့်မသုံးမီ ၎င်း၏ routing နှင့် DNS ဆက်တင်များကို စစ်ဆေးပါ။ ဤအရာသည် OpenWrt အတွက် သီးခြားပက်ကေ့ဂျ် ဖြစ်သည်။ ဇယားထဲရှိ အခြားမည်သည့် target မျှ ဤကွန်မန်းတွင် VLESS ကို လက်မခံပါ။

## WireGuard ကို မည်သည့်နေရာတွင် import လုပ်ရမလဲ

သင့်မော်ဒယ်အတွက် ထုတ်လုပ်သူ၏ လမ်းညွှန်ကို သုံးပါ။ ဖော်ပြထားသော client သို့မဟုတ် import ရွေးချယ်မှု မရှိပါက ဤနေရာတွင် ရပ်ပါ။

| အမည် | Import နှင့် routing |
| --- | --- |
| `openwrt` | [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js) ပါသော [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client)။ Network → Interfaces တွင် `pwhome` အမည်ရှိ WireGuard VPN interface တစ်ခု ထည့်ပါ။ Load configuration ကို သုံးပါ။ firewall zone၊ forwarding နှင့် Route Allowed IPs တို့ကို စစ်ဆေးပါ။ default route တစ်ခုသည် အိမ်တစ်အိမ်လုံးကို သက်ရောက်နိုင်သည်။ |
| `keenetic` | WireGuard ပါသော [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html)။ Other connections → WireGuard တွင် Import from a file ကို ရွေးပါ။ [တန်နယ်မှတစ်ဆင့် အင်တာနက်သုံးခွင့်](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) နှင့် ချိတ်ဆက်မှု ဦးစားပေးအစီအစဉ်များကို စစ်ဆေးပါ။ |
| `mikrotik` | `wg-import config-file` ပါသော [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/)။ Files ထဲတွင် `home.conf` ကို အပ်လုဒ်လုပ်ပြီးနောက် `steps.txt` ထဲရှိ import ကွန်မန်းကို သုံးပါ။ import လုပ်ပြီးနောက် အပ်လုဒ်လုပ်ထားသော ဖိုင်ကို ဖျက်ပါ။ interface လိပ်စာ၊ route များ၊ firewall နှင့် source NAT တို့ကို စစ်ဆေးပါ။ import လုပ်ရုံဖြင့် တီဗီကို လမ်းကြောင်းမပြောင်းပေးပါ။ |
| `asus-merlin` | WireGuard Client ပါသော [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog)။ VPN → VPN Client တွင် WireGuard ကို ရွေးပြီး ဖိုင်ကို import လုပ်ကာ VPN Director ထဲတွင် စက်စည်းမျဉ်း သတ်မှတ်ပါ။ |
| `gl-inet` | [GL.iNet firmware 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/)။ VPN → WireGuard Client တွင် ပရိုဖိုင်တစ်ခုကို လက်ဖြင့်ထည့်ပြီး ဖိုင်ကို အပ်လုဒ်လုပ်ပါ။ VPN Dashboard ထဲတွင် ပရိုဖိုင်နှင့် စက်များကို ရွေးပါ။ |
| `fritzbox` | [WireGuard provider import ပါသော FRITZ!OS](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/)။ Internet → Permit Access → VPN (WireGuard) တွင် ကွန်ရက်ချိတ်ဆက်မှုတစ်ခု ထည့်ပါ။ အဝေးဘက်အတွက် ရှိပြီးသား configuration ကို ရွေးပြီး ဖိုင်ကို import လုပ်ပါ။ မည်သည့်စက်များက သုံးမည်ကို စစ်ဆေးပါ။ |

## စစ်ဆေးရန်နှင့် မူလအတိုင်း ပြန်ထားရန်

ဖွင့်မသုံးမီ DNS၊ IPv6 နှင့် တန်နယ်ပြတ်သွားသည့်အခါ ကွန်ရက်အသွားအလာကို ပိတ်ဆို့မည့် ရွေးချယ်မှုကို စစ်ဆေးပါ။ မဟုတ်ပါက ရောက်တာသည် တိုက်ရိုက်ပို့လွှတ်နိုင်သည်။ ဖြစ်နိုင်ပါက စက်တစ်ခုတည်းဖြင့် အရင်စပါ။ [လိပ်စာကို စစ်ဆေးပါ](check-connection.my.md)၊ ထို့နောက် VPN ဆာဗာကို ပိတ်လိုက်သည့်အခါ စာမျက်နှာအသစ် မပွင့်တော့ကြောင်း အတည်ပြုပါ။

မူလအတိုင်း ပြန်ထားရန် သင်ထည့်ထားသော စက်စည်းမျဉ်းအသစ်ကို ဖယ်ရှားပြီး ပရိုဖိုင်အသစ်ကို ပိတ်ကာ ဖျက်ပါ၊ ထို့နောက် မူလ route များ၊ firewall နှင့် DNS ကို ပြန်ထားပါ။ OpenWrt အတွက် `ifdown pwhome` သည် ထိုအမည်ဖြင့် သင်ဖန်တီးထားသော interface တစ်ခုတည်းကိုသာ ရပ်တန့်ပေးသည်။ OpenClash အတွက် ၎င်းကို ရပ်ပြီး ယခင်ဖိုင်နှင့် မုဒ်ကို ပြန်ထားပါ။ MikroTik တွင် မပိတ်မီ interface အမည်ကို စစ်ဆေးပါ။ အရန်သိမ်းဆည်းမှုအပြည့်ကို ပြန်တင်ခြင်းသည် နောက်ပိုင်းပြောင်းလဲမှုများကိုပါ ပယ်ဖျက်ပြီး ရောက်တာကို ပြန်စ (reboot) စေသည်။ အရင်ဆုံး `steps.txt` ထဲရှိ သီးခြားအဆင့်များကို ဖတ်ပါ။

တစ်ခုခု အလုပ်မဖြစ်ဘူးလား။ ဉာဏ်ရည်တုကို မေးပါ၊ သို့မဟုတ် [Telegram](https://t.me/david1799) သို့မဟုတ် [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) တွင် ပရောဂျက်ထံ စာရေးပါ။
