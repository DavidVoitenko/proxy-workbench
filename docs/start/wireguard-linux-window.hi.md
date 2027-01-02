---
layout: guide
lang: hi
title: "Linux पर विंडो के साथ WireGuard"
description: "Linux पर Proxy Workbench विंडो में अपनी WireGuard या AmneziaWG .conf फ़ाइल कनेक्ट करें।"
entrance: expert
order: 37
---

# Linux पर विंडो के साथ WireGuard

[अंग्रेज़ी](wireguard-linux-window.hi.md)

आपके पास Linux पर एक WireGuard `.conf` फ़ाइल है और आप हाथ से `wg-quick` चलाने के बजाय Proxy Workbench विंडो से कनेक्ट करना चाहते हैं।

Proxy Workbench पहले से Linux पर `.conf` फ़ाइल इस्तेमाल करने के दो तरीके सपोर्ट करता है: **इंटरनेट** विंडो में उसे पेस्ट करना (यह WireGuard और AmneziaWG दोनों को सपोर्ट करता है), या NetworkManager में अस्थायी प्रोफ़ाइल रजिस्टर करना।

1. Linux पर Proxy Workbench खोलें और बाईं ओर **इंटरनेट** चुनें। ऐप अभी नहीं है? [इसे डाउनलोड करें](https://proxyworkbench.com/download.hi.html) और [सुरक्षित रूप से खोलें](../program/download-warnings.md#if-your-system-warns-about-a-download)।
2. अपनी `.conf` फ़ाइल को किसी टेक्स्ट एडिटर में खोलें और पूरा कंटेंट कॉपी करें (`[Interface]` और `[Peer]` दोनों)। अगर आप टर्मिनल से एक बार फ़ाइल पढ़वाना पसंद करते हैं, तो `proxy-workbench unblock add --file tunnel.conf` चलाएँ और चरण 3 छोड़ दें।
3. **मेरे पास अपना प्रॉक्सी है** दबाएँ, फ़ील्ड में कंटेंट पेस्ट करें और **जाँचें और कनेक्ट करें** दबाएँ।
4. **आप कनेक्ट हैं** दिखने का इंतज़ार करें। ब्राउज़र से बाहर के ऐप भी WireGuard से भेजने के लिए **सभी तरीके और सेटिंग्स** खोलें और **पूरा कंप्यूटर** चालू करें (देखें [चुनें कि VPN से क्या जाएगा](whole-computer.hi.md))।
5. अपना सामान्य इंटरनेट वापस लाने के लिए **डिस्कनेक्ट करें** दबाएँ।

## मूल NetworkManager मोड (कुंजी पेस्ट किए बिना)

अगर आप कुंजी को टेक्स्ट बॉक्स में पेस्ट किए बिना Linux NetworkManager से टनल चलाना चाहते हैं, तो Desktop को `PROXY_WORKBENCH_HOST_VPN=1` के साथ शुरू करें (इसके लिए NetworkManager, `nmcli`, JSON के साथ `busctl` और PyGObject चाहिए)। गेटवे के लिए LAN एक्सेस बंद करें, **गेटवे → अस्थायी WireGuard** खोलें, अपनी `.conf` फ़ाइल का पूरा पथ डालें (अनुमतियाँ `0400` या `0600`), फिर **रजिस्ट्रेशन की जाँच करें → प्रोफ़ाइल रजिस्टर करें** और **कनेक्शन का प्रीव्यू देखें → VPN कनेक्ट करें** दबाएँ। पूरी ज़रूरतें: [WireGuard प्रोफ़ाइल गाइड](../vpn/wireguard-profile.md) (रूसी में)।

## काम न करे तो

- **टेक्स्ट पहचाना नहीं जा रहा।** पक्का करें कि आपने `[Interface]` (`PrivateKey`, `Address`) और `[Peer]` (`PublicKey`, `Endpoint`) दोनों को पूरा कॉपी किया है।
- **Linux पर पूरा कंप्यूटर छिपा हुआ है।** `polkit` (`pkexec`) इंस्टॉल करें और Proxy Workbench फिर से चालू करें।
- **अस्थायी WireGuard फ़ाइल को मना कर रहा है।** `chmod 600 file.conf` चलाएँ, LAN गेटवे एक्सेस बंद करें, और `PreUp`/`PostUp` कमांड या AmneziaWG फ़ील्ड हटा दें। AmneziaWG के लिए ऊपर दिए गए **इंटरनेट** टैब के चरण इस्तेमाल करें।
- **कुंजी को निजी रखना ज़रूरी है।** कभी किसी `.conf` फ़ाइल या उसकी कुंजी को चैट या सार्वजनिक रिपोर्ट में न भेजें।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
