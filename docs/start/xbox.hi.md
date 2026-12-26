---
layout: guide
lang: hi
title: "VPN के ज़रिए Xbox: हॉटस्पॉट, केबल या राउटर"
description: "Xbox में प्रॉक्सी सेटिंग नहीं है। काम करने वाले तरीके: Windows हॉटस्पॉट, कंप्यूटर से केबल या राउटर।"
entrance: open
order: 19
---

# VPN के ज़रिए Xbox: हॉटस्पॉट, केबल या राउटर

[अंग्रेज़ी](xbox.hi.md)

Xbox Series X|S और Xbox One के नेटवर्क मेनू में प्रॉक्सी सेटिंग नहीं होती। Settings → General → Network settings → Advanced settings में सिर्फ़ IP, DNS, वैकल्पिक MAC पता, वैकल्पिक पोर्ट और QoS टैग होते हैं। आप फ़ोन या कंप्यूटर का पता और पोर्ट नहीं डाल सकते। पूरे कंप्यूटर के लिए VPN वाला Windows कंप्यूटर या राउटर इस्तेमाल करें।

**आपको क्या चाहिए:** एक Xbox Series X|S या Xbox One, और या तो Proxy Workbench चलाने वाला Windows कंप्यूटर या अपने सर्वर वाला राउटर।

**आपको यह बटन चाहिए: Entire computer (पूरा कंप्यूटर)**

## Windows कंप्यूटर पर मोबाइल हॉटस्पॉट

कंप्यूटर का प्रोग्राम अभी हिंदी में उपलब्ध नहीं है और अंग्रेज़ी दिखाता है। इसलिए उसके बटनों के नाम यहाँ अंग्रेज़ी में दिए हैं और अर्थ कोष्ठक में है।

