---
layout: guide
lang: hi
title: "VPN से Apple TV"
description: "अपने सर्वर के लिए मुफ़्त App Store ऐप से Apple TV (tvOS 17 या नया) पर VPN सेट अप करें, या बिना ऐप इंस्टॉल किए Linux होम गेटवे इस्तेमाल करें।"
entrance: open
order: 20.8
---

# VPN से Apple TV

[अंग्रेज़ी](apple-tv.hi.md)

हमारा अपना ऐप Apple TV पर नहीं चलता। आपके पास दो मुख्य रास्ते हैं: Apple TV (tvOS 17 या नया) पर किसी तीसरे पक्ष का मुफ़्त VPN ऐप इंस्टॉल करें जिसमें आप अपना सर्वर या हमारी खुली सूची जोड़ें, या बिना Apple TV पर कुछ इंस्टॉल किए केबल से जुड़े Linux कंप्यूटर पर हमारा [होम गेटवे](home-gateway.hi.md) चलाएँ।

## 1. Apple TV (tvOS 17 या नया) पर मुफ़्त App Store ऐप

[tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes) के बाद से Apple TV HD और Apple TV 4K नेटिव VPN ऐप सपोर्ट करते हैं। ये क्लाइंट ऐप App Store पर मुफ़्त हैं और इनमें कोई इन-ऐप खरीदारी नहीं है (US स्टोरफ़्रंट में जाँचा गया; ये इस प्रोजेक्ट के बाहर बने हैं और उपलब्धता आपके Apple खाते के देश पर निर्भर करती है):

- **Karing** ([App Store](https://apps.apple.com/app/id6472431552), डेवलपर Supernova Nebula LLC, tvOS 17.0 या नया)।
- **Happ - Proxy Utility for TV** ([App Store](https://apps.apple.com/app/id6748297274), डेवलपर Flyfrog LLC, tvOS 17.6 या नया)।

चरण:

1. Apple TV पर App Store खोलें और **Karing** या **Happ - Proxy Utility for TV** इंस्टॉल करें। डेवलपर का नाम मिला लें ताकि कोई नकली ऐप इंस्टॉल न हो।
2. [अपने खुद के सर्वर](i-have-a-key.hi.md) के लिए लिंक तैयार करें, या [सर्वर पेज](https://proxyworkbench.com/servers.html) से किसी देश की सूची का लिंक कॉपी करें।
3. Apple TV में अपना लिंक जोड़ने के लिए ऐप की इम्पोर्ट स्क्रीन (फ़ोन या वेब पते से) का पालन करें।
4. कनेक्शन शुरू करें और tvOS VPN वाले सवाल को मंज़ूरी दें।

खुली सूची के मुफ़्त सर्वर अनजान लोगों के होते हैं जो देख सकते हैं कि कौन-सी साइटें खोली जाती हैं: उनके ज़रिए संवेदनशील खातों या बैंकिंग में साइन इन न करें ([यह कितना सुरक्षित है?](is-it-safe.hi.md))।

## 2. Linux पर होम गेटवे (Apple TV पर बिना ऐप के)

यह राउटर बदले बिना पुराने सहित किसी भी Apple TV मॉडल पर काम करता है। आपको Docker चलाने वाला एक हमेशा चालू Linux कंप्यूटर चाहिए जो Ethernet केबल से राउटर से जुड़ा हो। पहले जाँचें कि [क्या यह मेरे लिए ठीक रहेगा](home-gateway.hi.md#क्या-यह-मेरे-काम-आएगा)।

1. कंटेनर चालू करें और [पूरे घर के लिए VPN](home-gateway.hi.md#सेटअप) से `steps` कमांड चलाएँ।
2. Apple TV पर **Settings → Network** खोलें और अपना **Wi-Fi** या **Ethernet** कनेक्शन चुनें।
3. **Configure IP** खोलें, **Manual** चुनें और `steps` द्वारा दिखाया गया डिवाइस IP पता, सबनेट मास्क और राउटर (कंटेनर पता) डालें।
4. **Configure DNS** खोलें, **Manual** चुनें और कंटेनर पता डालें।
5. अपने राउटर की सेटिंग में IPv6 बंद कर दें ताकि ट्रैफ़िक सिर्फ़ IPv4 वाले गेटवे को छोड़कर बाहर न जाए ([IPv6 जाँचें](home-gateway.hi.md#ipv6-जाँचें))।

Apple TV को सामान्य इंटरनेट पर लौटाने के लिए **Configure IP** और **Configure DNS** को वापस **Automatic** पर बदल दें।

## दूसरे तरीके

- **AirPlay पूरी स्क्रीन मिररिंग:** Mac, iPhone या iPad पर VPN चालू करें और पूरी स्क्रीन Apple TV पर मिरर करें ([Apple AirPlay](https://support.apple.com/en-us/102661))। वीडियो प्लेयर के अंदर का AirPlay बटन VPN को छोड़ देता है क्योंकि Apple TV वीडियो खुद लाता है।
- **HDMI केबल या राउटर:** कंप्यूटर को HDMI से जोड़ें, या [अपने सर्वर के साथ राउटर](tv-console-router.hi.md#for-experienced-people-a-router) सेट अप करें।

घरेलू Apple TV मॉडलों में Wi-Fi सेटिंग के नीचे मैन्युअल प्रॉक्सी मेन्यू नहीं होता; tvOS पर मैन्युअल प्रॉक्सी के लिए MDM कॉन्फ़िगरेशन प्रोफ़ाइल चाहिए होती है।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
