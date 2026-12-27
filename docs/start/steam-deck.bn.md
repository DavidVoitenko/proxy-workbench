---
layout: guide
lang: bn
title: "Steam Deck: প্রথম আপডেট এবং Gaming Mode-এ VPN"
description: "VPN নেটওয়ার্কে নতুন Steam Deck আপডেট করুন এবং SteamOS না বদলিয়ে Gaming Mode-এ WireGuard VPN চালু রাখুন।"
entrance: open
order: 19.5
---

# Steam Deck: প্রথম আপডেট এবং Gaming Mode-এ VPN

[English](steam-deck.md)

সীমাবদ্ধ নেটওয়ার্কে নতুন Steam Deck তার প্রথম আপডেট ডাউনলোড করতে পারছে না, অথবা Gaming Mode-এ ফিরলে আপনার VPN বন্ধ হয়ে যাচ্ছে।

## প্রথম চালু করা এবং আপডেট

প্রথম সেটআপ পর্দায় প্রক্সি বসানোর কোনো ঘর নেই, আর সাধারণ Android হটস্পট VPN এড়িয়ে যায়। আগে থেকেই VPN চালু আছে এমন একটি নেটওয়ার্কে Steam Deck সংযোগ করুন:

- [নিজের সার্ভারসহ একটি রাউটার](home-router.bn.md), অথবা [Linux-এ একটি হোম গেটওয়ে](home-gateway.bn.md)।
- Proxy Workbench-এ **Entire computer** (পুরো কম্পিউটার) চালু আছে এবং হটস্পটের জন্য ইন্টারনেট শেয়ারিং সেটআপ করা আছে এমন একটি Windows কম্পিউটার (দেখুন [Xbox](xbox.bn.md))।

[Valve-এর নির্দেশিকা](https://help.steampowered.com/en/faqs/view/69E3-14AF-9764-4C28) অনুযায়ী LCD মডেলগুলো ব্যাটারি স্টোরেজ মোডে আসে: Deck চালু করার আগে কিছুক্ষণের জন্য চার্জার লাগিয়ে নিন।

## Gaming Mode-এ VPN

Desktop Mode-এ একটি WireGuard প্রোফাইল যোগ করলে তা read-only SteamOS সিস্টেম ফাইল না বদলিয়েই NetworkManager-এর ভেতরে থাকে ([Steam Deck Desktop FAQ](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C)):

1. STEAM → Power → Switch to Desktop চাপুন (ডান ট্র্যাকপ্যাড মাউস নাড়ায়; STEAM + X চাপলে কিবোর্ড খোলে)।
2. [আপনার নিজের সার্ভারের](i-have-a-key.bn.md) জন্য একটি WireGuard `.conf` ফাইল সংরক্ষণ করে Steam Deck-এ কপি করুন।
3. System Settings → Connections (বা Network) → + → Import VPN connection খুলুন, `.conf` ফাইলটি বেছে নিয়ে সংরক্ষণ করুন।
4. নতুন VPN সংযোগে Connect ক্লিক করুন এবং ব্রাউজারে কোনো সাইট খোলে কি না পরীক্ষা করুন।
5. ডেস্কটপে Return to Gaming Mode-এ ডাবল-ক্লিক করুন। মোড বদলানোর পরও VPN চালু আছে কি না দেখে নিন। স্লিপ বা রিস্টার্টের পর এটি চালু থাকবে ধরে নেবেন না। বন্ধ করতে চাইলে Desktop Mode-এ ফিরে সংযোগ বিচ্ছিন্ন করুন।

নিজের সার্ভার না থাকলে Desktop Mode-এর নেটওয়ার্ক সেটিংসে [Android-এর VPN শেয়ার করুন](share-from-phone.bn.md) বা কম্পিউটার থেকে পাওয়া **ঠিকানা** ও **পোর্ট** দিয়ে ম্যানুয়াল HTTP/HTTPS প্রক্সি বসাতে পারেন। শুধু প্রক্সি ব্যবহার করা অ্যাপগুলোর TCP ট্রাফিক এর মাধ্যমে যায়। UDP ব্যবহার করা অনলাইন গেম আপনার আসল ঠিকানা দেখিয়ে দিতে পারে।

## কাজ না করলে

- স্লিপ বা আপডেটের পর VPN হারিয়ে গেছে। Desktop Mode-এ গিয়ে সংরক্ষিত WireGuard প্রোফাইলটি আবার সংযোগ করুন। `pacman` দিয়ে VPN টুল ইনস্টল করবেন না, কারণ SteamOS আপডেট সিস্টেম স্তরের পরিবর্তন মুছে ফেলে।
- শেয়ার বন্ধ করার পর ইন্টারনেট নেই। Desktop Mode নেটওয়ার্ক সেটিংসে ম্যানুয়াল প্রক্সি বন্ধ করুন।
- প্রথম আপডেট আটকে গেছে। VPN চালু আছে এমন রাউটারে তারের Ethernet অ্যাডাপ্টার দিয়ে চেষ্টা করুন, অথবা কাছাকাছি কোনো সার্ভার বেছে নিন।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পে লিখুন।
