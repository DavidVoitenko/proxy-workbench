---
layout: guide
lang: hi
title: "पूरा Linux एक ही पते से भेजें"
description: "ट्रायल और जाँच के साथ पूरे Linux सिस्टम को एक ही प्रॉक्सी या सर्वर पते से भेजें।"
entrance: expert
order: 36
---

# पूरा Linux एक ही पते से भेजें

[English](linux-whole-system.md)

ब्राउज़र की प्रॉक्सी सेटिंग के बाद भी टर्मिनल टूल, बैकग्राउंड सेवाएँ और कई Linux ऐप सीधे इंटरनेट पर जाते रहते हैं। आप एक तैयार कमांड और जाँच से पूरी Linux मशीन को एक पते से भेज सकते हैं।

पूरी सुरक्षा (`--device --kill-switch`) root के रूप में चलती है और इसके लिए Linux कर्नल 5.12 या नया चाहिए (ऑटोमैटिक शुरुआत के लिए `systemd` भी)। हर यूज़र की कुंजियाँ अलग रहती हैं, इसलिए हर चरण में `sudo` रखें।

कंप्यूटर का प्रोग्राम अभी हिंदी में उपलब्ध नहीं है और अंग्रेज़ी दिखाता है। इसलिए उसके बटनों के नाम यहाँ अंग्रेज़ी में दिए हैं और अर्थ कोष्ठक में है।

1. root के लिए Mihomo कंपोनेंट इंस्टॉल करें: `sudo proxy-workbench unblock install`।
2. अपना पता सहेजें (जैसे `socks5://user:pass@host:port`, `http://...` प्रॉक्सी, या `vless://...`, `wireguard://...` सर्वर लिंक): `sudo proxy-workbench unblock add` चलाएँ, लाइन पेस्ट करें और Ctrl+D दबाएँ। बिना स्कीम वाले सामान्य `host:port` प्रॉक्सी के लिए `--kind socks5` या `--kind http` जोड़ें।
3. पहले पाँच मिनट के ट्रायल से शुरू करें ताकि कनेक्शन कटने पर सब कुछ अपने आप पहले जैसा हो जाए:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   SSH पर ऐप खुद SSH पोर्ट खोजकर खुला रखता है। अगर वह पोर्ट न ढूँढ पाए तो `--open-port 22` जोड़ें। जाँच के बाद `--try-minutes 5` हटा दें (या सार्वजनिक सर्वरों के लिए `--own` की जगह `--auto --agree` लिखें)।
4. दूसरे टर्मिनल में स्थिति और बाहर दिखने वाला पता जाँचें:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. `Ctrl+C` या `sudo proxy-workbench unblock down` से डिस्कनेक्ट करें। Linux के साथ अपने आप शुरू करने के लिए:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

विंडो वाले Linux डेस्कटॉप पर इसके बजाय **Internet → All ways and settings → Entire computer** (इंटरनेट → सभी तरीके और सेटिंग → पूरा कंप्यूटर) चालू करें (इसके लिए `polkit`/`pkexec` चाहिए; देखें [चुनें कि VPN से क्या जाए](whole-computer.hi.md))।

## काम न करे तो

- **कोई दूसरा VPN (WireGuard, Tailscale) चालू है।** उस टनल को सुरक्षित रखने के लिए `--device` मना कर देता है; पहले उसे बंद करें या सीधे SSH से लॉग इन करें।
- **Root कहता है कि कोई कुंजी नहीं है।** बिना `sudo` के `add` चलाने पर कुंजियाँ आपके सामान्य यूज़र में सहेजी गईं; `sudo proxy-workbench unblock add` चलाएँ।
- **किसी इनकमिंग सेवा का पोर्ट खुला रहना चाहिए।** `--open-port PORT` जोड़ें (होस्ट के अपने TCP पोर्ट के लिए; किल स्विच Docker कंटेनरों को ब्लॉक रखता है)।
- **अधिक जानकारी।** देखें [बिना स्क्रीन वाला Linux सर्वर](../vpn/linux-server.md)।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
