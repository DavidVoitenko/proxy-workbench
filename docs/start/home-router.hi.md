---
layout: guide
lang: hi
title: "अपने VPN सर्वर के लिए राउटर फ़ाइल तैयार करें"
description: "छह राउटर परिवारों के लिए WireGuard प्रोफ़ाइल या OpenClash के लिए VLESS प्रोफ़ाइल बनाएँ। फ़ाइल को ऑफ़लाइन जाँचें और वापस जाने का रास्ता रखें।"
entrance: open
order: 34.1
---

# अपने VPN सर्वर के लिए राउटर फ़ाइल तैयार करें

[अंग्रेज़ी](home-router.hi.md)

आपको [अपना सर्वर](own-server.hi.md) और राउटर के लिए एक अलग क्लाइंट प्रोफ़ाइल चाहिए। एक ही समय में फ़ोन पर वही WireGuard क्लाइंट दोबारा इस्तेमाल न करें। मुफ़्त सार्वजनिक सूचियाँ राउटर से दूर रखें। कमांड एक लोकल फ़ाइल लेती है और यह पुष्टि नहीं कर सकती कि सर्वर किसका है।

## फ़ाइल तैयार करें

1. **पहले अपने कंप्यूटर पर बैकअप सेव करें।** मौजूदा DNS, रूट, डिवाइस नियम और VPN सेटिंग लिख लें। जाँच के दौरान राउटर से तार वाला कनेक्शन रखें। एक नया प्रोफ़ाइल नाम इस्तेमाल करें।
2. जहाँ Proxy Workbench इंस्टॉल हो, उस Linux या macOS पर अपनी निजी प्रोफ़ाइल को एक निजी लोकल फ़ोल्डर में `input.conf` नाम से सेव करें। सीमा 16 KiB है। सामान्य फ़ाइल इस्तेमाल करें और कुंजी को कमांड लाइन से बाहर रखें।
3. नीचे पहले कॉलम से एक नाम चुनें। उदाहरण के लिए, Keenetic के लिए चलाएँ

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. इम्पोर्ट करने से पहले `router-kit/steps.txt` खोलें। प्रोग्राम प्रोफ़ाइल को ऑफ़लाइन जाँचता है, `0600` अनुमतियों के साथ इम्पोर्ट फ़ाइल लिखता है और राउटर को नहीं बदलता। हर बार नया फ़ोल्डर चुनें। फ़ोल्डर और बैकअप को निजी रखें।

WireGuard के लिए एक मानक क्लाइंट फ़ाइल चाहिए जिसमें एक इंटरफ़ेस, एक पीयर, एक IPv4 पता और `AllowedIPs = 0.0.0.0/0` हो। अगर आप IPv6 पता जोड़ें, तो उसके साथ `::/0` भी दें। सिर्फ़ IPv4 वाली प्रोफ़ाइल भी `::/0` लिख सकती है ताकि IPv6 ट्रैफ़िक टनल से बाहर न जाए। स्क्रिप्ट, सर्च डोमेन, AmneziaWG और आपस में टकराने वाले रूट अस्वीकार कर दिए जाते हैं। प्रोग्राम एक साफ़ `home.conf` लिखता है और उसे फिर से पढ़कर जाँचता है। इम्पोर्ट से पहले जाँच लें कि आपका मॉडल IPv6, DNS और अतिरिक्त फ़ील्ड सपोर्ट करता है या नहीं।

