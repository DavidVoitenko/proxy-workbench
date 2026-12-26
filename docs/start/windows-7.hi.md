---
layout: guide
lang: hi
title: "Windows 7: नए कंप्यूटर से VPN साझा करें"
description: "घर में नए कंप्यूटर पर चल रहे Proxy Workbench के ज़रिए Windows 7 PC का ब्राउज़र ट्रैफ़िक भेजें।"
entrance: open
order: 40
---

# Windows 7: नए कंप्यूटर से VPN साझा करें

[अंग्रेज़ी](windows-7.hi.md)

Proxy Workbench Windows 7 पर नहीं चलता, इसलिए पुराना Windows 7 कंप्यूटर उसी घर के नेटवर्क पर मौजूद नए कंप्यूटर का VPN इस्तेमाल कर सकता है।

कंप्यूटर का प्रोग्राम अभी हिंदी में उपलब्ध नहीं है और अंग्रेज़ी दिखाता है। इसलिए उसके बटनों के नाम यहाँ अंग्रेज़ी में दिए हैं और अर्थ कोष्ठक में है।

1. उसी घर के नेटवर्क पर एक नए Windows, macOS या Linux कंप्यूटर पर Proxy Workbench खोलें, **Internet** (इंटरनेट) पर जाएँ और **Connect** (कनेक्ट करें) दबाएँ।
2. **All ways and settings → Connect a phone, a TV, a console or a router → TV and console → Console, or a TV with a proxy setting** (सभी तरीके और सेटिंग → फ़ोन, टीवी, कंसोल या राउटर कनेक्ट करें → टीवी और कंसोल → कंसोल, या प्रॉक्सी सेटिंग वाला टीवी) खोलें, फिर **Show the address and the port** (पता और पोर्ट दिखाएँ) दबाएँ। **Address** (पता) और **Port** (पोर्ट) नोट कर लें (आमतौर पर `8888`, `8080` या `3128`)।
3. Windows 7 PC को उसी घर के राउटर से जोड़ें (Wi-Fi या केबल से, गेस्ट नेटवर्क से नहीं)।
4. Windows 7 पर **Control Panel → Network and Internet → Internet Options → Connections → LAN settings** खोलें।
5. **Use a proxy server for your LAN** पर टिक करें, नए कंप्यूटर से मिले **Address** और **Port** टाइप करें, **Bypass proxy server for local addresses** पर टिक करें और दो बार **OK** पर क्लिक करें।
6. Windows 7 पर कोई वेब पेज खोलें (पहली बार वह शायद न खुले), नए कंप्यूटर पर **Yes, allow** (हाँ, मंज़ूर) दबाएँ और पेज रीलोड करें।

जनवरी 2020 में [Microsoft ने Windows 7 के लिए सुरक्षा अपडेट बंद कर दिए](https://learn.microsoft.com/en-us/lifecycle/products/windows-7)। Windows 7 का इस्तेमाल ऑनलाइन बैंकिंग, ईमेल पासवर्ड या संवेदनशील खातों के लिए न करें, और अनजान लोगों के मुफ़्त सर्वरों से लॉगिन न भेजें ([यह कितना सुरक्षित है?](is-it-safe.hi.md))।

कुछ प्रोग्राम Windows LAN प्रॉक्सी सेटिंग को अनदेखा करते हैं। Firefox में **Use system proxy settings** चुनें या वही पता और पोर्ट डालें। जब नया कंप्यूटर बंद हो जाए या साझा करना बंद हो जाए, तो Windows 7 पर **Use a proxy server for your LAN** से टिक हटा दें ताकि उसमें फिर से इंटरनेट चल सके।

## काम न करे तो

- **नया कंप्यूटर अनुमति नहीं माँग रहा।** पक्का करें कि दोनों PC एक ही गैर-गेस्ट नेटवर्क पर हैं। अगर नए PC का फ़ायरवॉल इनकमिंग कनेक्शन के बारे में पूछे, तो उन्हें अनुमति दें।
- **पहले काम कर रहा था और रीस्टार्ट के बाद रुक गया।** हो सकता है आपके राउटर ने नए कंप्यूटर को नया पता दे दिया हो। पेज पर जाकर Windows 7 में नया पता अपडेट करें।
- **बंद करने के बाद इंटरनेट नहीं चल रहा।** Windows 7 की **LAN settings** में **Use a proxy server for your LAN** से टिक हटा दें।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
