---
layout: guide
lang: bn
title: "Telegram দিয়ে iPhone-এ VPN সেটআপ"
description: "“সব দেশ” রাখুন বা একটি দেশ বাছুন। sing-box-এ ইমপোর্ট নিশ্চিত করুন। sing-box-এ নতুন প্রোফাইল বাছুন, VPN চালু করুন ও Allow চাপুন। সাইটগুলো আপনাকে কোন দেশে দেখছে তা জানতে এই পেজে “VPN পরীক্ষা করুন” চাপুন।"
entrance: open
order: 14.8
---

# Telegram দিয়ে iPhone-এ VPN সেটআপ

[Telegram · @ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot)

[English](iphone-telegram.md)

Proxy Workbench-এর উন্মুক্ত তালিকা দেয় এমন বিশ্বস্ত বটকে ব্যক্তিগত চ্যাটে `/start` পাঠান। শুধু Mini App থাকলে মেনু থেকে খুলুন বা সরাসরি Safari ব্যবহার করুন।

[iPhone-এর বিনামূল্যের VPN](https://proxyworkbench.com/iphone.bn.html) · [iPhone-এর জন্য এমন VPN যা নিজে থেকেই সার্ভার বদলায়](iphone-auto-switch.bn.md) · [Telegram-এর জন্য বিনামূল্যের সচল প্রক্সি](free-telegram-proxy.bn.md)

## iPhone-এ VPN

[Mini App · VPN সেট আপ করুন](https://t.me/ProxyWorkbenchBot?startapp) · `/start` → iPhone · `/iphone`

1. **1. অ্যাপ ইনস্টল করুন** · [App Store থেকে sing-box ইনস্টল করুন](https://apps.apple.com/app/id6785326793)
2. **দেশ বেছে নিন** (`/country`) → **sing-box-এ যোগ করুন** → Safari.
3. **সব দেশ** রাখুন বা **দেশ বাছুন** চাপুন। **sing-box-এ যোগ করুন**, তারপর **Open** চাপুন এবং ইমপোর্ট নিশ্চিত করুন। sing-box-এ **Import**, তারপর **Create** চাপুন।
4. প্রথমবার sing-box-এ **Install Network Extension**, তারপর **Allow** চাপুন এবং iPhone-এর passcode লিখুন। নতুন প্রোফাইল বাছুন এবং ▶︎ চাপুন। সেটআপ পেজে **VPN পরীক্ষা করুন** চাপুন।

সংযোগ বন্ধ করতে sing-box-এ VPN বন্ধ করুন। আবার চালু হলে VPN সেটিংসে চাহিদামতো সংযোগের বিকল্পটি বন্ধ করুন।

QR. অন্য ফোনে VPN অ্যাপ দিয়ে কোডটি স্ক্যান করুন। বট পুরো তালিকায় কতগুলো সার্ভার সাড়া দিয়েছে তা দেখায়। প্রোফাইলে তার কিছু অংশ থাকে।

- সব দেশ · `iphone.json`
- দেশ বেছে নিন · `servers/CC.json`
- যাচাই হয়েছে · তালিকাটি এক দিনের বেশি পুরোনো। “তালিকা আপডেট করুন” চাপুন, তারপর sing-box-এ প্রোফাইল রিফ্রেশ করুন।

**কাজ করছে না?** সার্ভারের তালিকা রিফ্রেশ করুন, অন্য দেশ বেছে আবার পরীক্ষা করুন। [কাজ করছে না: এখন কী করবেন](it-does-not-work.bn.md) · [কম্পিউটার ছাড়া iPhone-এ বিনামূল্যের VPN](iphone-without-computer.bn.md)

`/iphone` · `/android` · `/desktop` · `/country` · `/proxy` · `/check` · `/help` · `/share`

## Telegram · `/start …` · `/stop`

ব্যক্তিগত বটকে `/start` লিখে একটি স্পেস দিয়ে একবার ব্যবহারযোগ্য আমন্ত্রণ কোড পাঠান। Telegram দিয়ে আসা লিংকে চাবি থাকে, কাউকে দেবেন না। মালিকের কম্পিউটার চালু থাকলে বট সর্বোচ্চ ৮ ঘণ্টা চলে। `/stop` দিলে আর লিংক পাবেন না। আগের চাবি শুধু মালিক বাতিল করতে পারেন।

[Proxy Workbench · Telegram (EN/RU)](../../packaging/community/telegram-bot.md)

এই বিনামূল্যের সার্ভারগুলো অপরিচিত লোকজন চালান। আপনি কোন সাইট খুলছেন তা তাঁরা দেখতে পারেন। এগুলোর মাধ্যমে পাসওয়ার্ড দেবেন না বা ব্যাংক অ্যাকাউন্টে ঢুকবেন না। এই অ্যাপগুলো আমাদের নিয়ন্ত্রণে নেই। এই পেজ Telegram-এ আপনার নাম বা ফোন নম্বর পড়ে না।

কিছু কাজ করছে না? AI-কে জিজ্ঞেস করুন বা [Telegram](https://t.me/david1799) অথবা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পের টিমকে লিখুন।
