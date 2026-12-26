---
layout: guide
lang: hi
title: "Fire TV Stick: हमारा VPN ऐप इंस्टॉल करें"
description: "Fire OS 8 या नए वाले Fire TV पर Workbench VPN डालें, रिमोट से इस्तेमाल करें और हटाएँ।"
entrance: open
order: 20.6
---

# Fire TV Stick: हमारा VPN ऐप इंस्टॉल करें

[अंग्रेज़ी](fire-tv.hi.md)

**आपको यह बटन चाहिए: कनेक्ट करें**

## क्या यह मेरे Fire TV पर चलेगा

Settings → My Fire TV (या Device & Software) → About खोलें और सिस्टम वर्शन देखें।

- **Fire OS 8 या नया:** ऐप इंस्टॉल हो सकता है। [Amazon की सूची](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) के अनुसार इनमें Fire TV Stick 4K (2023), 4K Max (2023) और 4K Plus (2025) शामिल हैं।
- **Fire OS 7 या पुराना:** यह इंस्टॉल नहीं होगा, क्योंकि हमारे ऐप को Android 10 चाहिए और [Fire OS 7 असल में Android 9 है](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html)। इसमें तीसरी पीढ़ी का Stick, Stick Lite और पहला 4K Max शामिल हैं।
- **Vega OS:** हमारी Android फ़ाइल वहाँ इंस्टॉल नहीं होती। ऐसे स्टिक हैं, जैसे 4K Select और 2026 के स्टिक, [सूची](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) देखें।

अगर यह मेल नहीं खाता, तो कंप्यूटर से HDMI केबल या [अपने सर्वर वाला राउटर](tv-console-router.hi.md#for-experienced-people-a-router) इस्तेमाल करें।

## हमारा Android ऐप इंस्टॉल करें

1. Settings → My Fire TV → About खोलें, डिवाइस का नाम चुनें और बीच वाला बटन 7 बार दबाएँ। Developer Options दिख जाएँगे।
2. Amazon Appstore में ऐसा ऐप इंस्टॉल करें जो पते से फ़ाइलें डाउनलोड करता हो, जैसे Downloader।
3. Developer Options में उस ऐप के लिए [अज्ञात स्रोतों से ऐप की अनुमति दें](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (या Install unknown apps)।
4. उसमें [डाउनलोड पेज](https://proxyworkbench.com/download.hi.html) खोलें और `android-armv7.apk` फ़ाइल लें ([कौन-सी फ़ाइल](../phone/personal-vpn-android.md#which-file-to-take))। अगर Fire TV उसे मना करे, तो `android-arm64.apk` लें।
5. इसे इंस्टॉल करें, **Workbench VPN** खोलें और चरण 3 वाली अनुमति फिर से बंद कर दें।
6. **कनेक्ट करें** दबाएँ, **ठीक है, कनेक्ट करें** (अनजान लोगों के सर्वर भी) या **दूसरे लोगों के सर्वरों के बिना** चुनें और VPN अनुरोध को मंज़ूरी दें।

अनजान लोगों के सर्वरों के ज़रिए पासवर्ड न डालें और बैंक की साइट न खोलें।

## हमारे Android ऐप में रिमोट

- तीर के बटन चमकीले घेरे को घुमाते हैं, बीच वाला बटन दबाता है, Back पिछले पेज पर ले जाता है।
- **होम**, **देश** और **और** तक पहुँचने के लिए आखिरी लाइन से नीचे दबाएँ।
- टीवी में कैमरा नहीं होता: वहाँ अपने सर्वर का QR कोड स्कैन नहीं हो सकता।
- अगर ऐप कहे कि Android ने अनुमति विंडो नहीं दिखाई, तो VPN शुरू नहीं हो सकता। स्थायी रूप से सेट किसी दूसरे VPN को बंद करें; उससे भी मदद न मिले तो केबल या राउटर इस्तेमाल करें।

## ऐप हटाएँ

**डिस्कनेक्ट करें** दबाएँ, फिर Fire TV पर Settings → Applications → Manage Installed Applications → Workbench VPN → [Uninstall](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48) खोलें।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
