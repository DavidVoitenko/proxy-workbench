---
layout: guide
lang: hi
title: "Telegram के लिए काम करने वाला मुफ़्त प्रॉक्सी"
description: "बिना अनजान सर्वरों के लोकल ब्रिज, हर 3 घंटे में जाँचे गए ताज़ा मुफ़्त SOCKS5 प्रॉक्सी या एक बटन वाले VPN से Telegram चलाएँ।"
entrance: open
order: 7.5
---

# Telegram के लिए काम करने वाला मुफ़्त प्रॉक्सी

[अंग्रेज़ी](free-telegram-proxy.hi.md)

Proxy Workbench में आपके पास तीन रास्ते हैं: बिना किसी तीसरे पक्ष के सर्वर के कंप्यूटर पर लोकल ब्रिज, [सर्वर पेज](https://proxyworkbench.com/servers.hi.html#links-proxies) या ऐप से जाँचे गए मुफ़्त SOCKS5 प्रॉक्सी, या पूरा एक बटन वाला VPN।

**आपको यह बटन चाहिए: Turn on for Telegram (Telegram के लिए चालू करें)**

## 1. कंप्यूटर पर लोकल ब्रिज (बिना किसी तीसरे सर्वर के)

कंप्यूटर पर अनजान लोगों के सर्वरों से ट्रैफ़िक गुज़ारे बिना संदेशों के लिए यह सबसे अच्छा है। कंप्यूटर का प्रोग्राम अभी हिंदी में उपलब्ध नहीं है और अंग्रेज़ी दिखाता है, इसलिए उसके बटनों के नाम यहाँ अंग्रेज़ी में दिए हैं और अर्थ कोष्ठक में है।

1. Proxy Workbench खोलें और **Internet** (इंटरनेट) चुनें।
2. **All ways and settings → Free ways: without a server, Telegram → Telegram** (सभी तरीके और सेटिंग → मुफ़्त तरीके: बिना सर्वर, Telegram → Telegram) खोलें।
3. **Turn on for Telegram** (Telegram के लिए चालू करें) दबाएँ, फिर **Open in Telegram** (Telegram में खोलें) दबाएँ।
4. Telegram में **Connect Proxy** (`127.0.0.1`) दबाएँ। चैट करते समय Proxy Workbench को चालू रखें।

पूरे चरण और बाद में बंद करने का तरीका: [Telegram वापस लाएँ](telegram.hi.md)।

## 2. जाँचे गए मुफ़्त SOCKS5 प्रॉक्सी

- **लाइव पेज से:** [servers.html](https://proxyworkbench.com/servers.hi.html#links-proxies) खोलें और `proxies/socks5.txt` कॉपी करें (GitHub की जाँच से हर 3 घंटे में अपडेट होता है; GitHub न खुले तो **mirror** लिंक इस्तेमाल करें)। Telegram की प्रॉक्सी सेटिंग में एक पता पेस्ट करें।
- **कंप्यूटर ऐप में:** **Check → More settings** (जाँच → और सेटिंग) चुनें, **What do you need?** (आपको क्या चाहिए?) के नीचे **Telegram web page** (Telegram वेब पेज) चुनें और **Find** (ढूँढें) दबाएँ। काम करने वाले पतों की सूची के लिए **Copy** (कॉपी करें) दबाएँ, या **Gateway** (गेटवे) (`127.0.0.1:8899`) चालू करके **Open in Telegram Desktop** (Telegram Desktop में खोलें) दबाएँ। देखें [मुफ़्त प्रॉक्सी ढूँढें](find-free-proxies.hi.md) और [मेरे प्रोग्राम के लिए एक पता](one-address.hi.md)।
- **Android फ़ोन पर:** **Workbench VPN** में **और → मुफ़्त प्रॉक्सी → प्रॉक्सी ढूँढें** खोलें, **SOCKS5** से फ़िल्टर करें, एक पता कॉपी करें और Telegram की प्रॉक्सी सेटिंग में पेस्ट करें।

## Telegram के लिए मुफ़्त प्रॉक्सी के बारे में सच्ची बात

- **वॉइस और वीडियो कॉल:** **Telegram web page** की जाँच केवल सार्वजनिक वेब पेज की जाँच करती है, कॉल की नहीं। ज़्यादातर मुफ़्त SOCKS5 प्रॉक्सी और लोकल गेटवे UDP नहीं ले जाते। कॉल के लिए एक बटन से कनेक्ट करें और [**Entire computer** (पूरा कंप्यूटर)](whole-computer.hi.md) चालू करें (या Android पर **Workbench VPN** में ऐसा सर्वर इस्तेमाल करें जो UDP पास करता हो)।
- **कम समय तक चलते हैं:** मुफ़्त प्रॉक्सी जल्दी काम करना बंद कर देते हैं। इस्तेमाल से ठीक पहले उन्हें फिर जाँच लें।
- **सुरक्षा:** मुफ़्त प्रॉक्सी अनजान लोग चलाते हैं। Proxy Workbench आपसे कभी भी आपका Telegram लॉगिन कोड या पासवर्ड नहीं माँगता ([Telegram FAQ](https://telegram.org/faq))। Telegram पहले की तरह आपके संदेश खुद एन्क्रिप्ट करता है।
- **आपके अपने प्रॉक्सी:** अगर आपके पास अपनी SOCKS5 या MTProto सूची है, तो [व्यक्तिगत SOCKS5 और MTProto सेटिंग ले जाना](../gateway/telegram-profile.md) देखें।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
