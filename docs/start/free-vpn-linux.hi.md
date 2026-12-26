---
layout: guide
lang: hi
title: "Linux के लिए बिना रजिस्ट्रेशन मुफ़्त VPN"
description: "प्रति-ऐप नियम और बिना स्क्रीन वाले सर्वर सपोर्ट के साथ AppImage, एक कमांड इंस्टॉल या CLI के ज़रिए Linux पर Proxy Workbench चलाएँ।"
entrance: open
order: 64
---

# Linux के लिए बिना रजिस्ट्रेशन मुफ़्त VPN

[English](free-vpn-linux.md)

Proxy Workbench Linux डेस्कटॉप और सर्वरों के लिए बिना खाते और बिना विज्ञापन वाला एक मुफ़्त, ओपन-सोर्स VPN (AGPL-3.0-only) है। अपने ब्राउज़र, एक प्रोग्राम या पूरी मशीन का ट्रैफ़िक भेजने के लिए AppImage, एक कमांड इंस्टॉलर या टर्मिनल CLI इस्तेमाल करें।

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.hi.html">Proxy Workbench डाउनलोड करें</a></p>

## Linux पर इंस्टॉल और कनेक्ट कैसे करें

कंप्यूटर का प्रोग्राम अभी अंग्रेज़ी में दिखता है, इसलिए उसके बटनों के नाम अंग्रेज़ी में हैं और अर्थ कोष्ठक में दिया है।

1. [डाउनलोड पेज](https://proxyworkbench.com/download.hi.html) से Linux AppImage डाउनलोड करें और `sha256sum 'FILE'` से उसकी जाँच करें। या एक कमांड से इंस्टॉल करें: `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([विवरण](connect.hi.md#one-command))।
2. अगर सीधे AppImage इस्तेमाल कर रहे हैं, तो `chmod u+x 'FILE'` चलाएँ और उसे खोलें। ऐप आपके ब्राउज़र में खुलता है।
3. बाईं ओर **Internet** (इंटरनेट) चुनें और **Connect** (कनेक्ट करें) दबाएँ।
4. मुफ़्त सर्वरों की पहली सूचना पढ़ें और **Got it, connect** (ठीक है, कनेक्ट करें) चुनें, या उनसे बचने के लिए **Only without other people’s servers** (केवल दूसरे लोगों के सर्वरों के बिना) चुनें।
5. टर्मिनल टूल और सिस्टम प्रॉक्सी अनदेखा करने वाले ऐप के लिए [**Entire computer** (पूरा कंप्यूटर)](whole-computer.hi.md) चालू करें और `polkit`/`pkexec` प्रॉम्प्ट को मंज़ूरी दें।

मुफ़्त सर्वर अनजान लोग चलाते हैं: इन पर पासवर्ड, बैंकिंग और काम की कुंजियाँ डालने से बचें ([यह कितना सुरक्षित है?](is-it-safe.hi.md))। अगर आपको WireGuard की डेस्कटॉप विंडो पसंद हो, तो देखें [विंडो के साथ Linux पर WireGuard](wireguard-linux-window.hi.md)।

## क्या यह बिना स्क्रीन वाले Linux सर्वर पर काम करता है?

हाँ। कर्नल 5.12 या नए पर `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` पूरे सर्वर को आपके पते से भेजता है और SSH पोर्ट को खुला रखता है। पूरे चरण और `systemd` सेटअप: [पूरा Linux एक पते से भेजें](linux-whole-system.hi.md)।

## क्या मैं सिर्फ़ एक Linux प्रोग्राम को VPN से भेज सकता हूँ?

हाँ। डेस्कटॉप ऐप में **Choose which sites go through the connection → Programs** (चुनें कि कौन-सी साइटें कनेक्शन से जाएँ → प्रोग्राम) के नीचे **Only these programs through the VPN** (सिर्फ़ ये प्रोग्राम VPN से) चुनें और **Entire computer** (पूरा कंप्यूटर) चालू करें। टर्मिनल में `--device --only-app /path/to/program` दें ([विवरण](whole-computer.hi.md#सिर्फ़-कुछ-प्रोग्राम))।

## Proxy Workbench को साफ़ तरीके से अनइंस्टॉल कैसे करूँ?

`curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` चलाएँ; यह आपकी सिस्टम प्रॉक्सी सेटिंग वापस लाकर डेटा सुरक्षित रखते हुए ऐप हटा देता है। अगर कुछ हाथ से हटाना पड़े तो देखें [ऐप हटाएँ](remove-the-app.hi.md)।

## काम न करे तो

- **Entire computer स्विच छिपा है।** `polkit` (कुछ डिस्ट्रीब्यूशन में `pkexec`) इंस्टॉल करें और ऐप रीस्टार्ट करें।
- **दूसरा VPN (WireGuard, Tailscale) चालू है।** `--device` उसे बदलने से मना करता है; पहले उसे डिस्कनेक्ट करें या सिर्फ़ ब्राउज़र मोड इस्तेमाल करें।
- **AppImage शुरू नहीं होता।** `chmod u+x 'FILE'` जाँचें और देखें कि सिस्टम FUSE सपोर्ट करता है या नहीं, या टर्मिनल CLI आज़माएँ।
- **मुफ़्त सर्वर बार-बार कटते हैं।** रोज़ के सर्वरों या काम की मशीनों के लिए [आपका अपना सर्वर](own-server.hi.md) ज़्यादा स्थिर है।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
