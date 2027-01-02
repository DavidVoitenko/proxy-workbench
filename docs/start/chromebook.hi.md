---
layout: guide
lang: hi
title: "Chromebook पर VPN: प्रॉक्सी या Android ऐप"
description: "Chromebook को फ़ोन या कंप्यूटर के प्रॉक्सी से जोड़ें, या अपने निजी डिवाइस पर Linux और ADB के ज़रिए Workbench VPN इंस्टॉल करें।"
entrance: open
order: 3.6
---

# Chromebook पर VPN: प्रॉक्सी या Android ऐप

[अंग्रेज़ी](chromebook.hi.md)

आप Chromebook पर VPN चाहते हैं, लेकिन ChromeOS Android फ़ोन की तरह सीधे टैप करने से `.apk` फ़ाइलें इंस्टॉल नहीं करता।

## सबसे आसान तरीका: फ़ोन या कंप्यूटर से प्रॉक्सी

इसमें Linux या डेवलपर सेटिंग की ज़रूरत नहीं है ([ChromeOS Wi-Fi सेटिंग्स](https://support.google.com/chromebook/answer/1047420)):

1. एक ही Wi-Fi (गेस्ट नेटवर्क नहीं) पर किसी [Android फ़ोन](share-from-phone.hi.md) या [कंप्यूटर](tv-console-router.hi.md) से शेयरिंग शुरू करें।
2. Chromebook पर नीचे दाईं ओर समय पर क्लिक करें → Settings → Network → Wi-Fi → अपने नेटवर्क का नाम चुनें।
3. Proxy खोलें, Manual proxy configuration चुनें और Use the same proxy for all protocols चालू करें (या अगर `/proxy.pac` लिंक मिले तो उसे पेस्ट करें)।
4. Android फ़ोन या कंप्यूटर पर दिखने वाला **पता** और **पोर्ट** डालें। लॉगिन और पासवर्ड खाली छोड़ दें।
5. कोई साइट खोलें और Android फ़ोन या कंप्यूटर पर **हाँ, अनुमति दें** पर टैप करें।

काम पूरा होने पर Proxy को फिर से Direct internet connection पर बदल दें, वरना Chromebook पर इंटरनेट बंद हो जाएगा। सिर्फ़ वही ऐप ट्रैफ़िक इस प्रॉक्सी से भेजते हैं जो प्रॉक्सी का इस्तेमाल करते हैं।

## Linux और ADB के ज़रिए Android ऐप इंस्टॉल करें

अगर आपका निजी (अनमैनेज्ड) Chromebook [Android ऐप](https://support.google.com/chromebook/answer/7021273) और [Linux](https://support.google.com/chromebook/answer/9145439) को सपोर्ट करता है, तो आप [ADB डिबगिंग](https://chromeos.dev/en/android-environment/deploying-apps) से Workbench VPN इंस्टॉल कर सकते हैं:

ADB चालू करने से पहले लोकल फ़ाइलों का बैकअप ले लें। इसे बाद में बंद करने पर फ़ैक्टरी रीसेट (Powerwash) की ज़रूरत पड़ सकती है।

1. Settings → Developers → Linux development environment खोलें और Turn on चुनें।
2. Linux development environment के नीचे Develop Android apps खोलें और ADB debugging चालू करें। Chromebook रीस्टार्ट होगा।
3. [डाउनलोड पेज](https://proxyworkbench.com/download.hi.html#android) से `.apk` डाउनलोड करें: Intel/AMD Chromebook के लिए `x86-64` चुनें, और ARM Chromebook के लिए `ARM64`। इसे Linux files में सेव करें।
4. Linux टर्मिनल में ज़रूरत हो तो `adb` पैकेज इंस्टॉल करें। `adb connect arc` चलाएँ, अनुरोध की पुष्टि करें और `adb install filename.apk` चलाएँ।
5. लॉन्चर से Workbench VPN खोलें, **शुरू करें** और **कनेक्ट करें** पर टैप करें।

स्कूल या ऑफ़िस के Chromebook अक्सर प्रॉक्सी बदलाव और ADB दोनों को रोक देते हैं।

## काम न करे तो

- ADB का विकल्प गायब है या धूसर दिख रहा है। स्कूल या ऑफ़िस के मैनेज किए गए Chromebook लोकल ADB बंद कर देते हैं; अनुमति हो तो प्रॉक्सी वाला तरीका इस्तेमाल करें, या [अपने सर्वर वाला राउटर](home-router.hi.md) लें।
- ऐप इंस्टॉल नहीं होता। पक्का करें कि फ़ाइल आपके प्रोसेसर (`x86-64` या `ARM64`) से मेल खाती हो।
- गोपनीयता नोट। अनजान लोगों के मुफ़्त सर्वरों पर पासवर्ड न डालें और बैंक की साइट न खोलें ([यह कितना सुरक्षित है?](is-it-safe.hi.md))।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
