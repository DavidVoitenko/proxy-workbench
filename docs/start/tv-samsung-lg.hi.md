---
layout: guide
lang: hi
title: "VPN के ज़रिए Samsung और LG टीवी"
description: "Tizen या webOS पर हमारा VPN ऐप इंस्टॉल नहीं होता। होम गेटवे, या टीवी के पास रखे कंप्यूटर या फ़ोन का इस्तेमाल करें।"
entrance: open
order: 20.3
---

# VPN के ज़रिए Samsung और LG टीवी

[अंग्रेज़ी](tv-samsung-lg.hi.md)

Samsung टीवी Tizen पर चलते हैं और LG टीवी webOS पर। उन पर हमारा ऐप इंस्टॉल नहीं हो सकता। उनकी नेटवर्क सेटिंग में आप पता, मास्क, गेटवे और DNS टाइप कर सकते हैं ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/), [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)), लेकिन उनमें HTTP प्रॉक्सी का मेनू नहीं होता, इसलिए हमारे प्रोग्राम का पता और पोर्ट वहाँ नहीं डाले जा सकते।

## होम गेटवे के ज़रिए

**आपको क्या चाहिए:** एक Linux कंप्यूटर जो हमेशा चालू रहे और राउटर से केबल द्वारा जुड़ा हो। पहले [गेटवे सेट अप करें](home-gateway.hi.md); वह टीवी के लिए चार नंबर दिखाता है।

1. Samsung: Settings → General (या Connection) → Network → Network Status → IP Settings खोलें। IP setting और DNS setting को Enter manually पर सेट करें।
2. webOS 6 या नए वाले LG: All Settings → General → Network खोलें, वायर्ड या Wi-Fi कनेक्शन चुनें, फिर Edit दबाएँ (Wi-Fi के लिए: Advanced Wi-Fi Settings)। Set Automatically बंद कर दें। पुराने मॉडल पर All Settings → Network या Connection से शुरू करें।
3. गेटवे से मिले IP पता, सबनेट मास्क, गेटवे और DNS टाइप करें और कनेक्ट करें।
4. वापस पहले जैसा करने के लिए सब कुछ फिर से ऑटोमैटिक पर सेट कर दें।

राउटर में [IPv6 भी जाँचें](home-gateway.hi.md#ipv6-जाँचें), वरना कुछ ट्रैफ़िक VPN के बाहर से जाएगा।

<a id="through-a-windows-computer"></a>

## Windows कंप्यूटर के ज़रिए

कंप्यूटर का प्रोग्राम अभी हिंदी में उपलब्ध नहीं है और अंग्रेज़ी दिखाता है। इसलिए उसके बटनों के नाम यहाँ अंग्रेज़ी में दिए हैं और अर्थ कोष्ठक में है।

टीवी खुद कंप्यूटर के Wi-Fi से जुड़ता है।

1. Proxy Workbench में **Internet** (इंटरनेट) चुनें, **Connect** (कनेक्ट करें) दबाएँ, **All ways and settings** (सभी तरीके और सेटिंग) खोलें और **Entire computer** (पूरा कंप्यूटर) चालू करें। Windows के पूछने पर **Yes** (हाँ) दबाएँ।
2. Windows में Settings → Network & internet → Mobile hotspot खोलें और इसे चालू करें।
3. टीवी पर उस Wi-Fi नेटवर्क से जुड़ें।

Windows के कुछ वर्ज़न साधारण कनेक्शन को VPN के बाहर से साझा कर देते हैं। अगर टीवी पर अब भी आपका आम देश दिख रहा है, तो गेटवे या [कंप्यूटर से केबल](xbox.hi.md#windows-कंप्यूटर-से-ethernet-केबल) इस्तेमाल करें।

## कंप्यूटर या फ़ोन की स्क्रीन दिखाएँ

तब वीडियो आपके डिवाइस पर उसके VPN के ज़रिए चलता है और टीवी सिर्फ़ तस्वीर दिखाता है।

- कंप्यूटर से HDMI केबल सबसे आसान तरीका है।
- बिना केबल के: Windows से [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display) दबाएँ, Mac से [स्क्रीन मिररिंग](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac) इस्तेमाल करें, फ़ोन से [Samsung मिररिंग](https://www.samsung.com/us/support/answer/ANS10001896/) या [LG मिररिंग](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809) इस्तेमाल करें। हर मॉडल इन सभी को सपोर्ट नहीं करता।
- पूरी स्क्रीन मिरर करें। वीडियो के अंदर वाला कास्ट बटन दबाने पर टीवी खुद ही वीडियो लोड करता है, VPN के बाहर से।
- अगर मिररिंग में VPN सेटिंग की त्रुटि दिखे, तो Samsung VPN बंद करने की सलाह देता है। उस स्थिति में केबल इस्तेमाल करें। कुछ सशुल्क सेवाएँ मिररिंग की अनुमति नहीं देतीं।

फ़ोन हॉटस्पॉट मदद नहीं करता: हमारा फ़ोन ऐप VPN को पते और पोर्ट से साझा करता है, और इन टीवी में उन्हें डालने की कोई जगह नहीं है।

कुछ काम नहीं कर रहा? किसी AI से पूछें या [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर प्रोजेक्ट को लिखें।
