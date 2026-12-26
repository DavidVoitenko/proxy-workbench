---
layout: guide
lang: hi
title: "Mac पर Safari को Proxy Workbench के ज़रिए चलाएँ"
description: "बिना ब्राउज़र एक्सटेंशन के, macOS सिस्टम प्रॉक्सी सेटिंग से Safari को Proxy Workbench के ज़रिए भेजें।"
entrance: open
order: 41
---

# Mac पर Safari को Proxy Workbench के ज़रिए चलाएँ

[अंग्रेज़ी](safari-mac.hi.md)

आप Mac पर Safari इस्तेमाल करते हैं और उसे Proxy Workbench के ज़रिए चलाना चाहते हैं, क्योंकि हमारा ब्राउज़र एक्सटेंशन Safari की जगह Chrome और Firefox में काम करता है।

कंप्यूटर का प्रोग्राम अभी हिंदी में उपलब्ध नहीं है और अंग्रेज़ी दिखाता है। इसलिए उसके बटनों के नाम यहाँ अंग्रेज़ी में दिए हैं और अर्थ कोष्ठक में है।

1. अपने Mac पर Proxy Workbench खोलें, बाईं ओर **Internet** (इंटरनेट) चुनें और **Connect** (कनेक्ट करें) दबाएँ।
2. **You are connected** (आप कनेक्ट हैं) या **On, without a server** (चालू है, बिना सर्वर) दिखने का इंतज़ार करें। डिफ़ॉल्ट **Browser and most programs** (ब्राउज़र और ज़्यादातर प्रोग्राम) मोड में Proxy Workbench आपकी चालू नेटवर्क सेवा पर macOS HTTP और HTTPS प्रॉक्सी सेट कर देता है, और Safari उसे अपने आप इस्तेमाल करता है ([Apple प्रॉक्सी सेटिंग](https://support.apple.com/guide/mac-help/mchlp2591/mac))।
3. अगर macOS नेटवर्क प्रॉक्सी सेटिंग बदलने के लिए आपका एडमिनिस्ट्रेटर पासवर्ड माँगे, तो सिस्टम विंडो में उसकी पुष्टि करें।
4. Safari खोलें और जाँचें कि साइटों को कौन-सा पता दिख रहा है ([स्पीड और पता जाँचें](check-connection.hi.md))। जब ऐप में **On, without a server** (चालू है, बिना सर्वर) लिखा हो, तब भी साइटों को आपका अपना पता ही दिखता है।
5. काम पूरा होने पर ऐप में या Mac में घड़ी के पास वाले मेन्यू बार से **Disconnect** (डिस्कनेक्ट करें) दबाएँ। Proxy Workbench पिछली macOS प्रॉक्सी सेटिंग वापस कर देता है।

अनजान लोगों के मुफ़्त सर्वरों से पासवर्ड न डालें और बैंक न खोलें ([यह कितना सुरक्षित है?](is-it-safe.hi.md))।

## काम न करे तो

- **Safari प्रॉक्सी को अनदेखा कर रहा है या आपका पुराना देश दिखा रहा है।** **System Settings → Apple Account → iCloud → Private Relay** में [iCloud Private Relay](https://support.apple.com/en-us/102602) जाँचें और Proxy Workbench इस्तेमाल करते समय उसे रोक दें, या [**Entire computer** (पूरा कंप्यूटर)](whole-computer.hi.md) चालू करें।
- **आप देखना चाहते हैं कि macOS ने क्या लागू किया है।** Safari में **Safari → Settings → Advanced → Proxies → Change Settings** खोलें ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac))।
- **कोई दूसरा VPN पहले से चालू है।** उसे बंद करें या [ब्राउज़ करते समय दूसरा VPN चालू रखें](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) देखें।
- **ऐप क्रैश होने के बाद इंटरनेट नहीं चल रहा।** Proxy Workbench को दोबारा खोलें ताकि वह सेटिंग वापस कर दे, या [VPN के बाद इंटरनेट ठीक करें](fix-internet.hi.md) देखें।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
