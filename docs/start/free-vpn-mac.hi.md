---
layout: guide
lang: hi
title: "Mac के लिए बिना रजिस्ट्रेशन मुफ़्त VPN"
description: "Safari और पूरे Mac मोड के साथ बिना खाते या विज्ञापन के macOS (Apple Silicon और Intel) पर Proxy Workbench इस्तेमाल करें।"
entrance: open
order: 62
---

# Mac के लिए बिना रजिस्ट्रेशन मुफ़्त VPN

[English](free-vpn-mac.md)

Proxy Workbench macOS (Apple Silicon और Intel) के लिए बिना खाते, बिना विज्ञापन और बिना रजिस्ट्रेशन का एक मुफ़्त, ओपन-सोर्स VPN है। डिफ़ॉल्ट रूप से यह macOS सिस्टम प्रॉक्सी सेट करता है ताकि Safari और दूसरे ब्राउज़र तुरंत चलें, और डिस्कनेक्ट करने पर आपकी सेटिंग वापस ला देता है।

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.hi.html">Proxy Workbench डाउनलोड करें</a></p>

## Mac पर कैसे कनेक्ट करें

कंप्यूटर का प्रोग्राम अभी अंग्रेज़ी में दिखता है, इसलिए उसके बटनों के नाम अंग्रेज़ी में हैं और अर्थ कोष्ठक में दिया है।

1. [डाउनलोड पेज](https://proxyworkbench.com/download.hi.html) से अपने Mac के लिए `.dmg` फ़ाइल डाउनलोड करें (या टर्मिनल से इंस्टॉल करें: `curl -fsSL https://proxyworkbench.com/install.sh | sh`) और पहले उसका SHA-256 चेकसम जाँचें।
2. डिस्क इमेज खोलें और Proxy Workbench को **Applications** में खींचकर रखें।
3. ऐप शुरू करें। अगर macOS कहे कि वह ऐप को सत्यापित नहीं कर सका, तो **Done** दबाएँ, **System Settings → Privacy & Security → Security** खोलें और **Open Anyway** पर क्लिक करें ([विवरण](../program/download-warnings.md#if-your-system-warns-about-a-download))।
4. बाईं ओर **Internet** (इंटरनेट) चुनें और **Connect** (कनेक्ट करें) दबाएँ। अगर सिस्टम प्रॉक्सी सेटिंग बदलने के लिए कहे तो अपना macOS एडमिनिस्ट्रेटर पासवर्ड डालें।
5. **You are connected** (आप कनेक्ट हैं) या **On, without a server** (चालू, बिना सर्वर के) दिखने का इंतज़ार करें। ऐप से या घड़ी के पास मेन्यू बार आइकन से डिस्कनेक्ट करें।

मुफ़्त सर्वर अनजान लोग चलाते हैं: इनसे ऑनलाइन बैंकिंग, पासवर्ड या काम के दस्तावेज़ न खोलें ([यह कितना सुरक्षित है?](is-it-safe.hi.md))। जो प्रोग्राम सिस्टम प्रॉक्सी अनदेखा करते हैं, उनके लिए [**Entire computer** (पूरा कंप्यूटर)](whole-computer.hi.md) चालू करें।

## macOS ऐसा क्यों कहता है कि वह ऐप को सत्यापित नहीं कर सका?

Mac बिल्ड में अभी सशुल्क Apple Developer सिग्नेचर नहीं है, इसलिए असली फ़ाइलों के लिए भी Gatekeeper चेतावनी देता है। इस संदेश का मतलब यह नहीं है कि मालवेयर मिला है। **Open Anyway** इस्तेमाल करने से पहले डाउनलोड पेज पर SHA-256 चेकसम जाँच लें।

## क्या यह Safari के साथ काम करता है?

हाँ। डिफ़ॉल्ट **Browser and most programs** (ब्राउज़र और ज़्यादातर प्रोग्राम) मोड में Proxy Workbench macOS की HTTP और HTTPS प्रॉक्सी सेटिंग अपडेट कर देता है, इसलिए Safari बिना किसी ब्राउज़र एक्सटेंशन के कनेक्शन इस्तेमाल करता है ([Mac पर Safari गाइड](safari-mac.hi.md))।

## क्या मैं Mac पर VPN से जाने के लिए अलग-अलग ऐप चुन सकता हूँ?

नहीं। macOS ऐप को भरोसेमंद तरीके से नहीं बताता कि कनेक्शन किस प्रोग्राम ने खोला, इसलिए Mac पर प्रति-ऐप सूची छिपी रहती है। इसकी जगह **Choose which sites go through the connection** (चुनें कि कौन-सी साइटें कनेक्शन से जाएँ) के नीचे **Everything except** (सिवाय इनके सब कुछ) या **Only sites from my list** (सिर्फ़ मेरी सूची की साइटें) इस्तेमाल करें ([विवरण](whole-computer.hi.md#सिर्फ़-कुछ-साइटें))।

## काम न करे तो

- **Safari अभी भी आपका पुराना देश दिखाता है।** macOS सेटिंग में iCloud Private Relay रोकें या [**Entire computer** (पूरा कंप्यूटर)](whole-computer.hi.md) चालू करें ([Safari गाइड](safari-mac.hi.md))।
- **Open Anyway बटन नहीं दिख रहा।** पहले ऐप को एक बार खोलें ताकि macOS कोशिश दर्ज कर ले; यह बटन करीब एक घंटे तक दिखता है।
- **Done बटन नहीं है।** आपके पास macOS 14 या उससे पुराना संस्करण है। **Cancel** दबाएँ, **Applications** में Control दबाए रखकर ऐप पर क्लिक करें, **Open** चुनें और फिर से **Open** दबाएँ।
- **कोई दूसरा VPN चालू है।** पहले दूसरा VPN डिस्कनेक्ट करें, या देखें [कनेक्ट है, पर कुछ नहीं खुलता](connected-but-nothing-opens.hi.md)।
- **क्रैश के बाद इंटरनेट नहीं चल रहा।** प्रॉक्सी सेटिंग वापस लाने के लिए Proxy Workbench फिर खोलें, या [VPN के बाद इंटरनेट ठीक करें](fix-internet.hi.md) का पालन करें।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
