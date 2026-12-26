---
layout: guide
lang: hi
title: "Minecraft सर्वर VPN या प्रॉक्सी मना करता है"
description: "कंप्यूटर या Android पर बाकी ऐप VPN पर रखते हुए Minecraft को सीधे चलने दें।"
entrance: open
order: 23
---

# Minecraft सर्वर VPN या प्रॉक्सी मना करता है

[अंग्रेज़ी](minecraft.hi.md)

VPN या प्रॉक्सी चालू होने पर कोई Minecraft मल्टीप्लेयर सर्वर आपका कनेक्शन मना कर देता है।

कई मल्टीप्लेयर सर्वर बॉट और बैन से बचने वालों को रोकने के लिए जाने-माने VPN और प्रॉक्सी पते ब्लॉक कर देते हैं। मल्टीप्लेयर न चलने पर [Minecraft Help](https://help.minecraft.net/hc/en-us) भी VPN, प्रॉक्सी, फ़ायरवॉल, NAT और पोर्ट जाँचने की सलाह देता है। छूट तभी दें जब आप गेम सर्वर को अपना IP पता दिखाने के लिए तैयार हों। वही Java फ़ाइल इस्तेमाल करने वाले दूसरे प्रोग्राम भी VPN के बाहर जा सकते हैं।

## कंप्यूटर पर

1. Proxy Workbench खोलें और बाईं ओर **Internet** (इंटरनेट) चुनें। ऐप अभी नहीं है? [इसे डाउनलोड करें](https://proxyworkbench.com/download.hi.html) और [सुरक्षित रूप से खोलें](../program/download-warnings.md#if-your-system-warns-about-a-download)।
2. **All ways and settings** (सभी तरीके और सेटिंग) दबाएँ, फिर **Choose which sites go through the connection** (चुनें कि कौन-सी साइटें कनेक्शन से जाएँ)।
3. Windows या Linux पर, **Programs without the VPN** (VPN के बिना प्रोग्राम) के नीचे **Choose a program** (प्रोग्राम चुनें) दबाएँ और Minecraft Launcher तथा उससे चलने वाला गेम या Java फ़ाइल दोनों जोड़ें ([VPN से एक प्रोग्राम](one-program.hi.md) देखें)।
4. अगर आपके Mac में प्रोग्राम चुनने का विकल्प नहीं है, तो **Everything except** (इन्हें छोड़कर सब) चुनें और सर्वर का डोमेन नाम लिखें। इसमें उसके सबडोमेन भी आ जाते हैं।
5. **Save** (सहेजें) दबाएँ, Minecraft फिर से शुरू करें और सर्वर से दोबारा जुड़ें।

## Android फ़ोन पर

1. [Workbench VPN](phone-android.hi.md) खोलें और **और**, फिर **VPN कौन-से ऐप इस्तेमाल करें** पर टैप करें।
2. Minecraft बंद कर दें ताकि वह सीधे चले और बाकी ऐप VPN पर रहें।
3. Minecraft बंद करके फिर से खोलें।

कंप्यूटर पर, **Always hide my address** (हमेशा मेरा पता छिपाएँ) चालू होने पर अपवाद सूची रुक जाती है। हर सर्वर के अपने VPN और प्रॉक्सी नियमों का हमेशा पालन करें।

## काम न करे तो

- सर्वर फिर भी मना करता है। जाँचें कि आपने लॉन्चर द्वारा इस्तेमाल की जाने वाली Java फ़ाइल जोड़ी है या नहीं।
- आपके नेटवर्क पर Minecraft खुद ब्लॉक है। गेम को बाहर निकालने के बजाय VPN चालू रखें, **Entire computer** (पूरा कंप्यूटर) चालू करें, और **Another server** (दूसरा सर्वर) या [अपना प्रॉक्सी](own-proxy.hi.md) आज़माएँ।
- दूसरी मल्टीप्लेयर गड़बड़ियाँ। पक्का करें कि आपके गेम का वर्शन सर्वर से मेल खाता है और [Minecraft Help](https://help.minecraft.net/hc/en-us) पर अकाउंट या फ़ायरवॉल के सुझाव देखें।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