VLESS [OpenClash](https://github.com/vernesong/OpenClash) और संगत Mihomo कोर वाले `openwrt` के लिए है। इनपुट फ़ाइल में TLS सर्टिफ़िकेट जाँच या Reality वाला एक ही VLESS लिंक सेव करें। कमांड `home.yaml` बनाती है। OpenClash में **Config Manage → Upload** इस्तेमाल करें। इसे चालू करने से पहले इसकी रूटिंग और DNS सेटिंग जाँच लें। यह OpenWrt के लिए एक अलग पैकेज है। तालिका का कोई और लक्ष्य इस कमांड में VLESS स्वीकार नहीं करता।

## WireGuard कहाँ इम्पोर्ट करें

अपने मॉडल के लिए निर्माता की गाइड इस्तेमाल करें। अगर बताया गया क्लाइंट या इम्पोर्ट विकल्प नहीं मिलता, तो यहीं रुक जाएँ।

| नाम | इम्पोर्ट और रूटिंग |
| --- | --- |
| `openwrt` | [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js) के साथ [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client)। Network → Interfaces में `pwhome` नाम का WireGuard VPN इंटरफ़ेस जोड़ें। Load configuration इस्तेमाल करें। फ़ायरवॉल ज़ोन, फ़ॉरवर्डिंग और Route Allowed IPs जाँचें। डिफ़ॉल्ट रूट पूरे घर पर असर डाल सकता है। |
| `keenetic` | WireGuard के साथ [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html)। Other connections → WireGuard में Import from a file चुनें। [टनल से इंटरनेट एक्सेस](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) और कनेक्शन प्राथमिकताएँ जाँचें। |
| `mikrotik` | `wg-import config-file` के साथ [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/)। Files में `home.conf` अपलोड करें, फिर `steps.txt` की इम्पोर्ट कमांड चलाएँ। इम्पोर्ट के बाद अपलोड की गई फ़ाइल हटा दें। इंटरफ़ेस पता, रूट, फ़ायरवॉल और सोर्स NAT जाँचें। सिर्फ़ इम्पोर्ट करने से टीवी का ट्रैफ़िक रूट नहीं होता। |
| `asus-merlin` | WireGuard Client के साथ [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog)। VPN → VPN Client में WireGuard चुनें, फ़ाइल इम्पोर्ट करें और VPN Director में डिवाइस नियम सेट करें। |
| `gl-inet` | [GL.iNet फ़र्मवेयर 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/)। VPN → WireGuard Client में हाथ से प्रोफ़ाइल जोड़ें और फ़ाइल अपलोड करें। VPN Dashboard में प्रोफ़ाइल और डिवाइस चुनें। |
| `fritzbox` | [WireGuard प्रोवाइडर इम्पोर्ट वाला FRITZ!OS](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/)। Internet → Permit Access → VPN (WireGuard) में नेटवर्क कनेक्शन जोड़ें। रिमोट साइड के लिए मौजूदा कॉन्फ़िगरेशन चुनें और फ़ाइल इम्पोर्ट करें। जाँचें कि कौन-से डिवाइस इसका इस्तेमाल करेंगे। |

## जाँचें और वापस पहले जैसा करें

चालू करने से पहले DNS, IPv6 और टनल गिरने पर ट्रैफ़िक रोकने वाला विकल्प जाँचें। नहीं तो राउटर ट्रैफ़िक सीधे भेज सकता है। हो सके तो एक डिवाइस से शुरू करें। [उसका पता जाँचें](check-connection.hi.md) और पुष्टि करें कि VPN सर्वर डिस्कनेक्ट करने पर नया पेज लोड होना बंद हो जाता है।

वापस पहले जैसा करने के लिए अपना नया डिवाइस नियम हटाएँ, नई प्रोफ़ाइल बंद करके डिलीट करें, फिर मूल रूट, फ़ायरवॉल और DNS वापस लाएँ। OpenWrt के लिए `ifdown pwhome` सिर्फ़ उसी नाम से बने इंटरफ़ेस को रोकता है। OpenClash के लिए उसे रोकें और उसकी पिछली फ़ाइल व मोड वापस लाएँ। MikroTik पर बंद करने से पहले इंटरफ़ेस का नाम जाँच लें। पूरा बैकअप बहाल करने से बाद के बदलाव भी हट जाते हैं और राउटर रीबूट होता है। पहले `steps.txt` के अलग चरण पढ़ें।

कुछ काम नहीं कर रहा? किसी AI से पूछें या प्रोजेक्ट को [Telegram](https://t.me/david1799) या [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) पर लिखें।