1. Windows पर Proxy Workbench खोलें और बाईं ओर **Internet** (इंटरनेट) चुनें। ऐप अभी नहीं है? [इसे डाउनलोड करें](https://proxyworkbench.com/download.hi.html) और [सुरक्षित रूप से खोलें](../program/download-warnings.md#if-your-system-warns-about-a-download)। **Connect** (कनेक्ट करें) दबाएँ।
2. **All ways and settings** (सभी तरीके और सेटिंग) खोलें और **Entire computer** (पूरा कंप्यूटर) चालू करें। Windows अनुमति माँगे तो **Yes** (हाँ) दबाएँ और **All browsers and apps** (सभी ब्राउज़र और ऐप) का इंतज़ार करें। [चुनें कि VPN से क्या जाए](whole-computer.hi.md) देखें।
3. Windows में Settings → Network & internet → Mobile hotspot खोलें। शेयर करने के लिए इंटरनेट कनेक्शन चुनें, Wi-Fi चुनें, नेटवर्क नाम और पासवर्ड नोट करें और Mobile hotspot चालू करें।
4. Xbox पर Xbox बटन दबाएँ, Profile & system → Settings → General → Network settings खोलें और उस Windows Wi-Fi नेटवर्क से जुड़ें।

Windows के कुछ वर्ज़न पर Mobile hotspot VPN टनल के बजाय सीधे भौतिक Wi-Fi या Ethernet एडाप्टर को साझा कर देता है। जाँचें कि Xbox स्टोर या ऐप को VPN वाला देश दिख रहा है या नहीं; अगर Xbox पर अब भी आपका आम पता या क्षेत्र दिखे, तो नीचे दिया गया Ethernet केबल तरीका या राउटर इस्तेमाल करें।

## Windows कंप्यूटर से Ethernet केबल

1. Xbox को Ethernet केबल से Windows कंप्यूटर से जोड़ें। Proxy Workbench में **Entire computer** (पूरा कंप्यूटर) चालू रखें।
2. Windows पर Win+R दबाएँ, `ncpa.cpl` टाइप करें और Enter दबाएँ। सक्रिय VPN नेटवर्क एडाप्टर की Properties खोलें, Sharing टैब पर जाएँ, दूसरे नेटवर्क यूज़र को इस कंप्यूटर के इंटरनेट कनेक्शन के ज़रिए जुड़ने की अनुमति दें और Xbox से जुड़े Ethernet एडाप्टर को चुनें।
3. Xbox पर Profile & system → Settings → General → Network settings → Advanced settings खोलें। IP settings और DNS settings को Automatic पर रखें।

## राउटर

Xbox के लिए यह सबसे भरोसेमंद तरीका है और कंप्यूटर बंद रह सकता है। आपको [अपने सर्वर](i-have-a-key.hi.md) की ज़रूरत है। Proxy Workbench में **All ways and settings → Connect a phone, a TV, a console or a router** (सभी तरीके और सेटिंग → फ़ोन, टीवी, कंसोल या राउटर कनेक्ट करें) → **Router** (राउटर) खोलें और WireGuard या OpenClash के लिए फ़ाइल सेव करें। [टीवी, कंसोल या राउटर](tv-console-router.hi.md) और [राउटर सेटअप](../phone/other-devices.md#router) देखें।

अगर आपके पास Docker के साथ राउटर से Ethernet केबल द्वारा जुड़ा एक हमेशा चालू रहने वाला Linux कंप्यूटर है, तो आप [पूरे घर के लिए VPN](home-gateway.hi.md) भी इस्तेमाल कर सकते हैं: बिना राउटर बदले Xbox का IP, Gateway और DNS उस कंटेनर की ओर सेट करें। UDP पर ऑनलाइन गेम और वॉइस चैट के लिए मुफ़्त सर्वर से बेहतर आपका अपना सर्वर है।

## Xbox Cloud Gaming

[Microsoft की शर्तों](https://support.xbox.com/en-US/help/games-apps/cloud-gaming/getting-started-cloud-gaming) के अनुसार क्लाउड गेमिंग को कम से कम 20 Mbps डाउनलोड स्पीड (1080p के लिए 18 Mbps तक और 1440p के लिए 30 Mbps तक), कम लेटेंसी और Ethernet या 5 GHz Wi-Fi पर कम पैकेट लॉस चाहिए। कंप्यूटर पर [गति और पता](check-connection.hi.md) जाँचें; Android पर **और → गेम और कॉल** और **और → गति और पता** खोलें ([Android](phone-android.hi.md))। मुफ़्त सर्वर शायद ही स्थिर स्ट्रीम रख पाते हैं; [अपने सर्वर](i-have-a-key.hi.md) का इस्तेमाल करें।

## कैसे देखें कि यह काम कर रहा है

Xbox पर Test network connection चलाएँ और स्टोर या कोई वीडियो ऐप खोलें: उसे VPN का देश दिखना चाहिए।

## क्या VPN से जाता है और वापस कैसे बदलें

- Windows टनल या राउटर के ज़रिए स्टोर, वीडियो और डाउनलोड VPN का इस्तेमाल करते हैं; UDP पर ऑनलाइन गेम और वॉइस राउटर पर आपके अपने सर्वर के साथ सबसे अच्छा चलते हैं।
- काम पूरा होने पर Windows में Mobile hotspot या इंटरनेट शेयरिंग बंद कर दें और Xbox को अपने होम Wi-Fi से फिर से जोड़ दें।

## काम न करे तो

- **Xbox को आपका आम पता दिख रहा है।** Windows Mobile hotspot ने VPN को बायपास कर दिया: Ethernet केबल शेयरिंग या राउटर इस्तेमाल करें।
- **ऑनलाइन गेम या वॉइस चैट काम नहीं करता।** अक्सर मुफ़्त सर्वर पर UDP या NAT की दिक्कत होती है: दूसरा सर्वर आज़माएँ या राउटर पर अपना सर्वर लगाएँ।
- **केबल निकालने के बाद इंटरनेट नहीं है।** ऑटोमैटिक IP और DNS के साथ Xbox को होम Wi-Fi से फिर जोड़ें।

कुछ काम नहीं कर रहा? किसी AI से पूछें या [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर प्रोजेक्ट को लिखें।
