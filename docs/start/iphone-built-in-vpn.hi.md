---
layout: guide
lang: hi
title: "iPhone का इनबिल्ट VPN: यह क्या कर सकता है और क्या नहीं"
description: "iPhone सेटिंग आपके अपने IKEv2 सर्वर को क्यों स्वीकार करती है, पर VLESS, WireGuard या खुली सर्वर सूचियों को नहीं।"
entrance: open
order: 14.9
---

# iPhone का इनबिल्ट VPN: यह क्या कर सकता है और क्या नहीं

[English](iphone-built-in-vpn.md)

आप App Store से कोई ऐप इंस्टॉल किए बिना, केवल Apple के इनबिल्ट **Settings → VPN** या `.mobileconfig` प्रोफ़ाइल से iPhone पर VPN चलाना चाहते हैं।

## VPN Gate

ये सर्वर अनजान लोग चलाते हैं। वे साइटों के पते देख और दर्ज कर सकते हैं। L2TP/IPsec में पुरानी एन्क्रिप्शन तकनीक और सभी को मालूम साझा कुंजी इस्तेमाल होती है।

[ऐप और App Store के बिना](https://proxyworkbench.com/iphone.hi.html#builtin) · पिछली जाँच देखें

तारीख देखें। सूची अपने आप अपडेट नहीं होती। Safari में प्रोफ़ाइल डाउनलोड करके खोलें और अनुमति दें। सेटिंग्स में डाउनलोड की गई प्रोफ़ाइल खोलें। इस पर हस्ताक्षर नहीं हैं। इंस्टॉल करने से पहले देखें कि इसमें सिर्फ़ VPN Gate कनेक्शन हों, कोई प्रमाणपत्र या डिवाइस प्रबंधन न हो।

सामान्य → VPN और डिवाइस प्रबंधन → VPN में सर्वर चुनकर VPN चालू करें। कनेक्शन टूटने पर डेटा VPN के बिना जा सकता है। खुद दूसरा सर्वर चुनें। सभी कनेक्शन हटाने के लिए Proxy Workbench · VPN Gate खोलें और प्रोफ़ाइल हटाएँ पर टैप करें।

[VPN Gate](https://www.vpngate.net/en/) पर L2TP/IPsec सर्वर चुनें और उसे चलाने वाले की शर्तें पढ़ें। VPN सूची में L2TP कॉन्फ़िगरेशन जोड़ें। सर्वर का पता और [लॉगिन की जानकारी](https://www.vpngate.net/en/howto_l2tp.aspx) भरें। चुनें कि सारा डेटा VPN से भेजना है या नहीं और सेटिंग्स सेव करें।

## IKEv2

- **यह क्या कर सकता है:** हाथ से या `.mobileconfig` प्रोफ़ाइल से जोड़े गए **आपके अपने IKEv2 सर्वर** (जैसे strongSwan) से कनेक्ट कर सकता है, जिसमें आधुनिक एन्क्रिप्शन (जैसे AES-256-GCM और SHA2-256), यूज़रनेम और पासवर्ड (EAP), सर्टिफिकेट या साझा सीक्रेट, MOBIKE और On-Demand नियम शामिल हैं। iPhone एन्क्रिप्टेड DNS के लिए भी `.mobileconfig` प्रोफ़ाइल स्वीकार करता है (`proxy-workbench unblock share --dns`), हालाँकि केवल DNS अपने आप में VPN नहीं है।
- **यह क्या नहीं कर सकता:** Apple का इनबिल्ट क्लाइंट `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` या `WireGuard` को सपोर्ट नहीं करता।

1. अगर आपका अपना IKEv2 सर्वर पहले से है, तो **Settings → General → VPN & Device Management → VPN → Add VPN Configuration** खोलें, **IKEv2** चुनें, Server, Remote ID, Local ID और लॉगिन या सर्टिफिकेट डालकर इसे चालू करें।
2. अगर आपका IKEv2 सर्वर `.mobileconfig` फ़ाइल देता है, तो उसे **Safari** में खोलें (बाकी ब्राउज़र सिर्फ़ फ़ाइल सहेजते हैं), **Allow** पर टैप करें और 8 मिनट के अंदर **Settings → Profile Downloaded → Install** खोलें ([Apple](https://support.apple.com/102400))।
3. बिना कंप्यूटर के iPhone पर हमारी खुली सर्वर सूची या VLESS, Trojan, Shadowsocks या WireGuard कुंजी इस्तेमाल करने के लिए App Store से एक मुफ़्त ऐप इंस्टॉल करें: देखें [आपका iPhone: एक सही तरीका](iphone.hi.md) और [iPhone के लिए पाँच मुफ़्त ऐप](iphone-apps.hi.md)।
4. अगर आप ऐप इंस्टॉल नहीं कर सकते और उसी Wi-Fi पर कंप्यूटर है, तो एक लाइन वाले Wi-Fi प्रॉक्सी या एन्क्रिप्टेड DNS प्रोफ़ाइल का इस्तेमाल करें: देखें [एन्क्रिप्टेड DNS और Wi-Fi प्रॉक्सी](iphone-dns-proxy.hi.md)।

## काम न करे तो

- **इनबिल्ट IKEv2 Connecting पर अटका रहता है या कट जाता है।** नेटवर्क IKEv2 (UDP 500/4500) को ब्लॉक कर रहा होगा, या सर्वर पुराने एल्गोरिथ्म इस्तेमाल करता है जिन्हें नए iOS वर्शन ने बंद कर दिया है। [Hiddify या Karing](iphone.hi.md) में ट्रैफ़िक छिपाने वाले प्रोटोकॉल पर जाएँ।
- **डाउनलोड की गई `.mobileconfig` फ़ाइल गायब हो गई।** इसे 8 मिनट के अंदर **Settings → Profile Downloaded** में इंस्टॉल करें। पुराने प्रोफ़ाइल **Settings → General → VPN & Device Management** से हटाएँ।
- **समझ नहीं आ रहा कि आपके iPhone के लिए कौन-सा विकल्प सही है।** [आपका iPhone: एक सही तरीका](iphone.hi.md) में तीन छोटे सवालों के जवाब दें।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
