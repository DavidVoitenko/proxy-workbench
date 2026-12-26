---
layout: guide
lang: hi
title: "iPhone पर एक ऐप के लिए VPN बंद करें"
description: "iOS आमतौर पर एक ऐप को नाम से VPN से बाहर रखने की अनुमति क्यों नहीं देता और iPhone पर इसके व्यावहारिक उपाय क्या हैं।"
entrance: open
order: 14.4
---

# iPhone पर एक ऐप के लिए VPN बंद करें

[अंग्रेज़ी](iphone-exclude-app.hi.md)

iOS आमतौर पर किसी सामान्य VPN ऐप को दूसरे ऐप को नाम से बाहर रखने की अनुमति नहीं देता। Apple प्रति-ऐप VPN नियमों को सिर्फ़ MDM से किसी संस्था के प्रबंधित डिवाइस तक सीमित रखता है ([Apple](https://support.apple.com/guide/deployment/depae3d361d0/web))। इसी कारण न तो [Hiddify](https://apps.apple.com/app/id6596777532) और न ही [Karing](https://apps.apple.com/app/id6472431552) में Android जैसी ऐप छूट सूची है।

## इसके बजाय क्या इस्तेमाल करें

### 1. साइट के नाम (डोमेन) से नियम

अगर कोई सेवा VPN स्वीकार नहीं करती, तो उसका डोमेन (जैसे आपके बैंक का डोमेन) [Karing](https://apps.apple.com/app/id6472431552) या [Streisand](https://apps.apple.com/app/id6450534064) के सीधे रूटिंग नियमों में जोड़ें। उस डोमेन के अनुरोध सीधे जाएँगे, जबकि बाकी ट्रैफ़िक VPN के अंदर रहेगा।

### 2. उस ऐप के खुले रहने पर VPN बंद रखें

Apple के **Shortcuts** (शॉर्टकट्स) ऐप ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) और **Karing** के साथ दो ऑटोमेशन बनाएँ:

1. **Automation → + → App**: वह ऐप चुनें, **Is Opened** (खोला जाता है) चुनें, **Run Immediately** (तुरंत चलाएँ) चुनें और VPN बंद करने के लिए **Karing** एक्शन जोड़ें।
2. **Is Closed** (बंद होता है) के साथ दूसरा ऑटोमेशन बनाएँ जो **Karing** को फिर से चालू कर दे।

पूरे चरण [iPhone पर अपने आप VPN चालू करना](iphone-auto-vpn.hi.md) में देखें। ध्यान दें कि जब वह ऐप खुला रहता है, तो iPhone का सारा ट्रैफ़िक बिना VPN के सीधे जाता है।

### 3. ऐप के अंदर क्षेत्रीय नियम

सेटअप के दौरान अपना मौजूदा देश चुनें: [Hiddify](https://apps.apple.com/app/id6596777532) में **Region** (क्षेत्र) या [Karing](https://apps.apple.com/app/id6472431552) में **Country Or Region** (देश या क्षेत्र)। इससे बिना खुद सूची बनाए कई स्थानीय साइटें अपने आप सीधे खुलती हैं।

### 4. घर के कंप्यूटर के ज़रिए

जब आपका iPhone Proxy Workbench से **Without apps, over this Wi-Fi** (बिना ऐप, इस Wi-Fi पर) के ज़रिए जुड़ा हो ([गाइड](phone-iphone.hi.md)), तो कंप्यूटर पर **All ways and settings** (सभी तरीके और सेटिंग) → **Choose which sites go through the connection** (चुनें कि कौन-सी साइटें कनेक्शन से जाएँ) → **All except** (इन्हें छोड़कर सब) खोलें, डोमेन जोड़ें और **Save** (सहेजें) दबाएँ।

Android और डेस्कटॉप कंप्यूटर पर एक ऐप को नाम से बाहर रखना सीधे काम करता है ([VPN से एक प्रोग्राम](one-program.hi.md))।

## ध्यान रखें

कोई भी साइट या ऐप जो सीधे जाती है, आपका असली IP पता देखती है और आपका इंटरनेट सेवा प्रदाता देखता है कि आप उसे खोल रहे हैं। बैंकिंग, पासवर्ड और पेमेंट के लिए अनजान लोगों के मुफ़्त सर्वरों की तुलना में सीधे जाना आमतौर पर ज़्यादा सुरक्षित है।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
