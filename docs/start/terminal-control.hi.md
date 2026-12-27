---
layout: guide
lang: hi
title: "टर्मिनल से Proxy Workbench चलाएँ"
description: "ऐप की विंडो खोले बिना कनेक्ट करें, स्थिति और साइटें जाँचें और डिस्कनेक्ट करें।"
entrance: expert
order: 35
---

# टर्मिनल से Proxy Workbench चलाएँ

[अंग्रेज़ी](terminal-control.hi.md)

आप बिना विंडो खोले टर्मिनल से कनेक्ट करना, यह जाँचना कि कोई साइट खुलती है या नहीं, और डिस्कनेक्ट करना चाहते हैं, या पहले से चल रहे कनेक्शन को नियंत्रित करना चाहते हैं।

Python पैकेज के साथ कमांड `proxy-workbench` है। Windows इंस्टॉलर के साथ यह `proxy-workbench-cli` है।

1. अगर कनेक्शन कंपोनेंट नहीं है, तो उसे एक बार इंस्टॉल करें: `proxy-workbench unblock install`। अगर डाउनलोड ब्लॉक है, तो पहले से सेव की गई Mihomo आर्काइव या `.pwopen` फ़ाइल को `--file FILE` के साथ दें।
2. वैकल्पिक: अपनी खुद की की या प्रॉक्सी `proxy-workbench unblock add` से सेव करें (लाइन पेस्ट करें और Ctrl+D दबाएँ) या `proxy-workbench unblock add --file FILE` चलाएँ। ऑटोमैटिक मोड के लिए यह चरण छोड़ दें।
3. कनेक्ट करें और इस टर्मिनल को खुला रखें:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   बिना पूछे सार्वजनिक सर्वरों की अनुमति देने के लिए `--agree` जोड़ें, या सिर्फ़ अपनी की के लिए `--own` इस्तेमाल करें। सिर्फ़ लोकल `127.0.0.1:PORT` प्रॉक्सी (HTTP और SOCKS5) पाने के लिए `--system-proxy` हटा दें। पाँच मिनट बाद अपने आप डिस्कनेक्ट करने के लिए `--try-minutes 5` जोड़ें।
4. दूसरे टर्मिनल में स्थिति और साइटें जाँचें:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   बिना किसी साइट के नाम के `check` AI सेवाओं की जाँच करता है।
5. पहले टर्मिनल में `Ctrl+C` दबाकर डिस्कनेक्ट करें, या दूसरे टर्मिनल से `proxy-workbench unblock down` चलाएँ।
6. स्क्रिप्ट के लिए `up`, `status`, `check` या `down` में `--json` जोड़ें।

## काम न करे तो

- **कंपोनेंट मौजूद नहीं है (`core_missing`)।** पहले `proxy-workbench unblock install` चलाएँ, या `up` में `--archive FILE` जोड़ें।
- **कोई की सेव नहीं है।** `proxy-workbench unblock add` चलाएँ या `up` में `--auto --agree` दें।
- **दूसरे टर्मिनल को कनेक्शन नहीं दिख रहा।** दोनों कमांड में एक ही `--data FOLDER` दें।
- **क्रैश के बाद नेटवर्क सेटिंग बदली रह गई हैं।** `proxy-workbench unblock recover` चलाएँ।
- **और विकल्प।** देखें [कनेक्शन के बारे में सब कुछ](../vpn/connection-control.md) और [बिना स्क्रीन वाला Linux सर्वर](../vpn/linux-server.md)।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
