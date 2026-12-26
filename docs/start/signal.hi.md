---
layout: guide
lang: hi
title: "Signal संदेश, कॉल और TLS प्रॉक्सी"
description: "VPN के ज़रिए Signal के संदेश और कॉल जोड़ें, या Signal TLS प्रॉक्सी लिंक डालें।"
entrance: open
order: 31
---

# Signal संदेश, कॉल और TLS प्रॉक्सी

[अंग्रेज़ी](signal.hi.md)

आपके नेटवर्क पर Signal संदेश नहीं भेज पाता या वॉइस और वीडियो कॉल कनेक्ट नहीं होते।

## क्या करें

कंप्यूटर का प्रोग्राम अभी हिंदी में उपलब्ध नहीं है और अंग्रेज़ी दिखाता है। इसलिए उसके बटनों के नाम यहाँ अंग्रेज़ी में दिए हैं और अर्थ कोष्ठक में है।

1. अगर आपके डिवाइस पर उपलब्ध हो, तो पहले Signal का इनबिल्ट सेंसरशिप बायपास (Signal Settings → Privacy → Advanced → Censorship circumvention) आज़माएँ।
2. कंप्यूटर पर Proxy Workbench खोलें, **Internet** (इंटरनेट) चुनें, **Connect** (कनेक्ट करें) दबाएँ और **Entire computer** (पूरा कंप्यूटर) चालू करें ([चुनें कि VPN से क्या जाए](whole-computer.hi.md)), ताकि Signal Desktop और UDP कॉल ट्रैफ़िक VPN से जाएँ।
3. अपने फ़ोन पर किसी भरोसेमंद व्यक्ति से मिला Signal प्रॉक्सी लिंक (`https://signal.tube/#...`) खोलें और Signal में पुष्टि करें ([Signal Proxy Support](https://support.signal.org/hc/articles/360056058012-Proxy-Support))।
4. किसी सर्वर पर अपना TLS प्रॉक्सी चलाने के लिए आधिकारिक [Signal-TLS-Proxy](https://github.com/signalapp/Signal-TLS-Proxy) गाइड देखें। Proxy Workbench अपने आप Signal TLS प्रॉक्सी सेटअप नहीं करता।

## Android फ़ोन पर

1. [Workbench VPN](phone-android.hi.md) खोलें, **किसलिए: सब कुछ** पर टैप करें और **कॉल** चुनें।
2. **कनेक्ट करें** पर टैप करें और अगर आवाज़ स्थिर न हो, तो **और** → **गेम और कॉल** देखें।

Signal संदेशों और कॉल को एंड-टू-एंड एन्क्रिप्ट करता है, इसलिए प्रॉक्सी या VPN सर्वर आपके संदेश नहीं पढ़ सकता, हालाँकि प्रॉक्सी को आपका IP पता दिखता है। Signal कॉल के लिए TCP 443 चाहिए और जब UDP (ग्रुप कॉल के लिए पोर्ट 3478 और 10000 समेत) खुला हो तो कॉल सबसे अच्छी चलती हैं ([Signal Support](https://support.signal.org/hc/articles/360056058012-Proxy-Support))।

## काम न करे तो

- संदेश चलते हैं, कॉल नहीं। हो सकता है सर्वर UDP ब्लॉक करता हो। कंप्यूटर पर **Another server** (दूसरा सर्वर) दबाएँ, या Android पर **गेम और कॉल** इस्तेमाल करें।
- Signal Desktop ऑफ़लाइन रहता है। जाँचें कि **Entire computer** (पूरा कंप्यूटर) चालू है या नहीं।
- TLS प्रॉक्सी लिंक कनेक्ट नहीं होता। जिसने यह दिया है उससे पूछें, या इसके बजाय VPN पर स्विच करें।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
