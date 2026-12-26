---
layout: guide
lang: bn
title: "পুরোনো iPhone: আপনার iOS সংস্করণে কোন বিনামূল্যের অ্যাপ চলে"
description: "iOS সংস্করণ অনুযায়ী App Store-এর বিনামূল্যের অ্যাপের সারণি এবং iOS 12, 13 বা 14 চলা iPhone-এ কী করবেন।"
entrance: open
order: 14.2
---

# পুরোনো iPhone: আপনার iOS সংস্করণে কোন বিনামূল্যের অ্যাপ চলে

[English](iphone-old.md)

**Settings → General → About**-এ গিয়ে আপনার iOS সংস্করণ দেখে নিন ([Apple](https://support.apple.com/109065))। iOS 15 ও তার পরের সংস্করণে পাঁচটি প্রধান বিনামূল্যের App Store অ্যাপই সরাসরি ইনস্টল হয়। iOS 12–14-এ [Fair VPN](https://apps.apple.com/app/id1533873488), [OneClick](https://apps.apple.com/app/id1545555197) ব্যবহার করুন, অথবা iPhone-এ কোনো অ্যাপ ছাড়াই বাড়ির Wi-Fi-এ কম্পিউটারের মাধ্যমে যুক্ত হোন।

| iOS সংস্করণ | বিনামূল্যের অ্যাপ (নির্মাতা) | জানা ভালো |
| --- | --- | --- |
| iOS 15.5 বা তার পরের | [Hiddify Proxy & VPN](https://apps.apple.com/app/id6596777532) (Holistic Resilience) এবং iOS 15.0-এর সব অ্যাপ | [সার্ভারের পাতায়](https://proxyworkbench.com/servers.bn.html) এক ট্যাপের **Hiddify** বোতাম আছে |
| iOS 15.0 বা তার পরের | [Karing](https://apps.apple.com/app/id6472431552) (SUPERNOVA NEBULA LLC), [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215) (Flyfrog LLC), [Streisand](https://apps.apple.com/app/id6450534064) (ARCADIA ODYSSEY INC.), [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690) (techlaim) | [সার্ভারের পাতা](https://proxyworkbench.com/servers.bn.html) থেকে সাবস্ক্রিপশন লিংক পেস্ট করুন; দেখুন [পাঁচটি অ্যাপের সারণি](iphone-apps.bn.md) |
| iOS 14.0–14.8 | [OneClick](https://apps.apple.com/app/id1545555197) (WE MUM PTY LTD), [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | OneClick Shadowsocks, Trojan ও VMess সমর্থন করে; আমাদের [এনক্রিপ্ট করা DNS প্রোফাইলও](iphone-dns-proxy.bn.md) কাজ করে ([Apple](https://support.apple.com/102400)) |
| iOS 13.0–13.7 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.), [1.1.1.1](https://apps.apple.com/app/id1423538627) (Cloudflare Inc.) | 1.1.1.1 এনক্রিপ্ট করা DNS ও WARP দেয়, তবে কঠোর নেটওয়ার্ক এটি আটকাতে পারে |
| iOS 12.0–12.5 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | VLESS, VMess, Trojan ও Shadowsocks সমর্থন করে |

সর্বনিম্ন iOS সংস্করণ ও বিনামূল্যের মূল্য App Store (`itunes.apple.com/lookup`) থেকে যাচাই করা হয়েছে।

## iOS 12–14-এ কী করবেন

1. [Fair VPN](https://apps.apple.com/app/id1533873488) (iOS 12+) বা [OneClick](https://apps.apple.com/app/id1545555197) (iOS 14+) ইনস্টল করুন। অ্যাপ পাওয়া যাবে কি না তা আপনার Apple অ্যাকাউন্টের দেশের ওপর নির্ভর করে।
2. [সার্ভারের পাতা](https://proxyworkbench.com/servers.bn.html) খুলে নিজের দেশ ছাড়া অন্য যেকোনো দেশের লিংক কপি করুন, অথবা নিজের সার্ভার কী পেস্ট করুন। পুরোনো অ্যাপ নতুন প্রোটোকল (যেমন REALITY বা Hysteria2) বাদ দিতে পারে, তাই সাধারণ VLESS, VMess, Trojan বা Shadowsocks সার্ভার কিংবা নিজের সার্ভার বেছে নেওয়াই ভালো।
3. iPhone-এ কোনো অ্যাপ ইনস্টল না হলে কম্পিউটার থেকে **Without apps, over this Wi-Fi** (অ্যাপ ছাড়া, এই Wi-Fi-এ) ([নির্দেশিকা](phone-iphone.bn.md#2-অ্যাপ-ছাড়া-এই-wi-fi-এর-মাধ্যমে)) অথবা একটি Linux [হোম গেটওয়ে](home-gateway.bn.md) ব্যবহার করুন। দুটিই Wi-Fi থাকা যেকোনো iOS সংস্করণে কাজ করে।

এই অ্যাপগুলো অন্য লোকেরা তৈরি করেন এবং এই প্রকল্প সেগুলো নিয়ন্ত্রণ করে না। টাকা নেওয়া নকল অ্যাপ থেকে বাঁচতে App Store-এ নির্মাতার নাম দেখে নিন।

এই বিনামূল্যের সার্ভারগুলো অপরিচিত লোকেরা চালান এবং আপনি কোন সাইট খোলেন তা দেখতে পান। এগুলোর মাধ্যমে পাসওয়ার্ড লিখবেন না বা ব্যাংকের সাইট খুলবেন না।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা প্রকল্পে লিখুন [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ।
