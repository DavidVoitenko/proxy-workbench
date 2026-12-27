---
layout: guide
lang: ur
title: "آپ کا iPhone: ایک موزوں طریقہ"
description: "زیادہ سے زیادہ تین مختصر سوالوں کا جواب دیں اور ہر قدم کے ساتھ iPhone یا iPad پر بلاک ویب سائٹس کھولنے کا ایک واضح طریقہ حاصل کریں۔"
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# آپ کا iPhone: ایک موزوں طریقہ

[English](iphone.md)

App Store پر ہماری اپنی کوئی ایپ نہیں ہے۔ مفت sing-box ایپ میں ہمارا پروفائل شامل کریں یا ڈیوائس کا اپنا VPN استعمال کریں۔ دوسروں کے سرورز کی ذمہ داری ہماری نہیں ہے۔

[sing-box · اضافی ترتیبات والا پروفائل](iphone-auto-switch.ur.md) · [ایپ اور App Store کے بغیر](iphone-built-in-vpn.ur.md) · [Proxy Workbench ہوم اسکرین پر شامل کریں](iphone-home-screen.ur.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>مفت سروروں کے بارے میں:</strong> انہیں اجنبی لوگ چلاتے ہیں اور دیکھتے ہیں کہ آپ کون سی ویب سائٹس کھولتے ہیں۔ مفت سروروں کے ذریعے بینک نہ کھولیں اور پاس ورڈ نہ لکھیں۔</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="سوال {done} از {total}" data-done-label="آپ کا طریقہ تیار ہے" data-next-tpl="{way} آزمائیں" data-announce-tpl="تجویز کردہ طریقہ: {way}" data-reset-announce="جوابات صاف ہو گئے۔ پہلے سوال سے شروع کریں۔" markdown="1">
<section class="iphone-picker plate" aria-label="اپنے iPhone کے لیے ایک طریقہ چنیں" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">سوال 1 از 2</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>دوبارہ شروع کریں</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>کیا آپ کے پاس کوئی کمپیوٹر موجود ہے؟</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">ہاں</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">نہیں</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>کیا آپ کے پاس اپنی کلید یا سرور ہے؟</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">ہاں</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">نہیں</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">مجھے نہیں معلوم کہ یہ کیا ہے</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>آپ کیا کھولنا چاہتے ہیں؟</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">براؤزر میں ویب سائٹس</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">تمام ایپس</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">اگلا مرحلہ دیکھنے کے لیے اوپر کسی جواب پر ٹیپ کریں۔</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="ہماری فہرست کے ساتھ Hiddify" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>آپ کے لیے بہترین انتخاب</span></p>

## ایک ٹیپ میں ہماری فہرست کے ساتھ Hiddify

یہ کمپیوٹر کی ضرورت کے بغیر آپ کے iPhone یا iPad کی تمام ایپس کے لیے کام کرتا ہے۔ آپ App Store سے ایک مفت ایپ انسٹال کرتے ہیں اور ہماری کھلی سرور فہرست (جو ہر 3 گھنٹے بعد جانچی جاتی ہے) شامل کرتے ہیں۔

1. [App Store](https://apps.apple.com/app/id6596777532) سے **Hiddify Proxy & VPN** انسٹال کریں، ڈویلپر Holistic Resilience۔ یہ مفت ہے اور اس کے لیے iOS یا iPadOS 15.5 یا نیا ورژن چاہیے۔
2. Hiddify کھولیں۔ پہلی بار کھولنے پر **Region** (علاقہ) کے نیچے وہ ملک چنیں جہاں آپ ابھی ہیں، یا اگر نہ ہو تو **Other** (دیگر)، اور **Start** (شروع کریں) پر ٹیپ کریں۔
3. iPhone پر ہماری مکمل سرور فہرست شامل کرنے کے لیے نیچے ایک ٹیپ والے بٹن پر ٹیپ کریں (یا [سرور کا صفحہ](https://proxyworkbench.com/servers.ur.html) کھولیں اور اپنے ملک کے علاوہ کسی بھی ملک کی قطار میں **Hiddify** پر ٹیپ کریں)۔ Hiddify کھلنے کی اجازت دیں۔

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">ہماری فہرست Hiddify میں شامل کریں</a></p>

4. Hiddify پوچھتا ہے **Add profile?** (پروفائل شامل کریں؟)۔ **OK** پر ٹیپ کریں اور فہرست شامل ہونے کا انتظار کریں۔
5. بڑا گول بٹن **Tap to connect** (کنیکٹ کرنے کے لیے ٹیپ کریں) دبائیں۔ Hiddify خود سب سے تیز سرور چن لے گا۔
6. iPhone آپ سے VPN کنفیگریشن کے بارے میں پوچھے گا: **Allow** پر ٹیپ کریں، پھر اپنا iPhone پاس کوڈ درج کریں۔ یہ صرف ایک بار کرنا ہوتا ہے۔
7. **Connected** (کنیکٹ ہو گیا) آنے کا انتظار کریں اور مطلوبہ ویب سائٹ یا ایپ کھولیں۔

اگر کوئی ویب سائٹ پھر بھی نہ کھلے تو ہو سکتا ہے Hiddify نے آپ کے اپنے ملک کا سرور چن لیا ہو: بڑے بٹن کے نیچے سرور کارڈ پر ٹیپ کریں اور کسی دوسرے ملک کا سرور چنیں۔

اگر ایک ٹیپ والا لنک کچھ نہ کرے تو [سرور کا صفحہ](https://proxyworkbench.com/servers.ur.html) کھولیں، **ربط نقل کریں** پر ٹیپ کریں (یا اس کے پاس **متبادل نقل** لنک کو دبا کر نقل کریں)، پھر Hiddify میں اوپر دائیں طرف **+** اور **Clipboard** (کلپ بورڈ) پر ٹیپ کریں۔ بعد میں تازہ فہرست لینے کے لیے پروفائل کارڈ پر دو تیروں والا بٹن دبائیں۔ Hiddify دوسرے لوگ بناتے ہیں اور اس پروجیکٹ کا اس پر کوئی کنٹرول نہیں۔

<div class="caution" role="note"><p>یہ مفت سرور اجنبی لوگ چلاتے ہیں اور دیکھتے ہیں کہ آپ کون سی ویب سائٹس کھولتے ہیں۔ ان کے ذریعے پاس ورڈ نہ لکھیں اور بینک نہ کھولیں۔</p></div>

مزید تفصیل: [کمپیوٹر کے بغیر iPhone پر مفت VPN](iphone-without-computer.ur.md)۔

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">کام نہیں کیا؟</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">اگلا طریقہ آزمائیں</button>
    <button type="button" class="station iphone-prev" hidden>پچھلا طریقہ</button>
    <a class="iphone-alt-link" href="it-does-not-work.ur.html" hidden>مدد کی ہدایت کھولیں</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>آپ کے لیے بہترین انتخاب</span></p>

## Karing (جب Hiddify کام نہ کرے تو دوسری ایپ)

اگر Hiddify آپ کے App Store میں نہ ہو، کنیکٹ نہ ہو، یا آپ نیچے دی گئی iPhone Shortcuts آٹومیشن چاہتے ہوں تو **Karing** استعمال کریں۔ Karing مفت ہے (ڈویلپر Supernova Nebula LLC، iOS یا iPadOS 15.0 یا نیا ورژن)۔

1. App Store سے [Karing](https://apps.apple.com/app/id6472431552) انسٹال کریں۔
2. iPhone پر [سرور کا صفحہ](https://proxyworkbench.com/servers.ur.html) کھولیں اور مطلوبہ ملک کی قطار میں **ربط نقل کریں** پر ٹیپ کریں (اپنے ملک سے بچیں)۔ اگر GitHub نہ کھلے تو ساتھ والے **متبادل نقل** لنک پر انگلی دبا کر اسے نقل کریں۔
3. Karing کھولیں اور **Accept & Continue** (قبول کریں اور جاری رکھیں) پر ٹیپ کریں۔ اپنی زبان چنیں اور اوپر دائیں طرف **Next** (اگلا) پر ٹیپ کریں۔ **Country Or Region** (ملک یا علاقہ) کے نیچے وہ جگہ چنیں جہاں آپ ابھی ہیں۔ **Next** پر ٹیپ کریں، پھر باقی کچھ بدلے بغیر آخری اسکرین پر **Done** (ہو گیا) دبائیں۔ فہرست شامل کرنے کا مینو خود کھل جائے گا۔
4. **Import From Clipboard** (کلپ بورڈ سے درآمد کریں) پر ٹیپ کریں اور iPhone پوچھے تو چسپاں کرنے کی اجازت دیں۔
5. **Add Profile Link** (پروفائل لنک شامل کریں) اسکرین پر پتہ پہلے سے لکھا ہوتا ہے۔ اگر **Remark** (ریمارک) خالی ہو تو وہاں کوئی بھی نام لکھ دیں۔ اوپر دائیں طرف صحیح کے نشان پر ٹیپ کریں، **Added successfully** (کامیابی سے شامل ہو گیا) آنے کا انتظار کریں اور **Ok** پر ٹیپ کریں۔
6. مرکزی اسکرین پر واپس جانے کے لیے اوپر بائیں طرف والے تیر پر ٹیپ کریں، پھر نیچے سرخ ڈھال والا گول بٹن دبائیں۔ جب iPhone VPN کنفیگریشن کے بارے میں پوچھے تو **Allow** پر ٹیپ کریں اور پاس کوڈ درج کریں۔
7. جب ڈھال سبز ہو جائے تو مطلوبہ ویب سائٹ یا ایپ کھولیں۔

VPN بند کرنے کے لیے اسی ڈھال پر ٹیپ کریں۔ Karing ہر 12 گھنٹے بعد فہرست خود اپ ڈیٹ کرتا ہے۔ خود اپ ڈیٹ کرنے کے لیے **My Profiles** (میری پروفائلز) کھولیں اور تیر والے بادل پر ٹیپ کریں۔ App Store میں ڈویلپر کا نام (Supernova Nebula LLC) ضرور دیکھیں تاکہ کوئی پیڈ نقلی ایپ انسٹال نہ ہو۔

<div class="caution" role="note"><p>یہ مفت سرور اجنبی لوگ چلاتے ہیں اور دیکھتے ہیں کہ آپ کون سی ویب سائٹس کھولتے ہیں۔ ان کے ذریعے پاس ورڈ نہ لکھیں اور بینک نہ کھولیں۔</p></div>

مزید تفصیل: [کمپیوٹر کے بغیر iPhone پر مفت VPN](iphone-without-computer.ur.md#اگر-hiddify-آپ-کے-app-store-میں-نہیں-ہے)۔

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">کام نہیں کیا؟</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">اگلا طریقہ آزمائیں</button>
    <button type="button" class="station iphone-prev" hidden>پچھلا طریقہ</button>
    <a class="iphone-alt-link" href="it-does-not-work.ur.html" hidden>مدد کی ہدایت کھولیں</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="آپ کی اپنی کلید" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>آپ کے لیے بہترین انتخاب</span></p>

## آپ کی اپنی کلید یا سرور

اگر آپ کے پاس پہلے سے کوئی سرور لنک (`vless://`، `vmess://`، `ss://`، `trojan://`، `hysteria2://`، `tuic://`، `anytls://`، `wireguard://`) یا `https://` سبسکرپشن ہے تو اسے سیدھے iPhone پر شامل کریں۔ یہ کمپیوٹر کے بغیر چلتا ہے اور گھر سے باہر بھی کام کرتا رہتا ہے۔

1. پوری سطر، پہلے حرف سے آخری حرف تک، نقل کریں۔
2. [App Store](https://apps.apple.com/app/id6596777532) سے **Hiddify Proxy & VPN** انسٹال کریں (ڈویلپر Holistic Resilience)۔ اگر یہ آپ کے App Store میں نہ ہو تو [Karing](https://apps.apple.com/app/id6472431552) (ڈویلپر Supernova Nebula LLC) انسٹال کریں۔
3. Hiddify میں اوپر دائیں طرف **+** اور **Clipboard** (کلپ بورڈ) پر ٹیپ کریں (پوچھے تو چسپاں کرنے کی اجازت دیں)۔ Karing میں **My Profiles** (میری پروفائلز) یا شامل کرنے کا مینو کھولیں، **Import From Clipboard** پر ٹیپ کریں، خالی ہونے پر **Remark** میں نام لکھیں، اور اوپر دائیں طرف صحیح کے نشان پر ٹیپ کریں۔
4. بڑا کنیکٹ بٹن دبائیں (Karing میں گول ڈھال)۔ جب iPhone VPN کنفیگریشن کے بارے میں پوچھے تو **Allow** پر ٹیپ کریں اور پاس کوڈ درج کریں۔
5. مطلوبہ ویب سائٹ یا ایپ کھولیں۔

**لاگ ان اور پاس ورڈ والا پیڈ پراکسی ہے، یا چاہتے ہیں کہ کمپیوٹر QR کوڈ بنا دے؟** کمپیوٹر کا پروگرام ابھی اردو میں دستیاب نہیں ہے اور انگریزی دکھاتا ہے۔ اس لیے اس کے بٹنوں کے نام یہاں انگریزی میں، اور معنی قوسین میں دیے گئے ہیں۔ کمپیوٹر پر Proxy Workbench کھولیں، **Internet** (انٹرنیٹ) منتخب کریں، **I have my own proxy** (میرے پاس اپنا پراکسی ہے) دبائیں، سطر چسپاں کریں اور **Check and connect** (جانچیں اور کنیکٹ کریں) دبائیں۔ پھر **All ways and settings** (تمام طریقے اور ترتیبات)، **Connect a phone, a TV, a console or a router** (فون، TV، کنسول یا راؤٹر کنیکٹ کریں)، **iPhone اور Apple TV** اور **With my server** (میرے سرور کے ساتھ) دبائیں۔ iPhone کیمرے سے کوڈ اسکین کریں اور صفحے پر عمل کریں۔

اپنا لنک خفیہ رکھیں: جس کے پاس یہ ہوگا وہ آپ کا سرور استعمال کر سکتا ہے۔ ہوسٹنگ کمپنی یا پراکسی بیچنے والا دیکھتا ہے کہ ٹریفک کہاں جاتا ہے۔ ہدایات: [اپنا سرور کنیکٹ کریں](i-have-a-key.ur.md) · [میرے اپنے پراکسی سے کنیکٹ کریں](own-proxy.ur.md) · [اپنا سرور سیٹ اپ کریں](own-server.ur.md)۔

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">کام نہیں کیا؟</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">اگلا طریقہ آزمائیں</button>
    <button type="button" class="station iphone-prev" hidden>پچھلا طریقہ</button>
    <a class="iphone-alt-link" href="it-does-not-work.ur.html" hidden>مدد کی ہدایت کھولیں</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="اسی Wi-Fi میں کمپیوٹر" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>آپ کے لیے بہترین انتخاب</span></p>

## اسی Wi-Fi میں کمپیوٹر کے ذریعے (ایک QR کوڈ)

آپ کو iPhone پر کسی ایپ کی ضرورت نہیں۔ آپ کا کمپیوٹر آن رہتا ہے اور گھر کے Wi-Fi پر اپنا VPN کنکشن Safari اور زیادہ تر ایپس کے ساتھ شیئر کرتا ہے۔ Proxy Workbench ابھی نہیں ہے؟ [اپنے کمپیوٹر کے لیے ڈاؤن لوڈ کریں](https://proxyworkbench.com/download.ur.html)۔

1. کمپیوٹر پر Proxy Workbench کھولیں، **Internet** (انٹرنیٹ) منتخب کریں، **Connect** (کنیکٹ کریں) دبائیں اور **You are connected** (آپ کنیکٹ ہو گئے ہیں) آنے کا انتظار کریں۔
2. **All ways and settings** (تمام طریقے اور ترتیبات)، پھر **Connect a phone, a TV, a console or a router** (فون، TV، کنسول یا راؤٹر کنیکٹ کریں)، **iPhone اور Apple TV** اور **Without apps, over this Wi-Fi** (بغیر ایپس کے، اسی Wi-Fi پر) دبائیں۔ آپ کو QR کوڈ نظر آئے گا۔
3. iPhone کیمرے کو کوڈ کی طرف کریں اور صفحہ کھولیں۔ اس صفحے پر **Copy the address** (پتہ نقل کریں) پر ٹیپ کریں۔
4. iPhone پر **Settings → Wi-Fi** کھولیں اور اپنے نیٹ ورک کے ساتھ “i” پر ٹیپ کریں۔
5. سب سے نیچے **Configure Proxy** کھولیں، **Automatic** چنیں، **URL** میں پتہ چسپاں کریں اور **Save** پر ٹیپ کریں۔
6. فون کے صفحے پر واپس جائیں اور **Check** (جانچیں) پر ٹیپ کریں۔

**جاننے کی اچھی بات:** کالز، گیمز، ای میل اور کچھ میسنجرز کمپیوٹر سے باہر جاتے ہیں (Telegram کا اسی صفحے پر اپنا بٹن ہے)۔ بیک وقت 8 آلات تک کنیکٹ ہو سکتے ہیں۔ اگر کمپیوٹر بند ہو جائے یا تقریباً ڈیڑھ منٹ تک کنکشن کھو دے تو iPhone خاموشی سے براہ راست انٹرنیٹ پر واپس آ جاتا ہے۔ **کام ختم ہونے پر Configure Proxy کو واپس Off کر دیں** تاکہ کمپیوٹر بند ہونے پر ویب سائٹس رک نہ جائیں۔

<div class="caution" role="note"><p>اگر کمپیوٹر مفت سرور استعمال کرتا ہے تو وہ اجنبی لوگ چلاتے ہیں اور دیکھتے ہیں کہ آپ کون سی ویب سائٹس کھولتے ہیں۔ ان کے ذریعے پاس ورڈ نہ لکھیں اور بینک نہ کھولیں۔</p></div>

مزید تفصیل: [iPhone کنیکٹ کریں: تین طریقے](phone-iphone.ur.md#2-ایپس-کے-بغیر-اس-wi-fi-کے-ذریعے)۔

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">کام نہیں کیا؟</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">اگلا طریقہ آزمائیں</button>
    <button type="button" class="station iphone-prev" hidden>پچھلا طریقہ</button>
    <a class="iphone-alt-link" href="it-does-not-work.ur.html" hidden>مدد کی ہدایت کھولیں</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="ہوم گیٹ وے" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>آپ کے لیے بہترین انتخاب</span></p>

## ہوم گیٹ وے (تمام ایپس، iPhone پر کوئی ایپ نہیں)

یہ اس Linux کمپیوٹر کے لیے ہے جو گھر میں آن رہتا ہے اور Ethernet کیبل کے ذریعے راؤٹر سے جڑا ہو (NAS، Raspberry Pi یا Docker والا منی کمپیوٹر؛ [شرائط](home-gateway.ur.md#کیا-یہ-میرے-لیے-موزوں-ہے) دیکھیں)۔ Linux کمپیوٹر پر Wi-Fi کام نہیں کرتا، اور Windows اور Mac پر Docker کسی کنٹینر کو آپ کے گھر کے نیٹ ورک میں الگ پتہ نہیں دے سکتا۔ iPhone پر کچھ انسٹال نہیں ہوتا، اور گھر کے Wi-Fi پر ہونے کے دوران ہر ایپ کا IPv4 ٹریفک گیٹ وے سے گزرتا ہے (راؤٹر میں IPv6 بند کر دیں تاکہ ٹریفک اس سے باہر نہ جائے)۔

1. اپنی Linux مشین کے کسی فولڈر میں [compose.gateway.yml](../../compose.gateway.yml) ڈاؤن لوڈ کریں۔
2. اس کے ساتھ `ip route` سے ملی اقدار کے ساتھ `.env` فائل بنائیں (اقدار کو سنگل کوٹس میں لکھیں):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   اپنی کلید یا سبسکرپشن ہے؟ اسے `PW_VPN_KEY='...'` میں لکھیں اور `PW_VPN_STRANGERS` ہٹا دیں۔
3. کنٹینر شروع کریں: `docker compose -f compose.gateway.yml up -d`۔
4. جب تک `docker compose -f compose.gateway.yml ps` میں `healthy` نہ آئے، انتظار کریں۔
5. اپنے iPhone کے لیے درست نمبر پرنٹ کریں:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   اگر آپ کا راؤٹر IPv6 دیتا ہے تو پہلے راؤٹر سیٹنگز میں IPv6 بند کریں، ورنہ ٹریفک کا کچھ حصہ VPN سے باہر جائے گا۔

6. iPhone پر **Settings → Wi-Fi** کھولیں اور اپنے گھر کے نیٹ ورک کے ساتھ “i” پر ٹیپ کریں۔ **Configure IP** کھولیں، **Manual** چنیں، اوپر کے آؤٹ پٹ سے **IP Address**، **Subnet Mask** اور **Router** درج کریں، اور **Save** پر ٹیپ کریں۔ پھر **Configure DNS** کھولیں، **Manual** چنیں، پرانی DNS اندراجات ہٹائیں، آؤٹ پٹ سے **DNS** پتہ شامل کریں اور **Save** پر ٹیپ کریں۔

جب آپ گھر سے نکلیں یا عام انٹرنیٹ واپس چاہیں تو **Configure IP** اور **Configure DNS** کو واپس **Automatic** پر کر دیں۔ اگر کوئی VPN سرور جواب نہ دے تو IPv4 ٹریفک براہ راست جانے کے بجائے رک جاتا ہے (راؤٹر میں IPv6 بند ہونے پر کچھ بھی براہ راست نہیں جاتا)۔

<div class="caution" role="note"><p><code>PW_VPN_STRANGERS='yes'</code> کے ساتھ، سرور اجنبی لوگ چلاتے ہیں اور دیکھتے ہیں کہ آپ کون سی ویب سائٹس کھولتے ہیں (جب تک پتہ چھپانے کا فیچر آن نہ ہو، ہماری فہرست کے بینک، ادائیگی کی سروسز، سیلر اکاؤنٹس اور سرکاری سروسز براہ راست جاتی ہیں)۔ مفت سروروں کے ذریعے پاس ورڈ نہ لکھیں اور بینک نہ کھولیں۔</p></div>

مزید تفصیل: [پورے گھر کے لیے VPN: کنسول، TV، iPhone](home-gateway.ur.md)۔

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">کام نہیں کیا؟</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">اگلا طریقہ آزمائیں</button>
    <button type="button" class="station iphone-prev" hidden>پچھلا طریقہ</button>
    <a class="iphone-alt-link" href="it-does-not-work.ur.html" hidden>مدد کی ہدایت کھولیں</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## خود آن ہو جائے

آپ Apple کی **Shortcuts** ایپ اور **Karing** کے ذریعے اپنے iPhone کو کسی منتخب ایپ کے کھلنے پر VPN خودکار طور پر شروع کرنے دے سکتے ہیں۔ پہلے ایک بار Karing میں دستی طور پر کنیکٹ کریں تاکہ iOS VPN کنفیگریشن محفوظ کر لے۔

1. اپنے iPhone پر **Shortcuts** ایپ کھولیں اور نیچے **Automation** ٹیب پر جائیں۔
2. نئی آٹومیشن بنانے کے لیے **+** پر ٹیپ کریں، پھر **App** منتخب کریں۔
3. مطلوبہ ایپ چنیں، **Is Opened** پر نشان رہنے دیں، **Run Immediately** چنیں اور **Next** پر ٹیپ کریں۔
4. **New Blank Automation** پر ٹیپ کریں، **Karing** تلاش کریں، اس کا VPN سوئچ ایکشن شامل کریں اور **ON** سوئچ آن کریں۔
5. **Done** پر ٹیپ کریں۔ اب اس ایپ کو کھولنے پر Karing کنیکٹ کرنے کی کوشش کرے گا۔ ایپ چھوڑنے پر VPN بند کرنے کے لیے **Is Closed** اور سوئچ آف کے ساتھ دوسری آٹومیشن بنائیں۔

**ہر وقت کنیکٹ رکھیں (Connect On Demand):** Karing iOS کے **Connect On Demand** کو بھی سپورٹ کرتا ہے۔ **Settings → VPN** کھولیں، **Karing** کے ساتھ “i” پر ٹیپ کریں اور **Connect On Demand** آن کریں (یا Karing کے اندر **Always keep connected**)۔

**Hiddify کے بارے میں:** Hiddify کسی ایپ کے کھلنے پر VPN شروع کرنے کا iOS Shortcuts ایکشن فراہم نہیں کرتا، کیونکہ اس کا iOS ٹنل ایپ کے اندر سے شروع ہوتا ہے (اس کی ترتیبات میں صرف کنکشن منقطع ہونے کے بعد دوبارہ جوڑنے کے لیے **Always-on VPN** ہے)۔ اگر آپ کسی خاص ایپ کے کھلنے پر VPN شروع کرنا چاہتے ہیں تو **Karing** استعمال کریں۔ یاد رکھیں کہ کچھ iOS ورژنز پر Karing کا Shortcuts ٹوگل صورتحال اپ ڈیٹ کرنے میں ناکام ہو سکتا ہے: ایسا ہو تو Karing کے اندر ڈھال آن کریں۔

</section>

iPhone کی مزید ہدایات: [تمام پانچ مفت ایپس](iphone-apps.ur.md) · [پرانا iPhone (iOS 12–14)](iphone-old.ur.md) · [Wi-Fi یا ایپ کے لحاظ سے خودکار آغاز](iphone-auto-vpn.ur.md) · [ایک ایپ کے لیے VPN سے استثنیٰ](iphone-exclude-app.ur.md) · [iOS اپ ڈیٹ کے بعد خرابی](iphone-after-update.ur.md) · [انکرپٹڈ DNS اور Wi-Fi پراکسی](iphone-dns-proxy.ur.md)۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا پروجیکٹ کو [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر لکھیں۔
