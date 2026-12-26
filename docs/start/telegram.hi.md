---
layout: guide
lang: hi
title: "Telegram को वापस लाएँ"
description: "जब तक ऐप चल रहा हो, बिना सर्वर और बिना खाते के Telegram संदेश चालू करें।"
entrance: open
order: 7
---

# Telegram को वापस लाएँ

[अंग्रेज़ी](telegram.hi.md)

कंप्यूटर पर किसी सर्वर की ज़रूरत नहीं है। ऐप `127.0.0.1` पर एक लोकल वेब-प्रॉक्सी (MTProto/SOCKS5) चलाता है और बिना दूसरे लोगों के सर्वर के, TLS WebSocket के अंदर Telegram को आधिकारिक वेब पते (`web.telegram.org`, [Telegram MTProto ट्रांसपोर्ट](https://core.telegram.org/mtproto/mtproto-transports)) तक पहुँचाता है। जब बिना सर्वर वाला बायपास चालू हो तो यह वेब पते को उसी से भेजता है, और अगर VPN कनेक्ट होने पर वेब पते काम न करें तो यह चल रहे VPN पर लौट आता है। आपका प्रोवाइडर वह पता देख सकता है। Telegram हमेशा की तरह आपके संदेश खुद एन्क्रिप्ट करता है। यह तरीका संदेशों के लिए है। कॉल के लिए [एक बटन से कनेक्ट करें](connect.hi.md) और [**Entire computer** (पूरा कंप्यूटर)](whole-computer.hi.md) चालू करें। इसके बजाय जाँचा हुआ SOCKS5 प्रॉक्सी चाहिए? देखें [Telegram के लिए काम करने वाले मुफ़्त प्रॉक्सी](free-telegram-proxy.hi.md)।

**आपको यह बटन चाहिए: Turn on for Telegram (Telegram के लिए चालू करें)**

## कंप्यूटर पर

कंप्यूटर का प्रोग्राम अभी हिंदी में उपलब्ध नहीं है और अंग्रेज़ी दिखाता है। इसलिए उसके बटनों के नाम यहाँ अंग्रेज़ी में दिए हैं और अर्थ कोष्ठक में है।

1. Proxy Workbench खोलें और बाईं ओर **Internet** (इंटरनेट) चुनें। ऐप अभी नहीं है? [इसे डाउनलोड करें](https://proxyworkbench.com/download.hi.html) और [सुरक्षित रूप से खोलें](../program/download-warnings.md#if-your-system-warns-about-a-download)।
2. **All ways and settings** (सभी तरीके और सेटिंग) दबाएँ, फिर **Free ways: without a server, Telegram** (मुफ़्त तरीके: बिना सर्वर, Telegram) और **Telegram**।
3. **Turn on for Telegram** (Telegram के लिए चालू करें) दबाएँ। जब बटन बदलकर **Open in Telegram** (Telegram में खोलें) हो जाए, तो उसे फिर से दबाएँ।
4. Telegram `127.0.0.1` पते वाले प्रॉक्सी सर्वर के बारे में एक छोटी विंडो दिखाता है। वह आपका अपना कंप्यूटर है। **Connect Proxy** (प्रॉक्सी कनेक्ट करें) दबाएँ।
5. कुछ सेकंड में आपकी चैट अपडेट होने लगेंगी।

<img src="../assets/screenshots/open/telegram-on.webp" alt="Telegram चालू है और Open in Telegram बटन दिख रहा है" width="440">

**एक बात जान लें।** Proxy Workbench कभी आपके Telegram खाते का कोड या पासवर्ड नहीं माँगता।

जब तक आप Telegram इस्तेमाल कर रहे हों, ऐप को खुला रखें। आप ब्राउज़र में उसका पेज बंद कर सकते हैं: यह तब तक काम करता है जब तक आप ऐप बंद न करें (Mac पर घड़ी के पास वाले मेन्यू में, Windows पर Start मेन्यू में **Quit Proxy Workbench** से)। ऐप हर बार शुरू करने के बाद इसे यहाँ एक बार फिर चालू करें। यह सिर्फ़ इस कंप्यूटर के Telegram के लिए है।

## Android फ़ोन पर

1. [Workbench VPN](phone-android.hi.md) खोलें और **कनेक्ट करें** पर टैप करें।
2. **कनेक्ट है** दिखने का इंतज़ार करें और नीचे की पंक्ति देखें। क्या वहाँ किसी देश का नाम है? तो Telegram सर्वर के ज़रिए चल रहा है। इसे खोलें।
3. पंक्ति में **बिना सर्वर** लिखा है? दूसरी साइटें खुल सकती हैं, पर Telegram बंद रह सकता है। **देश** पर टैप करें, कोई देश चुनें और फिर से कनेक्ट करें: अब ऐप सिर्फ़ सर्वर लेगा।

iPhone पर इन [तीन तरीकों](phone-iphone.hi.md) में से कोई एक आज़माएँ।

## जब इसकी ज़रूरत न रहे

Telegram में **Settings → Advanced → Connection type** खोलें और **Disable proxy** चुनें। अगर आप Proxy Workbench को हटा देते हैं और यह चरण भूल जाते हैं, तो Telegram उसे ढूँढता रहता है और कनेक्ट नहीं होता।

## काम न करे तो

- **Telegram “कनेक्ट हो रहा है” पर अटका है।** ऐप में **Turn off** (बंद करें) दबाएँ, फिर **Turn on for Telegram** (Telegram के लिए चालू करें) और **Open in Telegram** (Telegram में खोलें) फिर दबाएँ।
- **ऐप बंद करने या कंप्यूटर रीस्टार्ट करने के बाद Telegram रुक गया।** ऐप शुरू करें, वही जगह खोलें और **Turn on for Telegram** (Telegram के लिए चालू करें) फिर दबाएँ। Telegram खुद फिर जुड़ जाएगा। या ऊपर बताए अनुसार प्रॉक्सी बंद कर दें।
- **कुछ भी काम नहीं कर रहा।** हो सकता है आपका नेटवर्क Telegram वेबसाइट को भी ब्लॉक करता हो। तब [एक बटन से कनेक्ट करें](connect.hi.md)।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
