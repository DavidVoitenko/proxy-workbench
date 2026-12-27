---
layout: guide
lang: my
title: "သင့် iPhone: အသင့်တော်ဆုံး နည်းလမ်းတစ်ခု"
description: "အတိုချုံး မေးခွန်း သုံးခုအထိသာ ဖြေပြီး iPhone သို့မဟုတ် iPad တွင် ပိတ်ထားသော ဝဘ်ဆိုက်များ ဖွင့်ရန် ရှင်းလင်းသော နည်းလမ်းတစ်ခုကို အဆင့်တိုင်းနှင့်အတူ ရယူပါ။"
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# သင့် iPhone: အသင့်တော်ဆုံး နည်းလမ်းတစ်ခု

[English](iphone.md)

App Store မှာ ကျွန်ုပ်တို့ရဲ့ ကိုယ်ပိုင်အက်ပ် မရှိပါ။ အခမဲ့ sing-box အက်ပ်မှာ ကျွန်ုပ်တို့ရဲ့ ပရိုဖိုင်ကို ထည့်ပါ သို့မဟုတ် စက်ထဲက VPN ကို သုံးပါ။ တခြားသူတွေ ပိုင်တဲ့ ဆာဗာတွေအတွက် ကျွန်ုပ်တို့ တာဝန်မယူပါ။

