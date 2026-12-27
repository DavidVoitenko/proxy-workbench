---
layout: guide
lang: bn
title: "Telegram-এর জন্য কাজ করা বিনামূল্যের প্রক্সি"
description: "অন্যের সার্ভার ছাড়া লোকাল ব্রিজ, প্রতি ৩ ঘণ্টায় যাচাই করা নতুন বিনামূল্যের SOCKS5 প্রক্সি, অথবা এক বোতামের VPN দিয়ে Telegram চালু করুন।"
entrance: open
order: 7.5
---

# Telegram-এর জন্য কাজ করা বিনামূল্যের প্রক্সি

[English](free-telegram-proxy.md)

Proxy Workbench-এ তিনটি উপায় আছে: কম্পিউটারে অন্যের সার্ভার ছাড়া লোকাল ব্রিজ, [সার্ভারের পাতা](https://proxyworkbench.com/servers.bn.html#links-proxies) বা অ্যাপ থেকে যাচাই করা বিনামূল্যের SOCKS5 প্রক্সি, অথবা এক বোতামের পূর্ণ VPN।

**যে বোতামটি দরকার: Turn on for Telegram (Telegram-এর জন্য চালু করুন)**

## 1. কম্পিউটারে লোকাল ব্রিজ (অন্যের সার্ভার ছাড়া)

অন্যের সার্ভার দিয়ে ডেটা না পাঠিয়ে কম্পিউটারে বার্তা পাঠানোর জন্য এটি সবচেয়ে ভালো:

কম্পিউটারের প্রোগ্রামটি এখনও বাংলায় পাওয়া যায় না এবং ইংরেজি দেখায়। তাই এর বোতামগুলোর নাম এখানে ইংরেজিতে, বন্ধনীর মধ্যে অর্থসহ দেওয়া হয়েছে।

1. Proxy Workbench খুলুন এবং **Internet** (ইন্টারনেট) বেছে নিন।
2. **All ways and settings** (সব উপায় ও সেটিংস) → **Free ways: without a server, Telegram** (বিনামূল্যের উপায়: সার্ভার ছাড়া, Telegram) → **Telegram** খুলুন।
3. **Turn on for Telegram** (Telegram-এর জন্য চালু করুন), তারপর **Open in Telegram** (Telegram-এ খুলুন) চাপুন।
4. Telegram-এ **Connect Proxy** (`127.0.0.1`) চাপুন। চ্যাট করার সময় Proxy Workbench চালু রাখুন।

বিস্তারিত ধাপ এবং পরে বন্ধ করার নিয়ম: [Telegram ফিরিয়ে আনুন](telegram.bn.md)।

## 2. যাচাই করা বিনামূল্যের SOCKS5 প্রক্সি

- **লাইভ পাতা থেকে:** [servers.bn.html](https://proxyworkbench.com/servers.bn.html#links-proxies) খুলে `proxies/socks5.txt` কপি করুন (GitHub-এর যাচাইয়ের মাধ্যমে প্রতি ৩ ঘণ্টায় হালনাগাদ হয়; GitHub না খুললে **mirror** লিংকটি ব্যবহার করুন)। একটি ঠিকানা Telegram-এর প্রক্সি সেটিংসে পেস্ট করুন।
- **কম্পিউটারের অ্যাপে:** **Check** (পরীক্ষা) → **More settings** (আরও সেটিংস) বেছে নিন, **What do you need?** (আপনার কী দরকার?)-এর নিচে **Telegram web page** (Telegram ওয়েব পাতা) নির্বাচন করুন এবং **Find** (খুঁজুন) চাপুন। কাজ করা ঠিকানার তালিকার জন্য **Copy** (কপি করুন) চাপুন, অথবা **Gateway** (গেটওয়ে) (`127.0.0.1:8899`) চালু করে **Open in Telegram Desktop** (Telegram Desktop-এ খুলুন) চাপুন। আরও দেখুন: [বিনামূল্যের প্রক্সি খুঁজুন](find-free-proxies.bn.md) এবং [আমার প্রোগ্রামের জন্য একটি ঠিকানা](one-address.bn.md)।
- **Android ফোনে:** **Workbench VPN**-এ **আরও → বিনামূল্যের প্রক্সি → প্রক্সি খুঁজুন** খুলুন, **SOCKS5** দিয়ে বাছাই করুন, একটি ঠিকানা কপি করে Telegram-এর প্রক্সি সেটিংসে পেস্ট করুন।

## Telegram-এর বিনামূল্যের প্রক্সি সম্পর্কে সত্যি কথা

- **ভয়েস ও ভিডিও কল:** **Telegram web page** (Telegram ওয়েব পাতা) পরীক্ষাটি শুধু সাধারণ ওয়েব পাতা যাচাই করে, কল নয়। বেশিরভাগ বিনামূল্যের SOCKS5 প্রক্সি এবং লোকাল গেটওয়ে UDP পাঠায় না। কলের জন্য এক বোতামে সংযোগ করে [**Entire computer**](whole-computer.bn.md) (পুরো কম্পিউটার) চালু করুন (অথবা Android-এ UDP চলে এমন সার্ভারসহ **Workbench VPN** ব্যবহার করুন)।
- **কম সময় টেকে:** বিনামূল্যের প্রক্সি দ্রুত কাজ করা বন্ধ করে দেয়। ব্যবহারের ঠিক আগে আবার পরীক্ষা করে নিন।
- **নিরাপত্তা:** বিনামূল্যের প্রক্সি অপরিচিত লোক চালায়। Proxy Workbench কখনো আপনার Telegram লগইন কোড বা পাসওয়ার্ড চায় না ([Telegram FAQ](https://telegram.org/faq))। Telegram আগের মতোই নিজে আপনার বার্তা এনক্রিপ্ট করে।
- **নিজের প্রক্সি:** আপনার কাছে নিজের SOCKS5 বা MTProto তালিকা থাকলে [ব্যক্তিগত SOCKS5 ও MTProto সেটিংস সরানো](../gateway/telegram-profile.md) দেখুন।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা প্রকল্পকে লিখুন [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ।
