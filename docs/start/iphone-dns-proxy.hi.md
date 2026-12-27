---
layout: guide
lang: hi
title: "एक फ़ाइल में एन्क्रिप्टेड DNS और एक लाइन में Wi-Fi प्रॉक्सी"
description: "बिना ऐप वाले iPhone के लिए Proxy Workbench में क्या पहले से मौजूद है: एन्क्रिप्टेड DNS प्रोफ़ाइल और एक लाइन का स्वचालित Wi-Fi प्रॉक्सी।"
entrance: open
order: 14.6
---

# एक फ़ाइल में एन्क्रिप्टेड DNS और एक लाइन में Wi-Fi प्रॉक्सी

[अंग्रेज़ी](iphone-dns-proxy.hi.md)

ये दोनों विकल्प Proxy Workbench में पहले से हैं और उसी Wi-Fi पर मौजूद कंप्यूटर के ज़रिए काम करते हैं: एन्क्रिप्टेड DNS प्रोफ़ाइल टर्मिनल से मिलता है, और एक लाइन का Wi-Fi प्रॉक्सी सीधे कंप्यूटर ऐप के अंदर है। घर के Wi-Fi के बाहर इनमें से कोई भी पूरे VPN की जगह नहीं लेता।

## एक फ़ाइल में एन्क्रिप्टेड DNS (iOS 14 और नया)

`.mobileconfig` प्रोफ़ाइल DNS अनुरोधों को Cloudflare (`cloudflare`), Google (`google`), Quad9 (`quad9`) या AdGuard (`adguard`) के ज़रिए एन्क्रिप्ट करता है। यह VPN नहीं है: यह सिर्फ़ सामान्य ब्लॉक्स से DNS अनुरोध छिपाता है और आपका IP पता नहीं बदलता ([प्रॉक्सी, VPN, Tor या DNS](vpn-proxy-tor-dns.hi.md))।

1. कंप्यूटर के टर्मिनल में यह चलाएँ:

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   आप `cloudflare` की जगह `google`, `quad9` या `adguard` लिख सकते हैं।
2. उसी Wi-Fi पर iPhone कैमरे से QR कोड स्कैन करें और पेज को **Safari** में खोलें (दूसरे ब्राउज़र प्रोफ़ाइल इंस्टॉल नहीं करते)। आपके कंप्यूटर के सर्टिफ़िकेट की चेतावनी सामान्य है: पता मिलने पर ही आगे बढ़ें।
3. **Download the setting** (सेटिंग डाउनलोड करें) और **Allow** (अनुमति दें) पर टैप करें।
4. 8 मिनट के अंदर **Settings → Profile Downloaded** (सेटिंग्स → प्रोफ़ाइल डाउनलोड किया गया) खोलें और **Install** (इंस्टॉल करें) पर टैप करें ([Apple](https://support.apple.com/102400))।

बाद में प्रोफ़ाइल हटाने के लिए **Settings → General → VPN & Device Management** खोलें और **Remove Profile** (प्रोफ़ाइल हटाएँ) पर टैप करें ([Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web))। अभी वेबसाइट पर डेस्कटॉप बटन या सीधा `.mobileconfig` डाउनलोड नहीं है: फिलहाल यह सिर्फ़ टर्मिनल से चलता है। ज़्यादा जानकारी: [कंप्यूटर से फ़ोन कनेक्ट करें](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone)।

## Wi-Fi में एक लाइन का प्रॉक्सी

यह बिना iPhone पर कोई ऐप इंस्टॉल किए Safari और ज़्यादातर iPhone ऐप्स को आपके कंप्यूटर के Proxy Workbench कनेक्शन से भेजता है ([Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios))।

1. कंप्यूटर पर **Internet** (इंटरनेट) खोलें, **Connect** (कनेक्ट करें) दबाएँ और **You are connected** (आप कनेक्ट हैं) दिखने का इंतज़ार करें।
2. **All ways and settings** (सभी तरीके और सेटिंग) → **Connect a phone, a TV, a console or a router** (फ़ोन, टीवी, कंसोल या राउटर कनेक्ट करें) → **iPhone** → **Without apps, over this Wi-Fi** (बिना ऐप, इस Wi-Fi पर) दबाएँ। (टर्मिनल: `proxy-workbench unblock share --wifi`।)
3. iPhone पर QR कोड स्कैन करें और **Copy the address** (पता कॉपी करें) पर टैप करें।
4. **Settings → Wi-Fi** खोलें, अपने नेटवर्क के पास वाले “i” पर टैप करें, नीचे **Configure Proxy** (प्रॉक्सी कॉन्फ़िगर करें) खोलें, **Automatic** (स्वचालित) चुनें, **URL** में पता पेस्ट करें और **Save** (सहेजें) पर टैप करें।
5. फ़ोन के पेज पर वापस जाएँ और **Check** (जाँचें) पर टैप करें।

**सीमाएँ:** यह तभी काम करता है जब कंप्यूटर उसी Wi-Fi पर चालू रहे (पास में कंप्यूटर के बिना रिमोट एक लाइन का प्रॉक्सी नहीं है)। कॉल, गेम, मेल और कुछ मैसेंजर कंप्यूटर को छोड़कर सीधे जाते हैं। काम खत्म होने पर **Configure Proxy** को वापस **Off** (बंद) कर दें, वरना कंप्यूटर बंद रहने पर साइटें रुक जाएँगी। ज़्यादा जानकारी: [iPhone कनेक्ट करें: तीन तरीके](phone-iphone.hi.md)।

अगर आपका कंप्यूटर मुफ़्त सर्वर इस्तेमाल करता है, तो उन्हें अनजान लोग चलाते हैं और वे देख सकते हैं कि आप कौन-सी साइटें खोलते हैं। इनके ज़रिए पासवर्ड न डालें और अपना बैंक न खोलें।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