[sing-box · ဆက်တင်ပြောင်းနိုင်သည့် ပရိုဖိုင်](iphone-auto-switch.my.md) · [အက်ပ်နှင့် App Store မလိုသော နည်းလမ်း](iphone-built-in-vpn.my.md) · [Proxy Workbench ကို ပင်မမျက်နှာပြင်တွင် ထည့်ရန်](iphone-home-screen.my.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>အခမဲ့ ဆာဗာများအကြောင်း:</strong> ၎င်းတို့ကို သူစိမ်းများက လည်ပတ်ထားပြီး သင်ဖွင့်သော ဝဘ်ဆိုက်များကို မြင်နိုင်သည်။ အခမဲ့ ဆာဗာများမှတစ်ဆင့် ဘဏ်ဝန်ဆောင်မှု မဖွင့်ပါနှင့်၊ စကားဝှက်များ မရိုက်ထည့်ပါနှင့်။</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="မေးခွန်း {total} ခုအနက် {done} ခုမြောက်" data-done-label="သင့်နည်းလမ်း အဆင်သင့်ဖြစ်ပါပြီ" data-next-tpl="{way} ကို စမ်းကြည့်ပါ" data-announce-tpl="အကြံပြုထားသော နည်းလမ်း: {way}" data-reset-announce="အဖြေများကို ဖျက်လိုက်ပါပြီ။ ပထမမေးခွန်းမှ ပြန်စပါ။" markdown="1">
<section class="iphone-picker plate" aria-label="သင့် iPhone အတွက် နည်းလမ်းတစ်ခု ရွေးပါ" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">မေးခွန်း ၂ ခုအနက် ၁ ခုမြောက်</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>ပြန်စရန်</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>သင့်အနားတွင် ကွန်ပျူတာ ရှိပါသလား။</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">ရှိသည်</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">မရှိပါ</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>သင့်တွင် ကိုယ်ပိုင် ကီး သို့မဟုတ် ဆာဗာ ရှိပါသလား။</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">ရှိသည်</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">မရှိပါ</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">အဲဒါ ဘာလဲ မသိပါ</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>ဘာကို ဖွင့်ချင်ပါသလဲ။</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">ဘရောက်ဇာထဲက ဝဘ်ဆိုက်များ</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">အက်ပ်အားလုံး</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">နောက်တစ်ဆင့်ကို မြင်ရန် အပေါ်က အဖြေတစ်ခုကို နှိပ်ပါ။</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="ကျွန်ုပ်တို့စာရင်းပါ Hiddify" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>သင့်အတွက် အသင့်တော်ဆုံး</span></p>

## တစ်ချက်နှိပ်ရုံဖြင့် ကျွန်ုပ်တို့စာရင်းပါ Hiddify

ဤနည်းလမ်းသည် ကွန်ပျူတာမလိုဘဲ သင့် iPhone သို့မဟုတ် iPad ပေါ်ရှိ အက်ပ်အားလုံးတွင် အလုပ်လုပ်သည်။ App Store မှ အခမဲ့အက်ပ်တစ်ခု ထည့်သွင်းပြီး ကျွန်ုပ်တို့၏ အများသုံး ဆာဗာစာရင်း (၃ နာရီတစ်ကြိမ် စစ်ဆေးထားသည်) ကို ထည့်ရုံသာ ဖြစ်သည်။

1. Holistic Resilience ဖန်တီးထားသော **Hiddify Proxy & VPN** ကို [App Store](https://apps.apple.com/app/id6596777532) မှ ထည့်သွင်းပါ။ အခမဲ့ဖြစ်ပြီး iOS သို့မဟုတ် iPadOS 15.5 နှင့်အထက် လိုအပ်သည်။
2. Hiddify ကို ဖွင့်ပါ။ ပထမဆုံးအကြိမ် ဖွင့်သည့်အခါ **Region** အောက်တွင် သင်ယခုရှိနေသော နိုင်ငံကို ရွေးပါ၊ မပါလျှင် **Other** ကို ရွေးပြီး **Start** ကို နှိပ်ပါ။
3. iPhone တွင် ကျွန်ုပ်တို့၏ ဆာဗာစာရင်း အပြည့်အစုံကို ထည့်ရန် အောက်ပါ တစ်ချက်နှိပ်ခလုတ်ကို နှိပ်ပါ (သို့မဟုတ် [ဆာဗာများစာမျက်နှာ](https://proxyworkbench.com/servers.my.html) ကို ဖွင့်ပြီး သင့်နိုင်ငံမှလွဲ၍ မည်သည့်နိုင်ငံ၏ တန်းတွင်မဆို **Hiddify** ကို နှိပ်ပါ)။ Hiddify ဖွင့်ခွင့် ပြုပါ။

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">Hiddify ထဲသို့ ကျွန်ုပ်တို့စာရင်း ထည့်ပါ</a></p>

4. Hiddify က **Add profile?** ဟု မေးလျှင် **OK** ကို နှိပ်ပြီး စာရင်းထည့်သွင်းပြီးသည်အထိ စောင့်ပါ။
5. အဝိုင်းပုံ ခလုတ်ကြီး **Tap to connect** ကို နှိပ်ပါ။ Hiddify က အမြန်ဆုံး ဆာဗာကို အလိုအလျောက် ရွေးပေးမည်။
6. iPhone က VPN ဆက်တင်အကြောင်း မေးသည့်အခါ **Allow** ကို နှိပ်ပြီး သင့် iPhone passcode ကို ရိုက်ထည့်ပါ။ ဤအဆင့်ကို တစ်ကြိမ်သာ လုပ်ရန် လိုသည်။
7. **Connected** ဟု ပြသည်အထိ စောင့်ပြီး လိုအပ်သော ဝဘ်ဆိုက် သို့မဟုတ် အက်ပ်ကို ဖွင့်ပါ။

ဝဘ်ဆိုက်တစ်ခု မဖွင့်သေးလျှင် Hiddify က သင့်နိုင်ငံရှိ ဆာဗာကို ရွေးမိထားခြင်း ဖြစ်နိုင်သည်။ ခလုတ်ကြီးအောက်ရှိ ဆာဗာကတ်ကို နှိပ်ပြီး အခြားနိုင်ငံမှ ဆာဗာတစ်ခုကို ရွေးပါ။

တစ်ချက်နှိပ် လင့်ခ်က ဘာမှ မလုပ်လျှင် [ဆာဗာများစာမျက်နှာ](https://proxyworkbench.com/servers.my.html) ကို ဖွင့်ပြီး **Copy link** ကို နှိပ်ပါ (သို့မဟုတ် ဘေးရှိ **mirror** လင့်ခ်ကို ဖိပြီး ကူးယူပါ)၊ ထို့နောက် Hiddify ၏ ညာဘက်အပေါ်ထောင့်ရှိ **+** နှင့် **Clipboard** ကို နှိပ်ပါ။ နောက်ပိုင်းတွင် စာရင်းအသစ် ရယူရန် ပရိုဖိုင်ကတ်ပေါ်ရှိ မြှားနှစ်ချောင်းပါသော ခလုတ်ကို နှိပ်ပါ။ Hiddify ကို အခြားသူများက ဖန်တီးထားပြီး ဤပရောဂျက်က မထိန်းချုပ်ပါ။

<div class="caution" role="note"><p>ဤအခမဲ့ ဆာဗာများကို သူစိမ်းများက လည်ပတ်ထားပြီး သင်ဖွင့်သော ဝဘ်ဆိုက်များကို မြင်နိုင်သည်။ ထိုဆာဗာများမှတစ်ဆင့် စကားဝှက်မထည့်ပါနှင့်၊ ဘဏ်ဝန်ဆောင်မှု မဖွင့်ပါနှင့်။</p></div>

အသေးစိတ်: [ကွန်ပျူတာမပါဘဲ iPhone တွင် အခမဲ့ VPN](iphone-without-computer.my.md)။

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">အလုပ်မလုပ်ပါက</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">နောက်နည်းလမ်း စမ်းကြည့်ပါ</button>
    <button type="button" class="station iphone-prev" hidden>ယခင်နည်းလမ်း</button>
    <a class="iphone-alt-link" href="it-does-not-work.my.html" hidden>အကူအညီလမ်းညွှန် ဖွင့်ပါ</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>သင့်အတွက် အသင့်တော်ဆုံး</span></p>

## Karing (Hiddify အလုပ်မလုပ်သည့်အခါ သုံးရန် ဒုတိယအက်ပ်)

သင့် App Store တွင် Hiddify မရှိလျှင်၊ ချိတ်ဆက်မရလျှင်၊ သို့မဟုတ် အောက်ပါ iPhone Shortcuts အလိုအလျောက် စတင်ခြင်းကို သုံးချင်လျှင် **Karing** ကို သုံးပါ။ Karing သည် အခမဲ့ဖြစ်သည် (ဖန်တီးသူ Supernova Nebula LLC၊ iOS သို့မဟုတ် iPadOS 15.0 နှင့်အထက်)။

1. App Store မှ [Karing](https://apps.apple.com/app/id6472431552) ကို ထည့်သွင်းပါ။
2. iPhone တွင် [ဆာဗာများစာမျက်နှာ](https://proxyworkbench.com/servers.my.html) ကို ဖွင့်ပြီး လိုချင်သော နိုင်ငံ၏ တန်းရှိ **Copy link** ကို နှိပ်ပါ (သင့်နိုင်ငံကို ရှောင်ပါ)။ GitHub မဖွင့်ပါက ဘေးရှိ **mirror** လင့်ခ်ကို လက်ဖြင့် ဖိပြီး ကူးယူပါ။
3. Karing ကို ဖွင့်ပြီး **Accept & Continue** ကို နှိပ်ပါ။ ဘာသာစကား ရွေးပြီး ညာဘက်အပေါ်ထောင့်ရှိ **Next** ကို နှိပ်ပါ။ **Country Or Region** အောက်တွင် သင်ယခုရှိနေသော နေရာကို ရွေးပါ။ အခြားဘာကိုမျှ မပြောင်းဘဲ **Next** ကို နှိပ်ပြီး နောက်ဆုံးမျက်နှာပြင်တွင် **Done** ကို နှိပ်ပါ။ စာရင်းထည့်ရန် မီနူးက အလိုအလျောက် ပွင့်လာမည်။
4. **Import From Clipboard** ကို နှိပ်ပြီး iPhone က မေးလျှင် paste လုပ်ခွင့် ပြုပါ။
5. **Add Profile Link** မျက်နှာပြင်တွင် လိပ်စာကို ဖြည့်ထားပြီးသား ဖြစ်သည်။ **Remark** အလွတ်ဖြစ်နေလျှင် အမည်တစ်ခုခု ရိုက်ထည့်ပါ။ ညာဘက်အပေါ်ထောင့်ရှိ အမှန်ခြစ်ကို နှိပ်ပြီး **Added successfully** ဟု ပြသည်အထိ စောင့်ကာ **Ok** ကို နှိပ်ပါ။
6. ပင်မမျက်နှာပြင်သို့ ပြန်ရန် ဘယ်ဘက်အပေါ်ထောင့်ရှိ မြှားကို နှိပ်ပြီး အောက်ခြေရှိ အနီရောင်ဒိုင်းပါသော အဝိုင်းခလုတ်ကို နှိပ်ပါ။ iPhone က VPN ဆက်တင်အကြောင်း မေးသည့်အခါ **Allow** ကို နှိပ်ပြီး passcode ရိုက်ထည့်ပါ။
7. ဒိုင်းလေး အစိမ်းရောင် ပြောင်းသွားလျှင် လိုအပ်သော ဝဘ်ဆိုက် သို့မဟုတ် အက်ပ်ကို ဖွင့်ပါ။

VPN ပိတ်ရန် ထိုဒိုင်းကိုပင် ပြန်နှိပ်ပါ။ Karing က စာရင်းကို ၁၂ နာရီတစ်ကြိမ် အလိုအလျောက် အပ်ဒိတ်လုပ်သည်။ ကိုယ်တိုင် အပ်ဒိတ်လုပ်ရန် **My Profiles** ကို ဖွင့်ပြီး မြှားပါသော တိမ်ပုံကို နှိပ်ပါ။ အခကြေးငွေတောင်းသည့် အတုအယောင် အက်ပ်မျိုး မထည့်မိစေရန် App Store တွင် ဖန်တီးသူအမည် (Supernova Nebula LLC) ကို စစ်ဆေးပါ။

<div class="caution" role="note"><p>ဤအခမဲ့ ဆာဗာများကို သူစိမ်းများက လည်ပတ်ထားပြီး သင်ဖွင့်သော ဝဘ်ဆိုက်များကို မြင်နိုင်သည်။ ထိုဆာဗာများမှတစ်ဆင့် စကားဝှက်မထည့်ပါနှင့်၊ ဘဏ်ဝန်ဆောင်မှု မဖွင့်ပါနှင့်။</p></div>

အသေးစိတ်: [ကွန်ပျူတာမပါဘဲ iPhone တွင် အခမဲ့ VPN](iphone-without-computer.my.md#သင့်-app-store-တွင်-hiddify-မရှိပါက)။

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">အလုပ်မလုပ်ပါက</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">နောက်နည်းလမ်း စမ်းကြည့်ပါ</button>
    <button type="button" class="station iphone-prev" hidden>ယခင်နည်းလမ်း</button>
    <a class="iphone-alt-link" href="it-does-not-work.my.html" hidden>အကူအညီလမ်းညွှန် ဖွင့်ပါ</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="ကိုယ်ပိုင် ကီး" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>သင့်အတွက် အသင့်တော်ဆုံး</span></p>

## ကိုယ်ပိုင် ကီး သို့မဟုတ် ဆာဗာ

သင့်တွင် ဆာဗာလင့်ခ် (`vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`) သို့မဟုတ် `https://` စာရင်းသွင်းလင့်ခ် ရှိပြီးသားဆိုလျှင် iPhone တွင် တိုက်ရိုက် ထည့်နိုင်သည်။ ကွန်ပျူတာ မလိုဘဲ အိမ်ပြင်ထွက်ချိန်တွင်လည်း ဆက်လက် အလုပ်လုပ်သည်။

1. စာကြောင်းတစ်ခုလုံးကို ပထမအက္ခရာမှ နောက်ဆုံးအက္ခရာအထိ ကူးယူပါ။
2. Holistic Resilience ဖန်တီးထားသော **Hiddify Proxy & VPN** ကို [App Store](https://apps.apple.com/app/id6596777532) မှ ထည့်သွင်းပါ။ သင့် App Store တွင် မရှိပါက Supernova Nebula LLC ဖန်တီးထားသော [Karing](https://apps.apple.com/app/id6472431552) ကို ထည့်သွင်းပါ။
3. Hiddify တွင် ညာဘက်အပေါ်ထောင့်ရှိ **+** နှင့် **Clipboard** ကို နှိပ်ပါ (မေးလျှင် paste လုပ်ခွင့် ပြုပါ)။ Karing တွင် **My Profiles** (သို့မဟုတ် ထည့်ရန် မီနူး) ကို ဖွင့်ပြီး **Import From Clipboard** ကို နှိပ်ပါ၊ **Remark** အလွတ်ဖြစ်နေလျှင် အမည်တစ်ခု ရိုက်ထည့်ကာ ညာဘက်အပေါ်ထောင့်ရှိ အမှန်ခြစ်ကို နှိပ်ပါ။
4. ချိတ်ဆက်ရန် ခလုတ်ကြီး (Karing တွင် အဝိုင်းပုံ ဒိုင်း) ကို နှိပ်ပါ။ iPhone က VPN ဆက်တင်အကြောင်း မေးလျှင် **Allow** ကို နှိပ်ပြီး passcode ရိုက်ထည့်ပါ။
5. လိုအပ်သော ဝဘ်ဆိုက် သို့မဟုတ် အက်ပ်ကို ဖွင့်ပါ။

**လော့ဂ်အင်နှင့် စကားဝှက်ပါသော အခပေး ပရောက်စီ ရှိပါသလား၊ သို့မဟုတ် ကွန်ပျူတာက QR ကုဒ် ပြင်ဆင်ပေးစေချင်ပါသလား။** ကွန်ပျူတာတွင် Proxy Workbench ကို ဖွင့်ပြီး **Internet** (အင်တာနက်) ကို ရွေးကာ **I have my own proxy** (ကိုယ်ပိုင် ပရောက်စီ ရှိသည်) ကို နှိပ်ပါ၊ လိုင်းကို ထည့်ပြီး **Check and connect** (စစ်ဆေးပြီး ချိတ်ဆက်ပါ) ကို နှိပ်ပါ။ ထို့နောက် **All ways and settings** (နည်းလမ်းနှင့် ဆက်တင်အားလုံး), **Connect a phone, a TV, a console or a router** (ဖုန်း၊ TV၊ ဂိမ်းစက် သို့မဟုတ် ရောက်တာ ချိတ်ဆက်ရန်), **iPhone နှင့် Apple TV** နှင့် **With my server** (ကိုယ်ပိုင် ဆာဗာဖြင့်) ကို နှိပ်ပါ။ iPhone ကင်မရာဖြင့် ကုဒ်ကို စကင်ဖတ်ပြီး စာမျက်နှာအတိုင်း လုပ်ဆောင်ပါ။

သင့်လင့်ခ်ကို လျှို့ဝှက်ထားပါ၊ လင့်ခ်ရရှိသူ မည်သူမဆို သင့်ဆာဗာကို သုံးနိုင်သည်။ ဟို့စတင်းကုမ္ပဏီ သို့မဟုတ် ပရောက်စီ ရောင်းချသူက အင်တာနက် အသွားအလာ သွားရာနေရာကို မြင်ရသည်။ လမ်းညွှန်များ: [ကိုယ်ပိုင် ဆာဗာ ချိတ်ဆက်ရန်](i-have-a-key.my.md) · [ကိုယ်ပိုင် ပရောက်စီဖြင့် ချိတ်ဆက်ရန်](own-proxy.my.md) · [ကိုယ်ပိုင် ဆာဗာ ပြင်ဆင်ရန်](own-server.my.md)။

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">အလုပ်မလုပ်ပါက</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">နောက်နည်းလမ်း စမ်းကြည့်ပါ</button>
    <button type="button" class="station iphone-prev" hidden>ယခင်နည်းလမ်း</button>
    <a class="iphone-alt-link" href="it-does-not-work.my.html" hidden>အကူအညီလမ်းညွှန် ဖွင့်ပါ</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="တူညီသော Wi-Fi ထဲက ကွန်ပျူတာ" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>သင့်အတွက် အသင့်တော်ဆုံး</span></p>

## တူညီသော Wi-Fi ထဲက ကွန်ပျူတာမှတစ်ဆင့် (QR ကုဒ်တစ်ခုတည်း)

iPhone တွင် မည်သည့်အက်ပ်မျှ မလိုပါ။ ကွန်ပျူတာကို ဖွင့်ထားပြီး အိမ်သုံး Wi-Fi မှတစ်ဆင့် ၎င်း၏ VPN ချိတ်ဆက်မှုကို Safari နှင့် အက်ပ်အများစုထံ မျှဝေပေးမည်။ Proxy Workbench မရှိသေးဘူးလား။ [ကွန်ပျူတာအတွက် ဒေါင်းလုဒ်လုပ်ပါ](https://proxyworkbench.com/download.my.html)။

1. ကွန်ပျူတာတွင် Proxy Workbench ကို ဖွင့်ပြီး **Internet** (အင်တာနက်) ကို ရွေးကာ **Connect** (ချိတ်ဆက်ပါ) ကို နှိပ်ပြီး **You are connected** (ချိတ်ဆက်ပြီးပြီ) ဟု ပြသည်အထိ စောင့်ပါ။
2. **All ways and settings** (နည်းလမ်းနှင့် ဆက်တင်အားလုံး) ကို နှိပ်ပါ၊ ထို့နောက် **Connect a phone, a TV, a console or a router** (ဖုန်း၊ TV၊ ဂိမ်းစက် သို့မဟုတ် ရောက်တာ ချိတ်ဆက်ရန်), **iPhone နှင့် Apple TV** နှင့် **Without apps, over this Wi-Fi** (အက်ပ်မပါဘဲ ဤ Wi-Fi ဖြင့်) ကို နှိပ်ပါ။ QR ကုဒ်တစ်ခု မြင်ရမည်။
3. iPhone ကင်မရာကို ကုဒ်ဘက်သို့ ချိန်ပြီး စာမျက်နှာကို ဖွင့်ပါ။ ထိုစာမျက်နှာတွင် **Copy the address** (လိပ်စာ ကူးယူပါ) ကို နှိပ်ပါ။
4. iPhone တွင် **Settings → Wi-Fi** ကို ဖွင့်ပြီး သင့်ကွန်ရက်ဘေးရှိ “i” ကို နှိပ်ပါ။
5. အောက်ဆုံးရှိ **Configure Proxy** ကို ဖွင့်ပြီး **Automatic** ကို ရွေးကာ **URL** ထဲသို့ လိပ်စာကို ထည့်ပြီး **Save** ကို နှိပ်ပါ။
6. ဖုန်းစာမျက်နှာသို့ ပြန်သွားပြီး **Check** (စစ်ဆေးပါ) ကို နှိပ်ပါ။

**သိထားရန်:** ဖုန်းခေါ်ဆိုမှုများ၊ ဂိမ်းများ၊ အီးမေးလ်နှင့် စာတိုပို့အက်ပ်အချို့သည် ကွန်ပျူတာကို ကျော်သွားသည် (ထိုစာမျက်နှာတွင် Telegram အတွက် သီးသန့်ခလုတ် ရှိသည်)။ တစ်ပြိုင်နက် စက် ၈ လုံးအထိ ချိတ်ဆက်နိုင်သည်။ ကွန်ပျူတာ ပိတ်သွားလျှင် သို့မဟုတ် တစ်မိနစ်ခွဲခန့် ချိတ်ဆက်မှု ပြတ်သွားလျှင် iPhone သည် တိုက်ရိုက်အင်တာနက်သို့ အလိုအလျောက် ပြောင်းသွားမည်။ **အသုံးပြုပြီးသွားသည့်အခါ ကွန်ပျူတာပိတ်ထားချိန် ဝဘ်ဆိုက်များ ရပ်မနေစေရန် Configure Proxy ကို Off သို့ ပြန်ထားပါ။**

<div class="caution" role="note"><p>ကွန်ပျူတာက အခမဲ့ ဆာဗာများ သုံးနေလျှင် ၎င်းတို့ကို သူစိမ်းများက လည်ပတ်ထားပြီး သင်ဖွင့်သော ဝဘ်ဆိုက်များကို မြင်နိုင်သည်။ ထိုဆာဗာများမှတစ်ဆင့် စကားဝှက်မထည့်ပါနှင့်၊ ဘဏ်ဝန်ဆောင်မှု မဖွင့်ပါနှင့်။</p></div>

အသေးစိတ်: [iPhone ချိတ်ဆက်ရန် နည်းလမ်းသုံးခု](phone-iphone.my.md#2-အက်ပ်မပါဘဲ-ဤ-wi-fi-မှတစ်ဆင့်)။

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">အလုပ်မလုပ်ပါက</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">နောက်နည်းလမ်း စမ်းကြည့်ပါ</button>
    <button type="button" class="station iphone-prev" hidden>ယခင်နည်းလမ်း</button>
    <a class="iphone-alt-link" href="it-does-not-work.my.html" hidden>အကူအညီလမ်းညွှန် ဖွင့်ပါ</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="အိမ်သုံး ဂိတ်ဝေး" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>သင့်အတွက် အသင့်တော်ဆုံး</span></p>

## အိမ်သုံး ဂိတ်ဝေး (အက်ပ်အားလုံး၊ iPhone တွင် အက်ပ်မလိုပါ)

ဤနည်းလမ်းသည် အိမ်တွင် အမြဲဖွင့်ထားပြီး Ethernet ကြိုးဖြင့် ရောက်တာနှင့် ချိတ်ဆက်ထားသော Linux ကွန်ပျူတာ (NAS၊ Raspberry Pi သို့မဟုတ် Docker ပါသော မီနီကွန်ပျူတာ၊ [လိုအပ်ချက်များ](home-gateway.my.md#ကျွန်ုပ်နှင့်-ကိုက်ညီပါမည်လား) ကို ကြည့်ပါ) အတွက် ဖြစ်သည်။ Linux ကွန်ပျူတာပေါ်ရှိ Wi-Fi ဖြင့် အလုပ်မလုပ်ပါ၊ Windows နှင့် Mac ပေါ်ရှိ Docker ကလည်း ကွန်တိန်နာကို အိမ်သုံးကွန်ရက်ထဲတွင် ကိုယ်ပိုင်လိပ်စာ မပေးနိုင်ပါ။ iPhone တွင် မည်သည့်အက်ပ်မျှ ထည့်စရာမလိုဘဲ အိမ်သုံး Wi-Fi ချိတ်ထားချိန်တွင် အက်ပ်တိုင်း၏ IPv4 အသွားအလာသည် ဂိတ်ဝေးမှတစ်ဆင့် သွားမည် (အသွားအလာ ကျော်မသွားစေရန် ရောက်တာတွင် IPv6 ကို ပိတ်ထားပါ)။

1. သင့် Linux စက်ပေါ်ရှိ ဖိုဒါတစ်ခုထဲသို့ [compose.gateway.yml](../../compose.gateway.yml) ကို ဒေါင်းလုဒ်လုပ်ပါ။
2. `ip route` မှ ရသော တန်ဖိုးများဖြင့် ၎င်းဘေးတွင် `.env` ဖိုင်တစ်ခု ဖန်တီးပါ (တန်ဖိုးများကို single quotes အတွင်း ထည့်ပါ)။

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   ကိုယ်ပိုင် ကီး သို့မဟုတ် စာရင်းသွင်းလင့်ခ် ရှိပါသလား။ ၎င်းကို `PW_VPN_KEY='...'` ထဲသို့ ထည့်ပြီး `PW_VPN_STRANGERS` ကို ဖျက်ပါ။
3. ကွန်တိန်နာကို စတင်ပါ: `docker compose -f compose.gateway.yml up -d`။
4. `docker compose -f compose.gateway.yml ps` တွင် `healthy` ဟု ပြသည်အထိ စောင့်ပါ။
5. သင့် iPhone အတွက် တိကျသော ဂဏန်းများကို ထုတ်ကြည့်ပါ:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   သင့်ရောက်တာက IPv6 ပေးနေလျှင် ရောက်တာဆက်တင်ထဲတွင် IPv6 ကို အရင်ပိတ်ပါ၊ မပိတ်လျှင် အသွားအလာအချို့က VPN ကို ကျော်သွားမည်။

6. iPhone တွင် **Settings → Wi-Fi** ကို ဖွင့်ပြီး အိမ်သုံးကွန်ရက်ဘေးရှိ “i” ကို နှိပ်ပါ။ **Configure IP** ကို ဖွင့်ပြီး **Manual** ကို ရွေးကာ အထက်ပါ အဖြေမှ **IP Address**, **Subnet Mask** နှင့် **Router** တို့ကို ရိုက်ထည့်ပြီး **Save** ကို နှိပ်ပါ။ ထို့နောက် **Configure DNS** ကို ဖွင့်ပြီး **Manual** ကို ရွေးကာ DNS အဟောင်းများကို ဖယ်ပြီး အဖြေမှ **DNS** လိပ်စာကို ထည့်ကာ **Save** ကို နှိပ်ပါ။

အိမ်ပြင်ထွက်ချိန် သို့မဟုတ် ပုံမှန်အင်တာနက် ပြန်လိုချင်ချိန်တွင် **Configure IP** နှင့် **Configure DNS** ကို **Automatic** သို့ ပြန်ပြောင်းပါ။ VPN ဆာဗာ တစ်ခုမျှ တုံ့ပြန်ခြင်း မရှိလျှင် IPv4 အသွားအလာသည် တိုက်ရိုက်မထွက်ဘဲ ရပ်သွားမည် (ရောက်တာတွင် IPv6 ပိတ်ထားလျှင် မည်သည့်အသွားအလာမျှ တိုက်ရိုက်မထွက်ပါ)။

<div class="caution" role="note"><p><code>PW_VPN_STRANGERS='yes'</code> သုံးထားလျှင် ဆာဗာများကို သူစိမ်းများက လည်ပတ်ထားပြီး သင်ဖွင့်သော ဝဘ်ဆိုက်များကို မြင်နိုင်သည် (လိပ်စာဖုံးကွယ်မှု မဖွင့်ထားသရွေ့ ကျွန်ုပ်တို့စာရင်းထဲရှိ ဘဏ်များ၊ ငွေပေးချေမှုဝန်ဆောင်မှုများ၊ ရောင်းချသူအကောင့်များနှင့် အစိုးရဝန်ဆောင်မှုများသည် တိုက်ရိုက်သွားသည်)။ အခမဲ့ ဆာဗာများမှတစ်ဆင့် စကားဝှက်မထည့်ပါနှင့်၊ ဘဏ်ဝန်ဆောင်မှု မဖွင့်ပါနှင့်။</p></div>

အသေးစိတ်: [တစ်အိမ်လုံးအတွက် VPN: ဂိမ်းစက်၊ TV၊ iPhone](home-gateway.my.md)။

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">အလုပ်မလုပ်ပါက</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">နောက်နည်းလမ်း စမ်းကြည့်ပါ</button>
    <button type="button" class="station iphone-prev" hidden>ယခင်နည်းလမ်း</button>
    <a class="iphone-alt-link" href="it-does-not-work.my.html" hidden>အကူအညီလမ်းညွှန် ဖွင့်ပါ</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## အလိုအလျောက် ဖွင့်ပါ

Apple ၏ **Shortcuts** အက်ပ်နှင့် **Karing** ကို သုံးပြီး သင်ရွေးထားသော အက်ပ်တစ်ခု ဖွင့်လိုက်ချိန်တွင် iPhone က VPN ကို အလိုအလျောက် စတင်ပေးစေနိုင်သည်။ iOS က VPN ဆက်တင်ကို သိမ်းထားနိုင်စေရန် Karing ထဲတွင် ကိုယ်တိုင် အနည်းဆုံး တစ်ကြိမ် အရင်ချိတ်ဆက်ထားပါ။

1. သင့် iPhone ပေါ်ရှိ **Shortcuts** အက်ပ်ကို ဖွင့်ပြီး အောက်ခြေရှိ **Automation** တက်ဘ်သို့ သွားပါ။
2. အလိုအလျောက်လုပ်ဆောင်မှု အသစ်တစ်ခု ဖန်တီးရန် **+** ကို နှိပ်ပြီး **App** ကို ရွေးပါ။
3. လိုချင်သော အက်ပ်ကို ရွေးပါ၊ **Is Opened** ကို အမှန်ခြစ်ထားပြီး **Run Immediately** ကို ရွေးကာ **Next** ကို နှိပ်ပါ။
4. **New Blank Automation** ကို နှိပ်ပြီး **Karing** ကို ရှာကာ ၎င်း၏ VPN ခလုတ် လုပ်ဆောင်ချက်ကို ထည့်ပြီး **ON** ခလုတ်ကို ဖွင့်ထားပါ။
5. **Done** ကို နှိပ်ပါ။ ယခု ထိုအက်ပ်ကို ဖွင့်လိုက်တိုင်း Karing ကို ချိတ်ဆက်ရန် ပြောလိမ့်မည်။ အက်ပ်မှ ထွက်ချိန်တွင် VPN ပိတ်စေချင်လျှင် **Is Closed** နှင့် ထိုခလုတ်ကို ပိတ်ထားသော ဒုတိယ အလိုအလျောက်လုပ်ဆောင်မှု တစ်ခု ဖန်တီးပါ။

**အချိန်တိုင်း ချိတ်ဆက်ထားရန် (Connect On Demand):** Karing သည် iOS ၏ **Connect On Demand** ကိုလည်း ပံ့ပိုးပေးသည်။ **Settings → VPN** ကို ဖွင့်ပြီး **Karing** ဘေးရှိ “i” ကို နှိပ်ကာ **Connect On Demand** (သို့မဟုတ် Karing အတွင်းရှိ **Always keep connected**) ကို ဖွင့်ပါ။

**Hiddify အကြောင်း:** Hiddify ၏ iOS တန်နယ်သည် အက်ပ်အတွင်းမှသာ စတင်သောကြောင့် အက်ပ်ဖွင့်ချိန်တွင် VPN စတင်ပေးမည့် iOS Shortcuts လုပ်ဆောင်ချက် မပါပါ (ချိတ်ဆက်မှု ပြတ်သွားပြီးနောက် ပြန်ချိတ်ရန် **Always-on VPN** သာ ပါသည်)။ သတ်မှတ်ထားသော အက်ပ်တစ်ခု ဖွင့်ချိန်တွင် VPN စတင်စေချင်လျှင် **Karing** ကို သုံးပါ။ အချို့ iOS ဗားရှင်းများတွင် Karing ၏ Shortcuts ခလုတ်က အခြေအနေကို မပြောင်းနိုင်တာမျိုး ဖြစ်တတ်သည်။ ထိုသို့ ဖြစ်လျှင် Karing အတွင်းရှိ ဒိုင်းကို နှိပ်ပြီး ဖွင့်ပါ။

</section>

အခြား iPhone လမ်းညွှန်များ: [အခမဲ့ အက်ပ် ငါးခုလုံး](iphone-apps.my.md) · [iPhone အဟောင်း (iOS 12–14)](iphone-old.my.md) · [Wi-Fi သို့မဟုတ် အက်ပ်အလိုက် အလိုအလျောက် စတင်ရန်](iphone-auto-vpn.my.md) · [အက်ပ်တစ်ခုအတွက် VPN ကျော်ရန်](iphone-exclude-app.my.md) · [iOS အပ်ဒိတ်ပြီးနောက် ပျက်သွားလျှင်](iphone-after-update.my.md) · [စာဝှက်ထားသော DNS နှင့် Wi-Fi ပရောက်စီ](iphone-dns-proxy.my.md)။

တစ်ခုခု အလုပ်မဖြစ်ဘူးလား။ ဉာဏ်ရည်တုကို မေးပါ၊ သို့မဟုတ် [Telegram](https://t.me/david1799) သို့မဟုတ် [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) တွင် ပရောဂျက်ထံ စာရေးပါ။
