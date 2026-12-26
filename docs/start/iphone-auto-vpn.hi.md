---
layout: guide
lang: hi
title: "iPhone पर अपने आप VPN चालू करना: अनजान Wi-Fi और चुने हुए ऐप"
description: "Shortcuts, Connect On Demand और हमारे कॉन्फ़िगरेशन प्रोफ़ाइल जेनरेटर के सहारे iPhone पर VPN अपने आप कैसे चालू करें।"
entrance: open
order: 14.1
---

# iPhone पर अपने आप VPN चालू करना: अनजान Wi-Fi और चुने हुए ऐप

[अंग्रेज़ी](iphone-auto-vpn.hi.md)

बिना कंप्यूटर के, Apple के **Shortcuts** (शॉर्टकट्स) ऐप ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) और [Karing](https://apps.apple.com/app/id6472431552) की मदद से जब आप कोई चुना हुआ ऐप खोलते हैं या घर का Wi-Fi छोड़ते हैं, तो आपका iPhone अपने आप VPN चालू कर सकता है। VPN को लगातार चालू रखने के लिए iOS **Connect On Demand** ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)) इस्तेमाल करें।

## चुने हुए ऐप के साथ

Hiddify में बाहर से अपना टनल शुरू करने वाला कोई Shortcuts एक्शन नहीं है, इसलिए **Karing** इस्तेमाल करें। पहले Karing के अंदर एक बार हाथ से कनेक्ट करें ताकि iOS VPN कॉन्फ़िगरेशन सहेज ले।

1. **Shortcuts** खोलें और **Automation** (ऑटोमेशन) टैब पर जाएँ।
2. **+** पर टैप करें और **App** चुनें।
3. अपनी पसंद का ऐप चुनें, **Is Opened** (खोला जाता है) रहने दें, **Run Immediately** (तुरंत चलाएँ) चुनें और **Next** (अगला) पर टैप करें।
4. **New Blank Automation** (नया खाली ऑटोमेशन) पर टैप करें, **Karing** खोजें, उसका VPN टॉगल एक्शन जोड़ें और **ON** चालू कर दें।
5. **Done** (हो गया) पर टैप करें। ऐप बंद करने पर VPN बंद करने के लिए, **Is Closed** (बंद होता है) और स्विच बंद रखकर दूसरा ऑटोमेशन बनाएँ।

कुछ iOS वर्शन पर Karing का Shortcuts टॉगल स्थिति अपडेट नहीं कर पाता: ऐसा हो तो सीधे Karing के अंदर ढाल पर टैप करें।

## अनजान Wi-Fi पर

Shortcuts किसी भी अनजान Wi-Fi के बजाय नाम वाले नेटवर्क पर चलता है, इसलिए अपने होम नेटवर्क को चुनें:

1. **Shortcuts** में **Automation → + → Wi-Fi** ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) खोलें।
2. अपना होम नेटवर्क चुनें, उससे डिस्कनेक्ट होने वाला विकल्प चुनें, **Run Immediately** (तुरंत चलाएँ) चुनें और VPN चालू करने के लिए **Karing** एक्शन जोड़ें।
3. दूसरा ऑटोमेशन बनाएँ जो आपके होम नेटवर्क से जुड़ने पर **Karing** बंद कर दे।

VPN को हर समय कनेक्ट रखने के लिए **Settings → VPN** खोलें, **Karing** के पास वाले “i” पर टैप करें और **Connect On Demand** चालू करें (या Karing के अंदर **Always keep connected**)।

अगर VPN अपने आप चालू होता रहता है और आप इसे रोकना चाहते हैं, तो [कोई भी VPN बंद करें या हटाएँ](turn-off-vpn.hi.md) देखें।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
