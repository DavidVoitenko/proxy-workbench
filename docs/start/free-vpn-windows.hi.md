---
layout: guide
lang: hi
title: "Windows के लिए बिना रजिस्ट्रेशन मुफ़्त VPN"
description: "बिना खाते या विज्ञापन के Windows 10 या 11 पर Proxy Workbench इंस्टॉल करें, फ़ाइल जाँचें और एक बटन से कनेक्ट करें।"
entrance: open
order: 61
---

# Windows के लिए बिना रजिस्ट्रेशन मुफ़्त VPN

[English](free-vpn-windows.md)

Proxy Workbench Windows 10 और 11 (64-bit) के लिए बिना खाते, बिना विज्ञापन और बिना दस्तावेज़ों का एक मुफ़्त, ओपन-सोर्स VPN है। **Connect** (कनेक्ट करें) दबाएँ, और ऐप आपकी ब्राउज़र सेटिंग को आसानी से वापस लाने योग्य रखते हुए काम करने वाला सर्वर या प्रॉक्सी ढूँढता है।

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.hi.html">Proxy Workbench डाउनलोड करें</a></p>

## Windows पर कैसे कनेक्ट करें

कंप्यूटर का प्रोग्राम अभी अंग्रेज़ी में दिखता है, इसलिए उसके बटनों के नाम अंग्रेज़ी में हैं और अर्थ कोष्ठक में दिया है।

1. [डाउनलोड पेज](https://proxyworkbench.com/download.hi.html) से Windows इंस्टॉलर (या पोर्टेबल आर्काइव) डाउनलोड करें और खोलने से पहले उसका SHA-256 चेकसम मिलाएँ। आप PowerShell भी इस्तेमाल कर सकते हैं: `irm https://proxyworkbench.com/install.ps1 | iex` ([एक कमांड विवरण](connect.hi.md#one-command))।
2. फ़ाइल चलाएँ। अगर Windows “Windows protected your PC” दिखाए, तो **More info** और **Run anyway** पर क्लिक करें ([यह चेतावनी क्यों आती है](../program/download-warnings.md#if-your-system-warns-about-a-download))।
3. Proxy Workbench खोलें, बाईं ओर **Internet** (इंटरनेट) चुनें और **Connect** (कनेक्ट करें) दबाएँ।
4. मुफ़्त सर्वरों की पहली सूचना पढ़ें: इन्हें अनजान लोग चलाते हैं और वे देखते हैं कि आप कौन-सी साइटें खोलते हैं। **Got it, connect** (ठीक है, कनेक्ट करें) दबाएँ, या उनसे बचने के लिए **Only without other people’s servers** (केवल दूसरे लोगों के सर्वरों के बिना) चुनें।
5. **You are connected** (आप कनेक्ट हैं) या **On, without a server** (चालू, बिना सर्वर के) दिखने का इंतज़ार करें। ब्राउज़र के बाहर के ऐप के लिए [**Entire computer** (पूरा कंप्यूटर)](whole-computer.hi.md) चालू करें। काम पूरा होने पर **Disconnect** (डिस्कनेक्ट करें) दबाएँ।

मुफ़्त सर्वर अनजान लोगों के हैं: सार्वजनिक पेजों और वीडियो के लिए ठीक हैं, पासवर्ड, बैंकिंग या काम के दस्तावेज़ों के लिए नहीं ([यह कितना सुरक्षित है?](is-it-safe.hi.md))। सोर्स कोड AGPL-3.0-only के तहत खुला है।

## Windows SmartScreen इंस्टॉलर के बारे में चेतावनी क्यों देता है?

Windows बिल्ड में अभी सशुल्क पब्लिशर सिग्नेचर नहीं है, इसलिए असली फ़ाइल के लिए भी SmartScreen “Unknown publisher” दिखाता है। पहले डाउनलोड पेज पर SHA-256 चेकसम जाँचें, और Smart App Control या एंटीवायरस चेतावनियाँ कभी बंद न करें।

## क्या यह Windows 7 पर या Smart App Control के साथ चलता है?

Proxy Workbench Windows 7 पर नहीं चलता; पुराना PC इसके बजाय उसी होम नेटवर्क पर किसी नए कंप्यूटर से कनेक्शन ले सकता है ([Windows 7 गाइड](windows-7.hi.md))। Smart App Control अनसाइन ऐप को ब्लॉक करता है, इसलिए उसे चालू रखें और कोई दूसरा कंप्यूटर या [Android फ़ोन](phone-android.hi.md) इस्तेमाल करें।

## क्या मैं सिर्फ़ एक Windows प्रोग्राम को VPN से भेज सकता हूँ?

हाँ। **All ways and settings → Choose which sites go through the connection → Programs** (सभी तरीके और सेटिंग → चुनें कि कौन-सी साइटें कनेक्शन से जाएँ → प्रोग्राम) के नीचे **Only these programs through the VPN** (सिर्फ़ ये प्रोग्राम VPN से) चुनें, प्रोग्राम जोड़ें और **Whole computer, every program (VPN)** (पूरा कंप्यूटर, हर प्रोग्राम (VPN)) चालू करें ([विवरण](one-program.hi.md))।

## काम न करे तो

- **एंटीवायरस `mihomo-` को हटा देता है।** वह ऐप के साथ आने वाला ओपन-सोर्स नेटवर्क हेल्पर है। एंटीवायरस बंद करने के बजाय [सटीक चरणों](../program/download-warnings.md#the-antivirus-removes-only-the-network-component) का पालन करें।
- **सिर्फ़ ब्राउज़र ही VPN इस्तेमाल करता है।** [**Entire computer** (पूरा कंप्यूटर)](whole-computer.hi.md) चालू करें और Windows अनुमति डायलॉग को मंज़ूरी दें।
- **क्रैश के बाद इंटरनेट नहीं चल रहा।** Proxy Workbench फिर से खोलें ताकि वह प्रॉक्सी सेटिंग वापस ला सके, या पढ़ें [VPN के बाद इंटरनेट ठीक करें](fix-internet.hi.md)।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
