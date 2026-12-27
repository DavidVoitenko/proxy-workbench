---
layout: guide
lang: hi
title: "किसी भी VPN को कैसे बंद करें या हटाएँ"
description: "iPhone, Android, Windows या Mac पर VPN बंद करें या हटाएँ, और इंटरनेट जाने पर उसे वापस लाएँ।"
entrance: both
order: 6
---

# किसी भी VPN को कैसे बंद करें या हटाएँ

[अंग्रेज़ी](turn-off-vpn.hi.md)

VPN बंद करने पर वह डिवाइस पर बना रहता है। हटाने पर वह मिट जाता है। पेड प्लान दोनों ही स्थितियों में चलता रहता है: देखें [इसे कैसे रद्द करें](cancel-vpn-subscription.hi.md)। क्या डिवाइस आपके दफ़्तर या स्कूल का है? पहले उसकी देखभाल करने वालों से पूछें।

## iPhone और iPad

1. **Settings → General → VPN & Device Management** खोलें।
2. VPN बंद करने के लिए उसे वहीं से डिस्कनेक्ट करें।
3. इसे हटाने के लिए उसके पास बने “i” पर टैप करें, फिर **Delete VPN** पर टैप करें और पुष्टि करें ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web))।
4. VPN के ऐप को भी हटाएँ: उसके आइकन को दबाकर रखें, **Remove App** चुनें और हटा दें ([Apple](https://support.apple.com/en-us/101550))।

## iPhone पर VPN अपने आप चालू हो जाता है

- **Connect On Demand.** VPN के पास बने “i” पर टैप करें। अगर **Connect On Demand** दिखे, तो उसे बंद कर दें।
- **ऐप.** कोई VPN ऐप उसे फिर से जोड़ सकता है। उसके अंदर ऑटो कनेक्ट बंद कर दें, या ऐप हटा दें।
- **प्रोफ़ाइल.** **Settings → General → VPN & Device Management** में उस प्रोफ़ाइल पर टैप करें जो नहीं चाहिए, फिर **Delete Profile** दबाएँ और iPhone रीस्टार्ट करें। प्रोफ़ाइल के साथ आई सेटिंग्स और ऐप भी हट जाते हैं ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web))।

## Android

1. **सेटिंग्स → नेटवर्क और इंटरनेट → VPN** खोलें। अलग फ़ोनों में नाम थोड़े अलग हो सकते हैं: अगर न मिले, तो सेटिंग्स में “VPN” खोजें।
2. VPN के पास बने गियर पर टैप करें। VPN बंद कर दें। क्या **Always-on VPN** (हमेशा चालू VPN) ऑन है? उसे भी बंद कर दें।
3. इसे हटाने के लिए **Forget** (हटाएँ) पर टैप करें ([Google](https://support.google.com/android/answer/9089766))।
4. क्या यह किसी ऐप के साथ आया था? **Google Play** में अपनी प्रोफ़ाइल फ़ोटो, **Manage apps & devices**, **Manage** पर टैप करें, ऐप चुनें और **Uninstall** पर टैप करें ([Google](https://support.google.com/googleplay/answer/13627402))।

## Windows

1. इसे बंद करने के लिए टास्कबार पर नेटवर्क आइकन चुनें और VPN बंद कर दें। यही VPN **सेटिंग्स → नेटवर्क और इंटरनेट → VPN** में भी होते हैं ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows))।
2. अपने अलग प्रोग्राम वाला VPN: **सेटिंग्स → ऐप्स → इंस्टॉल किए गए ऐप्स** खोलें, उसे ढूँढें, तीन बिंदुओं पर दबाएँ और **अनइंस्टॉल करें** चुनें ([Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98))।
3. Windows में हाथ से जोड़ा गया कनेक्शन PowerShell में हटाया जा सकता है: `Get-VpnConnection` नाम दिखाता है, `Remove-VpnConnection -Name "the name"` किसी एक को हटाता है ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection))।

## Mac

1. **System Settings** खोलें और बाईं ओर **VPN** पर क्लिक करें। स्विच बंद कर दें।
2. इसे हटाने के लिए उसके पास बने “i” पर क्लिक करें, फिर **Remove Configuration** ([Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac))। **Connect on demand** उसी पेज पर है: अगर VPN वापस आता हो तो उसे बंद कर दें।
3. प्रोफ़ाइल: **System Settings → General → Device Management**, उसे चुनें और हटा दें ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web))।
4. ऐप: अगर उसका अनइंस्टॉलर हो तो उसे चलाएँ, वरना उसे **Applications** से खींचकर Trash में डाल दें ([Apple](https://support.apple.com/en-us/102610))।

## VPN के बाद इंटरनेट नहीं है

कोई VPN अपने पीछे प्रॉक्सी या DNS सेटिंग छोड़ सकता है। पहले कंप्यूटर रीस्टार्ट करें, फिर यहाँ देखें। दफ़्तर के कंप्यूटर पर ये सेटिंग जानबूझकर हो सकती हैं।

- **Windows, प्रॉक्सी.** **सेटिंग्स → नेटवर्क और इंटरनेट → प्रॉक्सी**: **Use a proxy server** के पास **Set up** दबाएँ, इसे बंद करें और **Save** दबाएँ। यही **Use setup script** के लिए भी करें ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows))।
- **Windows, DNS.** **सेटिंग्स → नेटवर्क और इंटरनेट → Wi-Fi** या **Ethernet**, अपना नेटवर्क खोलें, **IP assignment** के पास **Edit** दबाएँ, **Automatic (DHCP)** चुनें और **Save** दबाएँ ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows))। पहले पुराने मान लिख लें।
- **Mac, प्रॉक्सी.** **System Settings → Network**, आपका कनेक्शन, **Details → Proxies**: जो प्रॉक्सी आपने सेट नहीं किए हैं उन्हें बंद करें, फिर **OK** दबाएँ।
- **Mac, DNS.** उसी **Details** में **DNS** खोलें: जो सर्वर आपने नहीं जोड़ा है उसे चुनें और माइनस बटन दबाएँ ([Apple](https://support.apple.com/guide/mac-help/mh14127/mac))।

## अगर VPN Proxy Workbench था

कंप्यूटर का प्रोग्राम अभी हिंदी में उपलब्ध नहीं है और अंग्रेज़ी दिखाता है। इसलिए उसके बटनों के नाम यहाँ अंग्रेज़ी में दिए हैं और अर्थ कोष्ठक में है।

- **Disconnect** (डिस्कनेक्ट करें) उन इंटरनेट सेटिंग्स को वापस कर देता है जिन्हें ऐप ने बदला था।
- क्रैश के बाद ऐप फिर से शुरू करें। अगर वह कहे कि सेटिंग्स वापस नहीं हुई हैं, तो **Details** (विवरण) दबाएँ, फिर **Restore the settings** (सेटिंग वापस लाएँ)।
- क्या आपने पूरे कंप्यूटर के लिए एन्क्रिप्टेड DNS चालू किया था? **Put the previous settings back** (पिछली सेटिंग वापस रखें) दबाएँ।
- सब कुछ हटाने के लिए [ऐप हटाएँ](remove-the-app.hi.md) का पालन करें।

ऐप सिर्फ़ अपने किए बदलाव वापस करता है। किसी दूसरे VPN का छोड़ा हुआ सामान ऊपर बताए अनुसार हाथ से हटाना होता है।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
