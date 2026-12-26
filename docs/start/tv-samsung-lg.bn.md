---
layout: guide
lang: bn
title: "VPN-এর মাধ্যমে Samsung ও LG টিভি"
description: "Tizen বা webOS-এ আমাদের কোনো VPN অ্যাপ ইনস্টল হয় না। হোম গেটওয়ে অথবা টিভির পাশের কম্পিউটার বা ফোন ব্যবহার করুন।"
entrance: open
order: 20.3
---

# VPN-এর মাধ্যমে Samsung ও LG টিভি

[English](tv-samsung-lg.md)

Samsung টিভি Tizen-এ এবং LG টিভি webOS-এ চলে। এগুলোতে আমাদের অ্যাপ ইনস্টল করা যায় না। এগুলোর নেটওয়ার্ক সেটিংসে ঠিকানা, মাস্ক, গেটওয়ে ও DNS লেখা যায় ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/), [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)), কিন্তু HTTP প্রক্সির কোনো মেনু নেই, তাই আমাদের প্রোগ্রামের ঠিকানা ও পোর্ট বসানো যায় না।

## হোম গেটওয়ের মাধ্যমে

**কী লাগবে:** সব সময় চালু থাকে এবং কেবল দিয়ে রাউটারের সঙ্গে যুক্ত এমন একটি Linux কম্পিউটার। আগে [গেটওয়ে সেটআপ করুন](home-gateway.bn.md); সেখানে টিভির জন্য চারটি সংখ্যা দেখাবে।

1. Samsung: Settings → General (অথবা Connection) → Network → Network Status → IP Settings খুলুন। IP setting ও DNS setting-এ Enter manually বেছে নিন।
2. webOS 6 বা নতুন সংস্করণের LG: All Settings → General → Network খুলুন, তারযুক্ত বা Wi-Fi সংযোগ বেছে নিয়ে Edit চাপুন (Wi-Fi-এর জন্য: Advanced Wi-Fi Settings)। Set Automatically বন্ধ করুন। পুরোনো মডেলে All Settings → Network অথবা Connection থেকে শুরু করুন।
3. গেটওয়ে থেকে পাওয়া IP address, subnet mask, gateway ও DNS লিখে সংযোগ করুন।
4. আগের অবস্থায় ফিরতে সবকিছু আবার অটোমেটিক করে দিন।

রাউটারে [IPv6 পরীক্ষা করুন](home-gateway.bn.md#ipv6-পরীক্ষা-করুন), নইলে ট্র্যাফিকের একটি অংশ VPN এড়িয়ে যাবে।

<a id="through-a-windows-computer"></a>

## Windows কম্পিউটারের মাধ্যমে

টিভিটি কম্পিউটারের নিজের Wi-Fi-তে যুক্ত হবে।

কম্পিউটারের প্রোগ্রামটি এখনও বাংলায় পাওয়া যায় না এবং ইংরেজি দেখায়। তাই এর বোতামগুলোর নাম এখানে ইংরেজিতে, বন্ধনীর মধ্যে অর্থসহ দেওয়া হয়েছে।

1. Proxy Workbench-এ **Internet** (ইন্টারনেট) বেছে **Connect** (সংযোগ করুন) চাপুন, তারপর **All ways and settings** (সব উপায় ও সেটিংস) খুলে **Entire computer** (পুরো কম্পিউটার) চালু করুন। Windows জানতে চাইলে **Yes** চাপুন।
2. Windows-এ Settings → Network & internet → Mobile hotspot খুলে এটি চালু করুন।
3. টিভিটি ওই Wi-Fi নেটওয়ার্কে সংযোগ করুন।

কিছু Windows সংস্করণ VPN এড়িয়ে সাধারণ সংযোগটি শেয়ার করে। টিভি যদি তবুও আপনার সাধারণ দেশ দেখায়, তবে গেটওয়ে অথবা নিচে দেওয়া [কম্পিউটার থেকে কেবল](xbox.bn.md#windows-কম্পিউটার-থেকে-ethernet-কেবল) পদ্ধতি ব্যবহার করুন।

## কম্পিউটার বা ফোনের স্ক্রিন দেখান

এতে ভিডিওটি আপনার ডিভাইসে তার VPN-এর মাধ্যমে চলে, আর টিভি শুধু ছবিটি দেখায়।

- কম্পিউটার থেকে একটি HDMI কেবল ব্যবহার করা সবচেয়ে সহজ।
- কেবল ছাড়া: Windows থেকে [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display) চাপুন, Mac থেকে [স্ক্রিন মিররিং](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac) ব্যবহার করুন, ফোন থেকে [Samsung মিররিং](https://www.samsung.com/us/support/answer/ANS10001896/) বা [LG মিররিং](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809) ব্যবহার করুন। প্রতিটি মডেল সবগুলো সমর্থন করে না।
- পুরো স্ক্রিন মিরর করুন। ভিডিওর ভেতরের cast বোতাম চাপলে টিভি নিজেই VPN এড়িয়ে ভিডিও লোড করে।
- মিররিংয়ের সময় VPN সেটিংয়ের ত্রুটি দেখালে Samsung VPN বন্ধ করার পরামর্শ দেয়। সেক্ষেত্রে কেবল ব্যবহার করুন। কিছু পেইড সেবা মিররিং অনুমোদন করে না।

ফোনের হটস্পট কাজে দেয় না: আমাদের ফোন অ্যাপ ঠিকানা ও পোর্টের মাধ্যমে VPN শেয়ার করে, আর এই টিভিগুলোতে সেগুলো লেখার কোনো জায়গা নেই।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পে লিখুন।
