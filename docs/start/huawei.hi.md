---
layout: guide
lang: hi
title: "Huawei फ़ोन या टैबलेट पर VPN"
description: "जाँचें कि आपका Huawei डिवाइस EMUI/HarmonyOS 2 से 4 पर चलता है या HarmonyOS NEXT (5+) पर, ताकि Workbench VPN इंस्टॉल करें या प्रॉक्सी इस्तेमाल करें।"
entrance: open
order: 2.3
---

# Huawei फ़ोन या टैबलेट पर VPN

[अंग्रेज़ी](huawei.hi.md)

आप Huawei डिवाइस पर Workbench VPN चलाना चाहते हैं और यह साफ़ नहीं है कि `.apk` फ़ाइल इंस्टॉल होगी या कंप्यूटर प्रॉक्सी की ज़रूरत होगी।

## Android संगतता जाँचें

**सेटिंग → फ़ोन के बारे में** (Settings → About phone) जाँचें ([Huawei Support](https://consumer.huawei.com/en/support/) और [Huawei Developers](https://developer.huawei.com/consumer/en/) देखें):

| सिस्टम वर्शन | क्या Workbench VPN चल सकता है? | क्या करें |
| --- | --- | --- |
| EMUI 10 से 14 | अगर डिवाइस Android 10 या नया सपोर्ट करता है | नीचे दिए तरीके से सीधे Workbench VPN इंस्टॉल करें |
| Android ऐप सपोर्ट के साथ HarmonyOS 2 से 4 | अगर डिवाइस Android 10 या नया सपोर्ट करता है | नीचे दिए तरीके से सीधे Workbench VPN इंस्टॉल करें |
| EMUI 9 या पुराना (Android 9 या पुराना) | नहीं | [कंप्यूटर](tv-console-router.hi.md#old-phone) या [किसी दूसरे फ़ोन](share-from-phone.hi.md) से Wi-Fi प्रॉक्सी इस्तेमाल करें |
| HarmonyOS NEXT / HarmonyOS 5+ | नहीं | Android `.apk` फ़ाइलें नहीं चलाता; [कंप्यूटर](tv-console-router.hi.md), [दूसरे फ़ोन](share-from-phone.hi.md) या [राउटर](home-router.hi.md) से प्रॉक्सी इस्तेमाल करें |

## EMUI 10+ या HarmonyOS 2 से 4 (Android) पर इंस्टॉल करें

1. [डाउनलोड पेज](https://proxyworkbench.com/download.hi.html#android) खोलें और `ARM64` `.apk` फ़ाइल डाउनलोड करें।
2. **सेटिंग → सुरक्षा** (या **सुरक्षा और गोपनीयता**) → **अन्य सेटिंग → बाहरी स्रोतों से ऐप्स इंस्टॉल करें** (Install apps from external sources) खोलें और अपने ब्राउज़र को अनुमति दें।
3. डाउनलोड की गई `.apk` खोलें। अगर HarmonyOS का **App Guard** चेतावनी दे कि ऐप AppGallery से नहीं है, तो तभी आगे बढ़ें जब आपने इसे हमारे आधिकारिक पेज से डाउनलोड किया हो और SHA-256 जाँचा हो।
4. Workbench VPN खोलें, **शुरू करें**, फिर **कनेक्ट करें** पर टैप करें और VPN वाले संदेश पर सहमति दें।
5. चरण 2 में दी गई बाहरी स्रोतों वाली अनुमति बंद कर दें। चाहें तो **सेटिंग → बैटरी → App launch** खोलें, Workbench VPN ढूँढें, **Manage automatically** बंद करें और **Run in background** चालू रखें ताकि फ़ोन VPN को बंद न करे।

मुफ़्त सर्वर अनजान लोगों के होते हैं, जो देख सकते हैं कि आप कौन-सी साइटें खोलते हैं। इन पर बैंकिंग और पासवर्ड से बचें ([यह कितना सुरक्षित है?](is-it-safe.hi.md))।

## काम न करे तो

- फ़ाइल नहीं खुलती या असंगत बताती है। आपका डिवाइस शायद HarmonyOS NEXT (5+) या EMUI 9 या उससे पुराने पर चलता है। [कंप्यूटर](tv-console-router.hi.md) या [Android फ़ोन](share-from-phone.hi.md) से Wi-Fi प्रॉक्सी, या [अपने सर्वर वाला राउटर](home-router.hi.md) इस्तेमाल करें।
- सिस्टम मैलवेयर या वायरस बताता है। तुरंत रुकें और चेतावनी को अनदेखा न करें; डाउनलोड पेज पर फ़ाइल का SHA-256 जाँचें।
- स्क्रीन बंद होने पर VPN कट जाता है। चरण 5 की **App launch** बैटरी सेटिंग जाँचें।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
