---
layout: guide
lang: bn
title: "Signal বার্তা, কল এবং TLS প্রক্সি"
description: "VPN-এর মাধ্যমে Signal বার্তা ও কল সংযোগ করুন, অথবা একটি Signal TLS প্রক্সি লিংক দিন।"
entrance: open
order: 31
---

# Signal বার্তা, কল এবং TLS প্রক্সি

[English](signal.md)

আপনার নেটওয়ার্কে Signal বার্তা পাঠাচ্ছে না অথবা ভয়েস ও ভিডিও কল সংযোগ হচ্ছে না।

## কী করবেন

1. আপনার ডিভাইসে থাকলে প্রথমে Signal-এর নিজস্ব সেন্সরশিপ এড়ানোর ব্যবস্থা চেষ্টা করুন (Signal Settings → Privacy → Advanced → Censorship circumvention)।
2. কম্পিউটারে Proxy Workbench খুলুন (প্রোগ্রামটি ইংরেজিতে দেখায়), **Internet** (ইন্টারনেট) বেছে **Connect** (সংযোগ করুন) চাপুন এবং **Entire computer** (পুরো কম্পিউটার) চালু করুন ([কী কী VPN-এর মাধ্যমে যাবে তা বেছে নিন](whole-computer.bn.md)), যাতে Signal Desktop ও UDP কল ট্রাফিক VPN-এর মাধ্যমে যায়।
3. ফোনে বিশ্বস্ত কারও পাঠানো Signal প্রক্সি লিংক (`https://signal.tube/#...`) খুলুন এবং Signal-এ নিশ্চিত করুন ([Signal Proxy Support](https://support.signal.org/hc/articles/360056058012-Proxy-Support))।
4. কোনো সার্ভারে নিজের TLS প্রক্সি চালাতে চাইলে অফিশিয়াল [Signal-TLS-Proxy](https://github.com/signalapp/Signal-TLS-Proxy) নির্দেশিকা অনুসরণ করুন। Proxy Workbench নিজে থেকে Signal TLS প্রক্সি সেটআপ করে না।

## Android ফোনে

1. [Workbench VPN](phone-android.bn.md) খুলুন, **কীসের জন্য: সবকিছু** চাপুন এবং **কল** বেছে নিন।
2. **সংযোগ করুন** চাপুন। কথার মান অস্থির হলে **আরও** → **গেম ও কল** দেখে নিন।

Signal বার্তা ও কল এন্ড-টু-এন্ড এনক্রিপ্ট করে, তাই প্রক্সি বা VPN সার্ভার বার্তার ভেতরের কথা পড়তে পারে না। তবে একটি প্রক্সি আপনার IP ঠিকানা দেখতে পায়। Signal কলের জন্য TCP 443 লাগে, আর UDP (গ্রুপ কলের জন্য 3478 এবং 10000 পোর্টসহ) চালু থাকলে সবচেয়ে ভালো কাজ করে ([Signal Support](https://support.signal.org/hc/articles/360056058012-Proxy-Support))।

## কাজ না করলে

- বার্তা কাজ করে, কিন্তু কল ব্যর্থ হয়। সার্ভারটি UDP আটকে রাখতে পারে। কম্পিউটারে **Another server** (অন্য সার্ভার) চাপুন, অথবা Android-এ **গেম ও কল** ব্যবহার করুন।
- Signal Desktop অফলাইনে থাকে। **Entire computer** (পুরো কম্পিউটার) চালু আছে কি না দেখে নিন।
- TLS প্রক্সি লিংক সংযোগ হচ্ছে না। যিনি সেটি চালান তাঁর সঙ্গে কথা বলুন, অথবা এর বদলে VPN ব্যবহার করুন।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পে লিখুন।
