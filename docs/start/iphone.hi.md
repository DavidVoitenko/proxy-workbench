---
layout: guide
lang: hi
title: "आपका iPhone: एक सही तरीका"
description: "ज़्यादा से ज़्यादा तीन छोटे सवालों के जवाब दें और iPhone या iPad पर ब्लॉक की गई साइटें खोलने का एक साफ़ तरीका हर चरण के साथ पाएँ।"
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# आपका iPhone: एक सही तरीका

[अंग्रेज़ी](iphone.hi.md)

App Store पर हमारा अपना ऐप नहीं है। मुफ़्त sing-box ऐप में हमारी प्रोफ़ाइल जोड़ें या डिवाइस का अपना VPN इस्तेमाल करें। दूसरों के सर्वरों की ज़िम्मेदारी हमारी नहीं है।

[sing-box · अतिरिक्त सेटिंग वाली प्रोफ़ाइल](iphone-auto-switch.hi.md) · [ऐप और App Store के बिना](iphone-built-in-vpn.hi.md) · [Proxy Workbench को होम स्क्रीन पर रखें](iphone-home-screen.hi.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>मुफ़्त सर्वरों के बारे में:</strong> इन्हें अनजान लोग चलाते हैं और वे देख सकते हैं कि आप कौन-सी साइटें खोलते हैं। मुफ़्त सर्वरों के ज़रिए अपना बैंक न खोलें और पासवर्ड न डालें।</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="सवाल {done} / {total}" data-done-label="आपका तरीका तैयार है" data-next-tpl="{way} आज़माएँ" data-announce-tpl="सुझाया गया तरीका: {way}" data-reset-announce="जवाब मिट गए। पहले सवाल से शुरू करें।" markdown="1">
<section class="iphone-picker plate" aria-label="अपने iPhone के लिए तरीका चुनें" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">सवाल 1 / 2</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>फिर से शुरू करें</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>क्या आपके पास कंप्यूटर है?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">हाँ</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">नहीं</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>क्या आपके पास अपनी कुंजी या सर्वर है?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">हाँ</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">नहीं</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">मुझे नहीं पता यह क्या है</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>आप क्या खोलना चाहते हैं?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">ब्राउज़र में साइटें</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">सभी ऐप</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">अगला चरण देखने के लिए ऊपर किसी जवाब पर टैप करें।</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="हमारी सूची वाला Hiddify" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>आपके लिए सबसे सही</span></p>

## एक टैप में हमारी सूची वाला Hiddify

यह आपके iPhone या iPad के सभी ऐप्स के लिए काम करता है और कंप्यूटर की ज़रूरत नहीं है। बस App Store से एक मुफ़्त ऐप इंस्टॉल करें और हमारी खुली सर्वर सूची जोड़ें (हर 3 घंटे में जाँची जाती है)।

1. [App Store](https://apps.apple.com/app/id6596777532) से **Hiddify Proxy & VPN** इंस्टॉल करें, डेवलपर Holistic Resilience। यह मुफ़्त है और इसके लिए iOS या iPadOS 15.5 या नया वर्शन चाहिए।
2. Hiddify खोलें। पहली बार खोलने पर **क्षेत्र** (Region) के नीचे वह देश चुनें जहाँ आप अभी हैं, या अगर वह न मिले तो **अन्य** (Other) चुनें, और **शुरू करें** (Start) पर टैप करें।
3. iPhone पर हमारी पूरी सर्वर सूची जोड़ने के लिए नीचे दिए बटन पर टैप करें (या [सर्वर पेज](https://proxyworkbench.com/servers.hi.html) खोलें और अपने देश को छोड़कर किसी भी देश की पंक्ति में **Hiddify** पर टैप करें)। Hiddify को खुलने की अनुमति दें।

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">हमारी सूची Hiddify में जोड़ें</a></p>

4. Hiddify पूछेगा **Add profile?** (प्रोफ़ाइल जोड़ें?)। **OK** (ठीक है) पर टैप करें और सूची जुड़ने तक इंतज़ार करें।
5. बड़े गोल **Tap to connect** (कनेक्ट करने के लिए टैप करें) बटन पर टैप करें। Hiddify अपने आप सबसे तेज़ सर्वर चुन लेगा।
6. iPhone VPN कॉन्फ़िगरेशन के बारे में पूछेगा: **Allow** (अनुमति दें) पर टैप करें, फिर अपना iPhone पासकोड डालें। यह सिर्फ़ एक बार करना होता है।
7. **Connected** (कनेक्ट हो गया) दिखने का इंतज़ार करें और अपनी साइट या ऐप खोलें।

अगर साइट फिर भी न खुले, तो हो सकता है Hiddify ने आपके ही देश का सर्वर चुन लिया हो: बड़े बटन के नीचे सर्वर कार्ड पर टैप करें और किसी दूसरे देश का सर्वर चुनें।

अगर एक टैप वाला लिंक काम न करे, तो [सर्वर पेज](https://proxyworkbench.com/servers.hi.html) खोलें, **Copy link** (लिंक कॉपी करें) पर टैप करें (या पास वाले **mirror** (मिरर) लिंक को दबाए रखकर कॉपी करें), फिर Hiddify में ऊपर दाईं ओर **+** और **Clipboard** (क्लिपबोर्ड) पर टैप करें। बाद में नई सूची लेने के लिए प्रोफ़ाइल कार्ड पर दो तीरों वाले बटन पर टैप करें। Hiddify दूसरे लोग बनाते हैं और यह प्रोजेक्ट उस पर नियंत्रण नहीं रखता।

<div class="caution" role="note"><p>ये मुफ़्त सर्वर अनजान लोग चलाते हैं और वे देख सकते हैं कि आप कौन-सी साइटें खोलते हैं। इनके ज़रिए पासवर्ड न डालें और अपना बैंक न खोलें।</p></div>

ज़्यादा जानकारी: [बिना कंप्यूटर के iPhone पर मुफ़्त VPN](iphone-without-computer.hi.md)।

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">काम नहीं कर रहा?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">अगला तरीका आज़माएँ</button>
    <button type="button" class="station iphone-prev" hidden>पिछला तरीका</button>
    <a class="iphone-alt-link" href="it-does-not-work.hi.html" hidden>मदद गाइड खोलें</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>आपके लिए सबसे सही</span></p>

## Karing (दूसरा ऐप, जब Hiddify काम न करे)

अगर Hiddify आपके App Store में नहीं है, कनेक्ट नहीं हो रहा है, या आप नीचे दिया गया iPhone Shortcuts ऑटोमेशन चाहते हैं, तो **Karing** इस्तेमाल करें। Karing मुफ़्त है (डेवलपर Supernova Nebula LLC, iOS या iPadOS 15.0 या नया वर्शन)।

1. App Store से [Karing](https://apps.apple.com/app/id6472431552) इंस्टॉल करें।
2. iPhone पर [सर्वर पेज](https://proxyworkbench.com/servers.hi.html) खोलें और अपनी पसंद के देश की पंक्ति में **Copy link** (लिंक कॉपी करें) पर टैप करें (अपना देश न चुनें)। अगर GitHub न खुले, तो पास वाले **mirror** (मिरर) लिंक को दबाए रखकर कॉपी करें।
3. Karing खोलें और **Accept & Continue** (स्वीकार करें और जारी रखें) पर टैप करें। अपनी भाषा चुनें और ऊपर दाईं ओर **Next** (अगला) पर टैप करें। **Country Or Region** (देश या क्षेत्र) के नीचे वह जगह चुनें जहाँ आप अभी हैं। फिर और कुछ बदले बिना **Next** और आखिरी स्क्रीन पर **Done** (हो गया) पर टैप करें। सूची जोड़ने का मेन्यू अपने आप खुल जाएगा।
4. **Import From Clipboard** (क्लिपबोर्ड से आयात करें) पर टैप करें और अगर iPhone पूछे तो पेस्ट करने की अनुमति दें।
5. **Add Profile Link** (प्रोफ़ाइल लिंक जोड़ें) स्क्रीन पर पता पहले से भरा होता है। अगर **Remark** (टिप्पणी) खाली हो, तो वहाँ कोई भी नाम लिख दें। ऊपर दाईं ओर सही के निशान पर टैप करें, **Added successfully** (सफलतापूर्वक जोड़ा गया) दिखने तक इंतज़ार करें और **Ok** (ठीक है) पर टैप करें।
6. मुख्य स्क्रीन पर लौटने के लिए ऊपर बाईं ओर के तीर पर टैप करें, फिर नीचे लाल ढाल वाले गोल बटन पर टैप करें। जब iPhone VPN कॉन्फ़िगरेशन के बारे में पूछे, तो **Allow** (अनुमति दें) पर टैप करें और अपना पासकोड डालें।
7. ढाल हरी होने पर वह साइट या ऐप खोलें जिसकी आपको ज़रूरत है।

VPN बंद करने के लिए उसी ढाल पर टैप करें। Karing हर 12 घंटे में सूची को अपने आप अपडेट करता है। खुद से अपडेट करने के लिए **My Profiles** (मेरी प्रोफ़ाइल) खोलें और तीर वाले बादल पर टैप करें। App Store में डेवलपर का नाम (Supernova Nebula LLC) ज़रूर जाँच लें ताकि कोई नक़ली पेड ऐप इंस्टॉल न हो जाए।

<div class="caution" role="note"><p>ये मुफ़्त सर्वर अनजान लोग चलाते हैं और वे देख सकते हैं कि आप कौन-सी साइटें खोलते हैं। इनके ज़रिए पासवर्ड न डालें और अपना बैंक न खोलें।</p></div>

ज़्यादा जानकारी: [बिना कंप्यूटर के iPhone पर मुफ़्त VPN](iphone-without-computer.hi.md)।

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">काम नहीं कर रहा?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">अगला तरीका आज़माएँ</button>
    <button type="button" class="station iphone-prev" hidden>पिछला तरीका</button>
    <a class="iphone-alt-link" href="it-does-not-work.hi.html" hidden>मदद गाइड खोलें</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="आपकी अपनी कुंजी" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>आपके लिए सबसे सही</span></p>

## आपकी अपनी कुंजी या सर्वर

अगर आपके पास पहले से सर्वर लिंक (`vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`) या `https://` सब्सक्रिप्शन है, तो उसे सीधे iPhone पर जोड़ें। यह बिना कंप्यूटर के काम करता है और घर से बाहर निकलने पर भी चलता रहता है।

1. पूरी लाइन पहले अक्षर से आखिरी अक्षर तक कॉपी करें।
2. [App Store](https://apps.apple.com/app/id6596777532) से **Hiddify Proxy & VPN** (डेवलपर Holistic Resilience) इंस्टॉल करें। अगर यह आपके App Store में नहीं है, तो [Karing](https://apps.apple.com/app/id6472431552) (डेवलपर Supernova Nebula LLC) इंस्टॉल करें।
3. Hiddify में ऊपर दाईं ओर **+** और **Clipboard** (क्लिपबोर्ड) पर टैप करें (पूछने पर पेस्ट करने की अनुमति दें)। Karing में **My Profiles** (मेरी प्रोफ़ाइल) या जोड़ने का मेन्यू खोलें, **Import From Clipboard** (क्लिपबोर्ड से आयात करें) पर टैप करें, **Remark** (टिप्पणी) खाली हो तो नाम लिखें, और ऊपर दाईं ओर सही के निशान पर टैप करें।
4. बड़े कनेक्ट बटन (Karing में गोल ढाल) पर टैप करें। जब iPhone VPN कॉन्फ़िगरेशन के बारे में पूछे, तो **Allow** (अनुमति दें) पर टैप करें और अपना पासकोड डालें।
5. अपनी ज़रूरत की साइट या ऐप खोलें।

**क्या आपके पास लॉगिन और पासवर्ड वाला पेड प्रॉक्सी है, या आप चाहते हैं कि कंप्यूटर QR कोड बनाए?** कंप्यूटर पर Proxy Workbench खोलें, **Internet** (इंटरनेट) चुनें, **I have my own proxy** (मेरे पास अपना प्रॉक्सी है) दबाएँ, लाइन पेस्ट करें और **Check and connect** (जाँचें और कनेक्ट करें) दबाएँ। फिर **All ways and settings** (सभी तरीके और सेटिंग), **Connect a phone, a TV, a console or a router** (फ़ोन, टीवी, कंसोल या राउटर कनेक्ट करें), **iPhone और Apple TV** और **With my server** (मेरे सर्वर के साथ) दबाएँ। अपने iPhone कैमरे से कोड स्कैन करें और पेज के अनुसार चलें।

अपना लिंक निजी रखें: जिसके पास यह होगा वह आपका सर्वर इस्तेमाल कर सकेगा। होस्टिंग कंपनी या प्रॉक्सी बेचने वाला देखता है कि ट्रैफ़िक कहाँ जा रहा है। गाइड: [अपना सर्वर कनेक्ट करें](i-have-a-key.hi.md) · [मेरे अपने प्रॉक्सी से कनेक्ट करें](own-proxy.hi.md) · [अपना सर्वर सेट अप करें](own-server.hi.md)।

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">काम नहीं कर रहा?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">अगला तरीका आज़माएँ</button>
    <button type="button" class="station iphone-prev" hidden>पिछला तरीका</button>
    <a class="iphone-alt-link" href="it-does-not-work.hi.html" hidden>मदद गाइड खोलें</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="उसी Wi-Fi पर कंप्यूटर" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>आपके लिए सबसे सही</span></p>

## उसी Wi-Fi पर कंप्यूटर के ज़रिए (एक QR कोड)

आपको iPhone पर कोई ऐप नहीं चाहिए। आपका कंप्यूटर चालू रहता है और अपने घर के Wi-Fi पर अपना VPN कनेक्शन Safari और ज़्यादातर ऐप्स के साथ साझा करता है। अभी Proxy Workbench नहीं है? [इसे अपने कंप्यूटर के लिए डाउनलोड करें](https://proxyworkbench.com/download.hi.html)।

1. कंप्यूटर पर Proxy Workbench खोलें, **Internet** (इंटरनेट) चुनें, **Connect** (कनेक्ट करें) दबाएँ और **You are connected** (आप कनेक्ट हैं) दिखने का इंतज़ार करें।
2. **All ways and settings** (सभी तरीके और सेटिंग), फिर **Connect a phone, a TV, a console or a router** (फ़ोन, टीवी, कंसोल या राउटर कनेक्ट करें), **iPhone और Apple TV** और **Without apps, over this Wi-Fi** (बिना ऐप, इस Wi-Fi पर) दबाएँ। आपको एक QR कोड दिखेगा।
3. iPhone कैमरे से कोड स्कैन करें और पेज खोलें। उस पेज पर **Copy the address** (पता कॉपी करें) पर टैप करें।
4. iPhone पर **Settings → Wi-Fi** (सेटिंग्स → Wi-Fi) खोलें और अपने नेटवर्क के पास वाले “i” पर टैप करें।
5. सबसे नीचे **Configure Proxy** (प्रॉक्सी कॉन्फ़िगर करें) खोलें, **Automatic** (स्वचालित) चुनें, **URL** में पता पेस्ट करें और **Save** (सहेजें) पर टैप करें।
6. फ़ोन के पेज पर लौटें और **Check** (जाँचें) पर टैप करें।

**जानने लायक बातें:** कॉल, गेम, मेल और कुछ मैसेंजर कंप्यूटर को छोड़कर सीधे जाते हैं (उसी पेज पर Telegram के लिए अपना अलग बटन है)। एक साथ 8 डिवाइस तक जुड़ सकते हैं। अगर कंप्यूटर बंद हो जाए या लगभग डेढ़ मिनट के लिए उसका कनेक्शन चला जाए, तो iPhone चुपचाप सीधे इंटरनेट पर लौट आता है। **काम खत्म होने पर Configure Proxy को वापस Off (बंद) कर दें** ताकि कंप्यूटर बंद रहने पर साइटें अटकें नहीं।

<div class="caution" role="note"><p>अगर कंप्यूटर मुफ़्त सर्वर इस्तेमाल करता है, तो उन्हें अनजान लोग चलाते हैं और वे देख सकते हैं कि आप कौन-सी साइटें खोलते हैं। इनके ज़रिए पासवर्ड न डालें और अपना बैंक न खोलें।</p></div>

ज़्यादा जानकारी: [iPhone कनेक्ट करें: तीन तरीके](phone-iphone.hi.md)।

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">काम नहीं कर रहा?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">अगला तरीका आज़माएँ</button>
    <button type="button" class="station iphone-prev" hidden>पिछला तरीका</button>
    <a class="iphone-alt-link" href="it-does-not-work.hi.html" hidden>मदद गाइड खोलें</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="होम गेटवे" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>आपके लिए सबसे सही</span></p>

## होम गेटवे (सभी ऐप, iPhone पर कोई ऐप नहीं)

यह उस Linux कंप्यूटर के लिए है जो घर पर चालू रहता है और ईथरनेट केबल से राउटर से जुड़ा होता है (NAS, Raspberry Pi या Docker वाला मिनी कंप्यूटर; [ज़रूरतें देखें](home-gateway.hi.md))। Linux कंप्यूटर पर Wi-Fi काम नहीं करता, और Windows तथा Mac पर Docker किसी कंटेनर को आपके होम नेटवर्क में उसका अपना पता नहीं दे सकता। iPhone पर कुछ भी इंस्टॉल नहीं करना पड़ता, और जब आप घर के Wi-Fi पर होते हैं तो हर ऐप का IPv4 ट्रैफ़िक गेटवे से होकर जाता है (अपने राउटर में IPv6 बंद कर दें ताकि ट्रैफ़िक बाहर से न निकले)।

1. अपनी Linux मशीन के एक फ़ोल्डर में [compose.gateway.yml](../../compose.gateway.yml) डाउनलोड करें।
2. उसके बगल में `ip route` से मिले मानों के साथ `.env` फ़ाइल बनाएँ (मान सिंगल कोट्स में रखें):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   क्या आपके पास अपनी कुंजी या सब्सक्रिप्शन है? उसे `PW_VPN_KEY='...'` में रखें और `PW_VPN_STRANGERS` हटा दें।
3. कंटेनर शुरू करें: `docker compose -f compose.gateway.yml up -d`।
4. इंतज़ार करें जब तक `docker compose -f compose.gateway.yml ps` में `healthy` न दिख जाए।
5. अपने iPhone के लिए सटीक नंबर प्रिंट करें:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   अगर आपका राउटर IPv6 देता है, तो पहले राउटर सेटिंग में IPv6 बंद कर दें, वरना कुछ ट्रैफ़िक VPN के बाहर से जाएगा।

6. iPhone पर **Settings → Wi-Fi** (सेटिंग्स → Wi-Fi) खोलें और अपने होम नेटवर्क के पास वाले “i” पर टैप करें। **Configure IP** (IP कॉन्फ़िगर करें) खोलें, **Manual** (मैन्युअल) चुनें, ऊपर के आउटपुट से **IP Address**, **Subnet Mask** और **Router** भरें, और **Save** (सहेजें) पर टैप करें। फिर **Configure DNS** (DNS कॉन्फ़िगर करें) खोलें, **Manual** (मैन्युअल) चुनें, पुराने DNS पते हटाएँ, आउटपुट से **DNS** पता जोड़ें और **Save** (सहेजें) पर टैप करें।

जब आप घर से बाहर जाएँ या सामान्य इंटरनेट वापस चाहें, तो **Configure IP** और **Configure DNS** को वापस **Automatic** (स्वचालित) कर दें। अगर कोई VPN सर्वर जवाब न दे, तो IPv4 ट्रैफ़िक सीधे बाहर जाने के बजाय रुक जाता है (राउटर में IPv6 बंद होने पर कुछ भी सीधे बाहर नहीं जाता)।

<div class="caution" role="note"><p><code>PW_VPN_STRANGERS='yes'</code> होने पर, अनजान लोग सर्वर चलाते हैं और वे देख सकते हैं कि आप कौन-सी साइटें खोलते हैं (जब तक पता छिपाना चालू न हो, हमारी सूची के बैंक, पेमेंट सेवाएँ, सेलर अकाउंट और सरकारी सेवाएँ सीधे जाती हैं)। मुफ़्त सर्वरों के ज़रिए पासवर्ड न डालें और अपना बैंक न खोलें।</p></div>

ज़्यादा जानकारी: [पूरे घर के लिए VPN: कंसोल, टीवी, iPhone](home-gateway.hi.md)।

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">काम नहीं कर रहा?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">अगला तरीका आज़माएँ</button>
    <button type="button" class="station iphone-prev" hidden>पिछला तरीका</button>
    <a class="iphone-alt-link" href="it-does-not-work.hi.html" hidden>मदद गाइड खोलें</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## अपने आप चालू हो जाए

आप Apple के **Shortcuts** (शॉर्टकट्स) ऐप और **Karing** की मदद से ऐसा कर सकते हैं कि चुना हुआ ऐप खोलने पर आपका iPhone अपने आप VPN चालू कर दे। पहले Karing के अंदर कम से कम एक बार हाथ से कनेक्ट करें ताकि iOS VPN कॉन्फ़िगरेशन सहेज ले।

1. अपने iPhone पर **Shortcuts** (शॉर्टकट्स) ऐप खोलें और नीचे **Automation** (ऑटोमेशन) टैब पर जाएँ।
2. नया ऑटोमेशन बनाने के लिए **+** पर टैप करें, फिर **App** चुनें।
3. अपनी पसंद का ऐप चुनें, **Is Opened** (खोला जाता है) पर निशान रहने दें, **Run Immediately** (तुरंत चलाएँ) चुनें और **Next** (अगला) पर टैप करें।
4. **New Blank Automation** (नया खाली ऑटोमेशन) पर टैप करें, **Karing** खोजें, उसका VPN स्विच एक्शन जोड़ें और **ON** स्विच चालू कर दें।
5. **Done** (हो गया) पर टैप करें। अब उस ऐप को खोलने पर Karing कनेक्ट करने के लिए कहेगा। ऐप बंद करते समय VPN बंद करने के लिए, **Is Closed** (बंद होता है) और स्विच को बंद रखकर दूसरा ऑटोमेशन बनाएँ।

**हमेशा कनेक्ट रखें (Connect On Demand):** Karing iOS के **Connect On Demand** को भी सपोर्ट करता है। **Settings → VPN** खोलें, **Karing** के पास वाले “i” पर टैप करें और **Connect On Demand** चालू करें (या Karing के अंदर **Always keep connected**)।

**Hiddify के बारे में:** Hiddify में ऐप खुलने पर VPN शुरू करने वाला कोई iOS Shortcuts एक्शन नहीं है, क्योंकि इसका iOS टनल ऐप के अंदर से शुरू होता है (इसकी सेटिंग्स में सिर्फ़ कनेक्शन टूटने पर फिर जुड़ने के लिए **Always-on VPN** होता है)। अगर आप किसी खास ऐप के खुलने पर VPN चालू करना चाहते हैं, तो **Karing** इस्तेमाल करें। ध्यान दें कि कुछ iOS वर्शन पर Karing का Shortcuts टॉगल स्थिति अपडेट करने में असफल हो सकता है: ऐसा होने पर Karing के अंदर ढाल को चालू करें।

</section>

और iPhone गाइड: [सभी पाँच मुफ़्त ऐप](iphone-apps.hi.md) · [पुराना iPhone (iOS 12–14)](iphone-old.hi.md) · [Wi-Fi या ऐप के हिसाब से अपने आप चालू](iphone-auto-vpn.hi.md) · [एक ऐप के लिए VPN छोड़ें](iphone-exclude-app.hi.md) · [iOS अपडेट के बाद खराब हो गया](iphone-after-update.hi.md) · [एन्क्रिप्टेड DNS और Wi-Fi प्रॉक्सी](iphone-dns-proxy.hi.md)।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
