---
layout: guide
lang: ar
title: "جهاز iPhone الخاص بك: طريقة واحدة تناسبك"
description: "أجب عن ثلاثة أسئلة قصيرة على الأكثر واحصل على طريقة واحدة واضحة لفتح المواقع المحجوبة على iPhone أو iPad، مع كل خطوة."
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# جهاز iPhone الخاص بك: طريقة واحدة تناسبك

[English](iphone.md)

ليس لدينا تطبيق في App Store. ثبّت تطبيق sing-box المجاني وأضف ملفنا، أو استخدم VPN المدمج. يدير الخوادم العامة أشخاص آخرون ولا نتحمل مسؤوليتها.

[sing-box · ملف إعداد بخيارات إضافية](iphone-auto-switch.ar.md) · [من دون تطبيقات أو App Store](iphone-built-in-vpn.ar.md) · [إضافة Proxy Workbench إلى الشاشة الرئيسية](iphone-home-screen.ar.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>عن الخوادم المجانية:</strong> يديرها غرباء ويرون المواقع التي تفتحها. لا تفتح مصرفك ولا تكتب كلمات المرور عبر الخوادم المجانية.</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="السؤال {done} من {total}" data-done-label="طريقتك جاهزة" data-next-tpl="جرّب {way}" data-announce-tpl="الطريقة المقترحة: {way}" data-reset-announce="تم مسح الإجابات. ابدأ من السؤال الأول." markdown="1">
<section class="iphone-picker plate" aria-label="اختر طريقة لـ iPhone" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">السؤال 1 من 2</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>ابدأ من جديد</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>هل لديك كمبيوتر بجانبك؟</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">نعم</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">لا</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>هل لديك مفتاح أو خادم خاص بك؟</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">نعم</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">لا</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">لا أعرف ما هو ذلك</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>ماذا تريد أن تفتح؟</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">المواقع في المتصفح</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">جميع التطبيقات</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">اضغط إجابة أعلاه لترى الخطوة التالية.</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="Hiddify مع قائمتنا" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>الأنسب لك</span></p>

## Hiddify مع قائمتنا بضغطة واحدة

تعمل هذه الطريقة لجميع التطبيقات على iPhone أو iPad من دون الحاجة إلى كمبيوتر. تثبّت تطبيقًا مجانيًا واحدًا من App Store وتضيف قائمة خوادمنا المفتوحة (تُفحص كل 3 ساعات).

1. ثبّت تطبيق **Hiddify Proxy & VPN** من [App Store](https://apps.apple.com/app/id6596777532)، للمطور Holistic Resilience. التطبيق مجاني ويحتاج إلى iOS أو iPadOS 15.5 أو أحدث.
2. افتح Hiddify. عند التشغيل الأول، اختر البلد الذي أنت فيه الآن ضمن **المنطقة** (Region)، أو **أخرى** (Other) إذا لم يكن موجودًا، ثم اضغط **ابدأ** (Start).
3. على iPhone، اضغط الزر أدناه لإضافة قائمة خوادمنا الكاملة بضغطة واحدة (أو افتح [صفحة الخوادم](https://proxyworkbench.com/servers.ar.html) واضغط **Hiddify** في صف أي بلد باستثناء بلدك). اسمح بفتح Hiddify.

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">أضف قائمتنا إلى Hiddify</a></p>

4. يسألك Hiddify: **إضافة ملف شخصي؟** (Add profile?). اضغط **موافق** (OK) وانتظر حتى تُضاف القائمة.
5. اضغط الزر الدائري الكبير **انقر للاتصال** (Tap to connect). يختار Hiddify أسرع خادم من تلقاء نفسه.
6. يسألك iPhone عن تكوين VPN: اضغط **السماح**، ثم أدخل رمز الدخول الخاص بـ iPhone. تفعل ذلك مرة واحدة فقط.
7. انتظر حتى يظهر **متصل** (Connected) وافتح الموقع أو التطبيق الذي تحتاجه.

إذا استمر أحد المواقع في عدم الفتح، فقد يكون Hiddify اختار خادمًا في بلدك: اضغط بطاقة الخادم أسفل الزر الكبير واختر خادمًا في بلد آخر.

إذا لم يفعل الرابط ذو الضغطة الواحدة شيئًا، فافتح [صفحة الخوادم](https://proxyworkbench.com/servers.ar.html)، واضغط **نسخ الرابط** (أو اضغط مطولًا وانسخ رابط **مرآة** بجانبه)، ثم في Hiddify اضغط **+** في أعلى اليمين و**الحافظة** (Clipboard). للحصول على قائمة جديدة لاحقًا، اضغط الزر الذي عليه سهمان في بطاقة الملف الشخصي. يصنع أشخاص آخرون تطبيق Hiddify، ولا يتحكم هذا المشروع فيه.

<div class="caution" role="note"><p>يدير غرباء هذه الخوادم المجانية ويرون المواقع التي تفتحها. لا تكتب كلمات المرور ولا تفتح مصرفك عبرها.</p></div>

تفاصيل أكثر: [VPN مجاني على iPhone من دون كمبيوتر](iphone-without-computer.ar.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">لم تنجح؟</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">جرّب الطريقة التالية</button>
    <button type="button" class="station iphone-prev" hidden>الطريقة السابقة</button>
    <a class="iphone-alt-link" href="it-does-not-work.ar.html" hidden>افتح دليل المساعدة</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>الأنسب لك</span></p>

## Karing (التطبيق الثاني عندما لا يعمل Hiddify)

استخدم **Karing** إذا لم يكن Hiddify موجودًا في App Store لديك، أو رفض الاتصال، أو إذا أردت تشغيل الاختصارات التلقائية على iPhone أدناه. تطبيق Karing مجاني (المطور Supernova Nebula LLC، لنظام iOS أو iPadOS 15.0 أو أحدث).

1. ثبّت [Karing](https://apps.apple.com/app/id6472431552) من App Store.
2. افتح [صفحة الخوادم](https://proxyworkbench.com/servers.ar.html) على iPhone واضغط **نسخ الرابط** في صف البلد الذي تريده (تجنّب بلدك). إذا لم يفتح GitHub، فاضغط مطولًا على رابط **مرآة** بجانبه وانسخه بدلًا منه.
3. افتح Karing واضغط **قبول ومتابعة** (Accept & Continue). اختر لغتك واضغط **التالي** (Next) في أعلى اليمين. ضمن **الدولة أو المنطقة** (Country Or Region)، اختر المكان الذي أنت فيه الآن. اضغط **التالي**، ثم **منتهي** (Done) في الشاشة الأخيرة من دون تغيير أي شيء آخر. تُفتح قائمة إضافة القائمة من تلقاء نفسها.
4. اضغط **استيراد من الحافظة** (Import From Clipboard) واسمح باللصق إذا سألك iPhone.
5. في شاشة **إضافة رابط ملف التعريف** (Add Profile Link)، يكون العنوان مكتوبًا بالفعل. إذا كان حقل **ملاحظة** (Remark) فارغًا، فاكتب فيه أي اسم. اضغط علامة الصح في أعلى اليمين، وانتظر ظهور **أُضيف بنجاح** (Added successfully) ثم اضغط **موافق** (Ok).
6. اضغط السهم في أعلى اليسار للعودة إلى الشاشة الرئيسية، ثم اضغط الزر الدائري الذي عليه الدرع الأحمر في الأسفل. عندما يسألك iPhone عن تكوين VPN، اضغط **السماح** وأدخل رمز الدخول.
7. عندما يتحول لون الدرع إلى الأخضر، افتح الموقع أو التطبيق الذي تحتاجه.

لإيقاف VPN، اضغط الدرع نفسه. يحدّث Karing القائمة من تلقاء نفسه كل 12 ساعة. للتحديث يدويًا، افتح **ملفات التعريف الخاصة بي** (My Profiles) واضغط أيقونة السحابة التي عليها سهم. تحقّق من اسم المطور في App Store (Supernova Nebula LLC) كيلا تثبّت تطبيقًا مقلّدًا مدفوعًا.

<div class="caution" role="note"><p>يدير غرباء هذه الخوادم المجانية ويرون المواقع التي تفتحها. لا تكتب كلمات المرور ولا تفتح مصرفك عبرها.</p></div>

تفاصيل أكثر: [VPN مجاني على iPhone من دون كمبيوتر](iphone-without-computer.ar.md#إذا-لم-يكن-hiddify-في-app-store-لديك).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">لم تنجح؟</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">جرّب الطريقة التالية</button>
    <button type="button" class="station iphone-prev" hidden>الطريقة السابقة</button>
    <a class="iphone-alt-link" href="it-does-not-work.ar.html" hidden>افتح دليل المساعدة</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="مفتاحك الخاص" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>الأنسب لك</span></p>

## مفتاحك أو خادمك الخاص

إذا كان لديك بالفعل رابط خادم (`vless://` أو `vmess://` أو `ss://` أو `trojan://` أو `hysteria2://` أو `tuic://` أو `anytls://` أو `wireguard://`) أو اشتراك `https://`، فأضفه مباشرةً على iPhone. يعمل من دون كمبيوتر ويستمر بالعمل عند مغادرة المنزل.

1. انسخ السطر كاملًا من أول حرف إلى آخر حرف.
2. ثبّت **Hiddify Proxy & VPN** من [App Store](https://apps.apple.com/app/id6596777532) (المطور Holistic Resilience). إذا لم يكن موجودًا في App Store لديك، فثبّت [Karing](https://apps.apple.com/app/id6472431552) (المطور Supernova Nebula LLC).
3. في Hiddify، اضغط **+** في أعلى اليمين و**الحافظة** (Clipboard) واسمح باللصق إذا طُلب منك. في Karing، افتح **ملفات التعريف الخاصة بي** (My Profiles) (أو قائمة الإضافة)، واضغط **استيراد من الحافظة** (Import From Clipboard)، واكتب اسمًا في **ملاحظة** (Remark) إن كان فارغًا، واضغط علامة الصح في أعلى اليمين.
4. اضغط زر الاتصال الكبير (في Karing، الدرع الدائري). عندما يسألك iPhone عن تكوين VPN، اضغط **السماح** وأدخل رمز الدخول.
5. افتح الموقع أو التطبيق الذي تحتاجه.

**هل لديك بروكسي مدفوع باسم مستخدم وكلمة مرور، أو تريد أن يجهّز الكمبيوتر رمز QR؟** افتح Proxy Workbench على الكمبيوتر، واختر **Internet** (الإنترنت)، واضغط **I have my own proxy** (لدي بروكسي خاص)، والصق السطر ثم اضغط **Check and connect** (افحص واتصل). بعدها اضغط **All ways and settings** (كل الطرق والإعدادات)، ثم **Connect a phone, a TV, a console or a router** (توصيل هاتف أو تلفاز أو جهاز ألعاب أو موجّه)، ثم **iPhone وApple TV** و**With my server** (مع خادمي). امسح الرمز بكاميرا iPhone واتبع الصفحة.

احتفظ برابطك لنفسك: أي شخص يملكه يستطيع استخدام خادمك. ترى شركة الاستضافة أو بائع البروكسي إلى أين يذهب الاتصال. الإرشادات: [توصيل خادمك الخاص](i-have-a-key.ar.md) · [الاتصال عبر بروكسي خاص](own-proxy.ar.md) · [إعداد خادمك الخاص](own-server.ar.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">لم تنجح؟</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">جرّب الطريقة التالية</button>
    <button type="button" class="station iphone-prev" hidden>الطريقة السابقة</button>
    <a class="iphone-alt-link" href="it-does-not-work.ar.html" hidden>افتح دليل المساعدة</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="الكمبيوتر على Wi-Fi نفسها" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>الأنسب لك</span></p>

## عبر الكمبيوتر على شبكة Wi-Fi نفسها (رمز QR واحد)

لا تحتاج إلى أي تطبيق على iPhone. يبقى كمبيوترك قيد التشغيل ويشارك اتصال VPN مع Safari ومعظم التطبيقات عبر شبكة Wi-Fi المنزلية. ليس لديك Proxy Workbench بعد؟ [نزّله لكمبيوترك](https://proxyworkbench.com/download.ar.html).

1. على الكمبيوتر، افتح Proxy Workbench، واختر **Internet** (الإنترنت)، واضغط **Connect** (اتصال) وانتظر **You are connected** (أنت متصل).
2. اضغط **All ways and settings** (كل الطرق والإعدادات)، ثم **Connect a phone, a TV, a console or a router** (توصيل هاتف أو تلفاز أو جهاز ألعاب أو موجّه)، ثم **iPhone وApple TV** و**Without apps, over this Wi-Fi** (من دون تطبيقات، عبر شبكة Wi-Fi هذه). سيظهر رمز QR.
3. وجّه كاميرا iPhone إلى الرمز وافتح الصفحة. في تلك الصفحة، اضغط **Copy the address** (نسخ العنوان).
4. على iPhone، افتح **الإعدادات ← Wi-Fi** واضغط علامة «i» بجانب شبكتك.
5. في الأسفل تمامًا، افتح **تكوين الخادم الوكيل** (Configure Proxy)، واختر **تلقائي**، والصق العنوان في **عنوان URL** واضغط **حفظ**.
6. عُد إلى صفحة الهاتف واضغط **Check** (فحص).

**معلومة مهمة:** تمر المكالمات والألعاب والبريد وبعض تطبيقات المراسلة خارج الكمبيوتر (ولـ Telegram زر خاص في الصفحة نفسها). يمكن توصيل حتى 8 أجهزة في وقت واحد. إذا انطفأ الكمبيوتر أو فقد اتصاله لنحو دقيقة ونصف، يعود iPhone بصمت إلى الإنترنت المباشر. **عند الانتهاء، أعد تكوين الخادم الوكيل إلى إيقاف** كيلا تتوقف المواقع عندما يكون الكمبيوتر مغلقًا.

<div class="caution" role="note"><p>إذا كان الكمبيوتر يستخدم خوادم مجانية، فإن غرباء يديرونها ويرون المواقع التي تفتحها. لا تكتب كلمات المرور ولا تفتح مصرفك عبرها.</p></div>

تفاصيل أكثر: [توصيل iPhone: ثلاث طرق](phone-iphone.ar.md#2-من-دون-تطبيقات-عبر-شبكة-wi-fi-هذه).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">لم تنجح؟</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">جرّب الطريقة التالية</button>
    <button type="button" class="station iphone-prev" hidden>الطريقة السابقة</button>
    <a class="iphone-alt-link" href="it-does-not-work.ar.html" hidden>افتح دليل المساعدة</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="البوابة المنزلية" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>الأنسب لك</span></p>

## البوابة المنزلية (كل التطبيقات، بلا تطبيق على iPhone)

هذه الطريقة لجهاز كمبيوتر يعمل بنظام Linux ويبقى شغّالًا في المنزل ومتصلًا بالموجّه بكابل Ethernet (مثل NAS أو Raspberry Pi أو كمبيوتر مصغّر مع Docker؛ راجع [المتطلبات](home-gateway.ar.md#هل-تناسبني-هذه-الطريقة)). لا تنفع شبكة Wi-Fi على جهاز Linux، كما أن Docker على Windows وMac لا يستطيع إعطاء الحاوية عنوانًا مستقلًا في شبكتك المنزلية. لا يُثبّت شيء على iPhone، ويمر كل اتصال IPv4 للتطبيقات عبر البوابة أثناء وجودك على Wi-Fi المنزلية (أوقف IPv6 في الموجّه كيلا يمر جزء من الاتصال خارجها).

1. نزّل [compose.gateway.yml](../../compose.gateway.yml) في مجلد على جهاز Linux.
2. أنشئ ملف `.env` بجانبه باستخدام القيم من `ip route` (ضع القيم بين علامتي تنصيص مفردتين):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   هل لديك مفتاح أو اشتراك خاص بك؟ ضعه في `PW_VPN_KEY='...'` واحذف `PW_VPN_STRANGERS`.
3. شغّل الحاوية: `docker compose -f compose.gateway.yml up -d`.
4. انتظر حتى يعرض الأمر `docker compose -f compose.gateway.yml ps` الحالة `healthy`.
5. اطبع الأرقام الدقيقة لجهاز iPhone الخاص بك:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   إذا كان الموجّه يوزّع عناوين IPv6، فأوقف IPv6 في إعدادات الموجّه أولًا، وإلا سيمر جزء من الاتصال خارج VPN.

6. على iPhone، افتح **الإعدادات ← Wi-Fi** واضغط علامة «i» بجانب شبكتك المنزلية. افتح **تكوين IP** (Configure IP)، واختر **يدوي**، وأدخل **عنوان IP** و**قناع الشبكة الفرعية** و**جهاز التوجيه** من الناتج أعلاه، ثم اضغط **حفظ**. بعد ذلك افتح **تكوين DNS** (Configure DNS)، واختر **يدوي**، واحذف إدخالات DNS القديمة، وأضف عنوان **DNS** من الناتج ثم اضغط **حفظ**.

عندما تغادر المنزل أو تريد إعادة الإنترنت العادي، أعد **تكوين IP** و**تكوين DNS** إلى **تلقائي**. إذا لم يستجب أي خادم VPN، يتوقف اتصال IPv4 بدل الخروج مباشرةً (ومع إيقاف IPv6 في الموجّه لا يخرج شيء مباشرةً).

<div class="caution" role="note"><p>عند استخدام <code>PW_VPN_STRANGERS='yes'</code>، يدير غرباء الخوادم ويرون المواقع التي تفتحها (المصارف وخدمات الدفع وحسابات البائعين والخدمات الحكومية في قائمتنا تمر مباشرةً ما لم يكن إخفاء العنوان مفعّلًا). لا تكتب كلمات المرور ولا تفتح مصرفك عبر الخوادم المجانية.</p></div>

تفاصيل أكثر: [VPN للمنزل كله: جهاز ألعاب، تلفاز، iPhone](home-gateway.ar.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">لم تنجح؟</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">جرّب الطريقة التالية</button>
    <button type="button" class="station iphone-prev" hidden>الطريقة السابقة</button>
    <a class="iphone-alt-link" href="it-does-not-work.ar.html" hidden>افتح دليل المساعدة</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## التشغيل التلقائي من نفسه

يمكنك جعل iPhone يشغّل VPN عند فتح تطبيق معيّن باستخدام تطبيق **الاختصارات** (Shortcuts) من Apple وتطبيق **Karing**. اتصل يدويًا داخل Karing مرة واحدة على الأقل أولًا حتى يحفظ iOS تكوين VPN.

1. افتح تطبيق **الاختصارات** على iPhone وانتقل إلى تبويب **التحكم التلقائي** (Automation) في الأسفل.
2. اضغط **+** لإنشاء تحكم تلقائي جديد، ثم اختر **تطبيق** (App).
3. اختر التطبيق الذي تريده، واترك **مفتوح** (Is Opened) محددًا، واختر **التشغيل فورًا** (Run Immediately) ثم اضغط **التالي**.
4. اضغط **تحكم تلقائي فارغ جديد** (New Blank Automation)، وابحث عن **Karing**، وأضف إجراء تبديل VPN واضبط **ON** على التشغيل.
5. اضغط **تم**. الآن سيطلب فتح ذلك التطبيق من Karing الاتصال. لإيقاف VPN عند الخروج من التطبيق، أنشئ تحكمًا تلقائيًا ثانيًا باختيار **مغلق** (Is Closed) مع إيقاف المفتاح نفسه.

**إبقاء الاتصال قائمًا طوال الوقت (الاتصال عند الطلب):** يدعم Karing أيضًا ميزة **الاتصال عند الطلب** (Connect On Demand) في iOS. افتح **الإعدادات ← VPN**، واضغط علامة «i» بجانب **Karing** وفعّل **الاتصال عند الطلب** (أو **Always keep connected** داخل Karing).

**عن Hiddify:** لا يوفّر Hiddify إجراءً في اختصارات iOS لتشغيل VPN عند فتح تطبيق، لأن نفق iOS الخاص به يبدأ من داخل التطبيق نفسه (إعداداته تضم فقط **Always-on VPN** لإعادة الاتصال بعد الانقطاع). إذا أردت تشغيل VPN عند فتح تطبيق محدد، فاستخدم **Karing**. لاحظ أنه في بعض إصدارات iOS قد يفشل مفتاح اختصارات Karing في تحديث الحالة: إذا حدث ذلك، فشغّل الدرع داخل Karing.

</section>

المزيد من إرشادات iPhone: [جميع التطبيقات المجانية الخمسة](iphone-apps.ar.md) · [iPhone قديم (iOS 12 إلى 14)](iphone-old.ar.md) · [التشغيل التلقائي على Wi-Fi أو لكل تطبيق](iphone-auto-vpn.ar.md) · [استثناء تطبيق واحد من VPN](iphone-exclude-app.ar.md) · [توقف بعد تحديث iOS](iphone-after-update.ar.md) · [DNS مشفّر وبروكسي Wi-Fi](iphone-dns-proxy.ar.md).

هل هناك شيء لا يعمل؟ اسأل مساعدًا بالذكاء الاصطناعي أو راسل المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
