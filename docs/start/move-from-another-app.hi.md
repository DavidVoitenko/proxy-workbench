---
layout: guide
lang: hi
title: "किसी दूसरे VPN ऐप से स्विच करें"
description: "काम करने वाले सर्वर लिंक, सब्सक्रिप्शन और साइट अपवाद Proxy Workbench में लाएँ।"
entrance: both
order: 4.5
---

# किसी दूसरे VPN ऐप से स्विच करें

[English](move-from-another-app.md)

आप किसी दूसरे VPN या प्रॉक्सी ऐप से Proxy Workbench पर आ रहे हैं और कनेक्शन तोड़े बिना अपने सर्वर और साइट सूचियाँ साथ लाना चाहते हैं।

**क्या ट्रांसफ़र होता है:** लिंक (`vless://`, `vmess://`, Outline सहित `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`, AmneziaVPN का `vpn://`), `https://` सब्सक्रिप्शन, Clash/Mihomo YAML, sing-box JSON, Xray/V2Ray JSON, SIP008 JSON, WireGuard/AmneziaWG `.conf`, Base64 सूचियाँ और `.pwopen`।

**क्या ट्रांसफ़र नहीं होता:** OpenVPN (`.ovpn`), IKEv2, SoftEther और ऐसे बंद पेड VPN ऐप जो केवल ईमेल और पासवर्ड से लॉग इन करते हैं। अगर कोई प्रोवाइडर अपने अकाउंट पैनल में WireGuard `.conf` फ़ाइल देता है, तो आप उसे इंपोर्ट कर सकते हैं।

कंप्यूटर का प्रोग्राम अभी हिंदी में उपलब्ध नहीं है और अंग्रेज़ी दिखाता है। इसलिए उसके बटनों के नाम यहाँ अंग्रेज़ी में दिए हैं और अर्थ कोष्ठक में है।

1. अपने पुराने ऐप (जैसे Hiddify, v2rayN, Nekobox, Clash, Outline, WireGuard या AmneziaVPN) में सर्वर लिंक या सब्सक्रिप्शन URL कॉपी करें, या कॉन्फ़िग फ़ाइल एक्सपोर्ट करें। कुंजियों को निजी रखें।
2. पुराने VPN ऐप को डिस्कनेक्ट और बंद कर दें ताकि दोनों ऐप आपस में न टकराएँ ([किसी भी VPN को बंद या अनइंस्टॉल कैसे करें](turn-off-vpn.hi.md))।
3. Proxy Workbench खोलें, **Internet** (इंटरनेट) पर जाएँ और **I have my own proxy** (मेरे पास अपना प्रॉक्सी है) दबाएँ।
4. अपने लिंक या `https://` सब्सक्रिप्शन पेस्ट करें, या `.conf`, YAML या JSON फ़ाइल लोड करने के लिए **What else fits → Open the file** (और क्या काम करेगा → फ़ाइल खोलें) दबाएँ। Android पर **और → मेरा सर्वर या प्रॉक्सी** खोलें, फिर पेस्ट करें, **QR कोड स्कैन करें** या **फ़ाइल खोलें** चुनें।
5. **Check and connect** (जाँचें और कनेक्ट करें) दबाएँ। अगर आपके पास सीधे खुलने वाली साइटों के अपवाद थे (जैसे आपका बैंक), तो उन्हें **All ways and settings → Choose which sites go through the connection → Everything except** (सभी तरीके और सेटिंग → चुनें कि कौन-सी साइटें कनेक्शन से जाएँ → इन्हें छोड़कर सब) में जोड़ें ([चुनें कि VPN से क्या जाए](whole-computer.hi.md))।

## काम न करे तो

- **ऐप फ़ाइल को पहचान नहीं पाता।** हमारा इंजन `.ovpn`, IKEv2 और SoftEther कॉन्फ़िग सपोर्ट नहीं करता। जाँचें कि आपका प्रोवाइडर VLESS, Shadowsocks या WireGuard एक्सपोर्ट देता है या नहीं।
- **कोई सर्वर जवाब नहीं दे रहा।** पक्का करें कि पुराना VPN पूरी तरह बंद है और आपकी कुंजी एक्सपायर नहीं हुई है ([अपना सर्वर कनेक्ट करें](i-have-a-key.hi.md))।
- **खुद Proxy Workbench को दूसरे कंप्यूटर पर ले जाना हो।** इसके बजाय [नए कंप्यूटर पर ले जाएँ](new-computer.hi.md) देखें।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
