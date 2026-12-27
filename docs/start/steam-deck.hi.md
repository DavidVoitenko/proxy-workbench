---
layout: guide
lang: hi
title: "Steam Deck: पहला अपडेट और Gaming Mode में VPN"
description: "नए Steam Deck को VPN नेटवर्क पर अपडेट करें और SteamOS बदले बिना Gaming Mode में WireGuard VPN चालू रखें।"
entrance: open
order: 19.5
---

# Steam Deck: पहला अपडेट और Gaming Mode में VPN

[अंग्रेज़ी](steam-deck.hi.md)

एक नया Steam Deck किसी प्रतिबंधित नेटवर्क में अपना पहला अपडेट डाउनलोड नहीं कर पा रहा है, या Gaming Mode पर लौटने पर आपका VPN बंद हो जाता है।

## पहला लॉन्च और अपडेट

शुरुआती सेटअप स्क्रीन पर प्रॉक्सी भरने की जगह नहीं होती, और सामान्य Android हॉटस्पॉट VPN को छोड़ देता है। Steam Deck को ऐसे नेटवर्क से जोड़ें जिसमें पहले से VPN चल रहा हो:

- [अपने सर्वर वाला राउटर](home-router.hi.md), या [Linux पर होम गेटवे](home-gateway.hi.md)।
- एक Windows कंप्यूटर जिस पर **Entire computer** (पूरा कंप्यूटर) के साथ Proxy Workbench चल रहा हो और हॉटस्पॉट के लिए इंटरनेट शेयरिंग सेटअप हो (देखें [Xbox](xbox.hi.md))।

[Valve की गाइड](https://help.steampowered.com/en/faqs/view/69E3-14AF-9764-4C28) के अनुसार, LCD मॉडल बैटरी स्टोरेज मोड में आते हैं: Deck चालू करने से पहले कुछ देर के लिए चार्जर लगाएँ।

## Gaming Mode में VPN

Desktop Mode में WireGuard प्रोफ़ाइल जोड़ने से यह NetworkManager के अंदर रहता है और रीड-ओनली SteamOS सिस्टम फ़ाइलें नहीं बदलता ([Steam Deck Desktop FAQ](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C)):

1. STEAM → Power → Switch to Desktop दबाएँ (दायाँ ट्रैकपैड माउस चलाता है; STEAM + X कीबोर्ड खोलता है)।
2. [अपने सर्वर](i-have-a-key.hi.md) के लिए WireGuard `.conf` फ़ाइल सहेजें और उसे Steam Deck पर कॉपी करें।
3. System Settings → Connections (या Network) → + → Import VPN connection खोलें, `.conf` फ़ाइल चुनें और सहेजें।
4. नए VPN कनेक्शन पर Connect क्लिक करें और ब्राउज़र में कोई साइट खोलकर जाँचें।
5. डेस्कटॉप पर Return to Gaming Mode पर डबल-क्लिक करें। मोड बदलने के बाद जाँच लें कि VPN अब भी चालू है। यह मानकर न चलें कि वह स्लीप या रीस्टार्ट के बाद भी चालू रहेगा। इसे बंद करने के लिए Desktop Mode में वापस जाकर डिस्कनेक्ट करें।

अपने सर्वर के बिना आप Desktop Mode नेटवर्क सेटिंग्स में मैन्युअल HTTP/HTTPS प्रॉक्सी सेट कर सकते हैं। इसके लिए [Android पर VPN साझा करें](share-from-phone.hi.md) या कंप्यूटर से मिले **पता** और **पोर्ट** भरें। सिर्फ़ वे ऐप जो प्रॉक्सी इस्तेमाल करते हैं, उससे TCP ट्रैफ़िक भेजते हैं। UDP वाले ऑनलाइन गेम आपका पता दिखा सकते हैं।

## काम न करे तो

- स्लीप या अपडेट के बाद VPN गायब हो गया। Desktop Mode में जाएँ और सहेजी हुई WireGuard प्रोफ़ाइल फिर कनेक्ट करें। `pacman` से VPN टूल इंस्टॉल न करें, क्योंकि SteamOS अपडेट सिस्टम स्तर के बदलाव मिटा देते हैं।
- शेयरिंग बंद करने के बाद इंटरनेट नहीं है। Desktop Mode नेटवर्क सेटिंग्स में मैन्युअल प्रॉक्सी बंद कर दें।
- पहला अपडेट अटक गया। VPN वाले राउटर से जुड़ा वायर्ड Ethernet अडैप्टर या कोई नज़दीकी सर्वर आज़माएँ।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
