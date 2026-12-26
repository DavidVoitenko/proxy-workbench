---
layout: guide
lang: hi
title: "Proxy Workbench के ज़रिए Spotify"
description: "कंप्यूटर पर Spotify में लोकल प्रॉक्सी पता डालें, या Android पर Spotify कनेक्ट करें।"
entrance: open
order: 25
---

# Proxy Workbench के ज़रिए Spotify

[अंग्रेज़ी](spotify.hi.md)

आपके नेटवर्क पर Spotify नहीं खुलता, या आप सिर्फ़ Spotify डेस्कटॉप ऐप को Proxy Workbench से चलाना चाहते हैं।

## कंप्यूटर पर

कंप्यूटर का प्रोग्राम अभी हिंदी में उपलब्ध नहीं है और अंग्रेज़ी दिखाता है। इसलिए उसके बटनों के नाम यहाँ अंग्रेज़ी में दिए हैं और अर्थ कोष्ठक में है।

1. Proxy Workbench खोलें और बाईं ओर **Internet** (इंटरनेट) चुनें। ऐप अभी नहीं है? [इसे डाउनलोड करें](https://proxyworkbench.com/download.hi.html) और [सुरक्षित रूप से खोलें](../program/download-warnings.md#if-your-system-warns-about-a-download)।
2. **All ways and settings** (सभी तरीके और सेटिंग) दबाएँ, फिर **Choose which sites go through the connection** (चुनें कि कौन-सी साइटें कनेक्शन से जाएँ)।
3. **Only programs that I set up myself** (सिर्फ़ वे प्रोग्राम जिन्हें मैं खुद सेटअप करूँ) चुनें और **Save** (सहेजें) दबाएँ (या अगर दूसरे ऐप को भी ज़रूरत हो तो सामान्य VPN मोड चालू रखें; देखें [VPN के ज़रिए एक प्रोग्राम](one-program.hi.md))।
4. ज़रूरत हो तो **Country** (देश) चुनें। **Connect** (कनेक्ट करें) दबाएँ। बाकी ऐप अपना सामान्य कनेक्शन इस्तेमाल करते हैं और आपका पता दिखा सकते हैं।
5. **Details** (विवरण) खोलें और **Local address** (लोकल पता) कॉपी करें (`127.0.0.1` और पोर्ट नंबर)।
6. Spotify डेस्कटॉप ऐप में अपना प्रोफ़ाइल मेन्यू → Settings खोलें, Proxy settings तक स्क्रॉल करें, HTTP या SOCKS5 चुनें, `127.0.0.1` और वह पोर्ट लिखें, फिर Spotify को रीस्टार्ट करें।

## Android फ़ोन पर

Android पर Spotify में प्रॉक्सी भरने का विकल्प नहीं है। [Workbench VPN](phone-android.hi.md) खोलें, **देश** में कोई समर्थित देश चुनें और **कनेक्ट करें** पर टैप करें।

## Spotify के नियम क्या कहते हैं

[Spotify Abuse Detection](https://support.spotify.com/us/article/abuse-detection/) में लिखा है कि VPN या प्रॉक्सी से सुरक्षा त्रुटि आ सकती है और यह उन्हें बंद करने को कहता है। आपके खाते का देश उस जगह और भुगतान तरीके से जुड़ा होता है जहाँ आपने साइन अप किया था ([Spotify Country or region settings](https://support.spotify.com/us/article/country-region-settings/))। मुफ़्त सार्वजनिक सर्वरों के ज़रिए अपना Spotify पासवर्ड या भुगतान कार्ड न डालें ([यह कितना सुरक्षित है?](is-it-safe.hi.md))।

## काम न करे तो

- Spotify कहता है कि वह अनुरोध पूरा नहीं कर सकता। **Another server** (दूसरा सर्वर) दबाएँ या अगर साझा पता फ़्लैग हो गया हो तो [अपनी प्रॉक्सी](own-proxy.hi.md) आज़माएँ।
- Proxy सेक्शन नहीं है या काम नहीं करता। Spotify प्रॉक्सी को वापस No Proxy या Auto-detect पर करें, फिर Proxy Workbench को वापस **Everything** (सब कुछ) पर सेट करके **Entire computer** (पूरा कंप्यूटर) चालू करें ([चुनें कि VPN से क्या जाए](whole-computer.hi.md))।
- Proxy Workbench बंद करने के बाद Spotify काम करना बंद कर देता है। जब ऐप न चल रहा हो, तब Spotify प्रॉक्सी सेटिंग को वापस Auto-detect या No Proxy पर कर दें।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
