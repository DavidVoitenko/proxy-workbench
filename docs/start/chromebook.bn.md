---
layout: guide
lang: bn
title: "Chromebook-এ VPN: প্রক্সি বা Android অ্যাপ"
description: "ফোন বা কম্পিউটারের প্রক্সির মাধ্যমে Chromebook সংযুক্ত করুন, অথবা Linux ও ADB দিয়ে Workbench VPN ইনস্টল করুন।"
entrance: open
order: 3.6
---

# Chromebook-এ VPN: প্রক্সি বা Android অ্যাপ

[English](chromebook.md)

আপনি Chromebook-এ VPN চান, কিন্তু ChromeOS Android ফোনের মতো শুধু ট্যাপ করে `.apk` ফাইল ইনস্টল করে না।

## সবচেয়ে সহজ উপায়: ফোন বা কম্পিউটার থেকে প্রক্সি

কোনো Linux বা ডেভেলপার অপশন দরকার নেই ([ChromeOS Wi-Fi সেটিংস](https://support.google.com/chromebook/answer/1047420)):

1. একই Wi-Fi নেটওয়ার্কে (গেস্ট নেটওয়ার্ক নয়) থাকা [Android ফোন](share-from-phone.bn.md) বা [কম্পিউটার](tv-console-router.bn.md) থেকে শেয়ারিং চালু করুন।
2. Chromebook-এ নিচে ডান দিকের সময়ে ক্লিক করুন → Settings → Network → Wi-Fi → আপনার নেটওয়ার্কের নাম।
3. Proxy বড় করুন, Manual proxy configuration বাছুন এবং Use the same proxy for all protocols চালু করুন (অথবা দেওয়া থাকলে `/proxy.pac` লিংক পেস্ট করুন)।
4. Android ফোন বা কম্পিউটারে দেখানো **ঠিকানা** ও **পোর্ট** লিখুন, লগইন ও পাসওয়ার্ড খালি রাখুন।
5. একটি সাইট খুলুন এবং Android ফোন বা কম্পিউটারে **হ্যাঁ, অনুমতি দিন** চাপুন।

কাজ শেষ হলে Proxy আবার Direct internet connection-এ ফিরিয়ে নিন, নইলে Chromebook-এ ইন্টারনেট চলে যাবে। শুধু যেসব অ্যাপ প্রক্সি ব্যবহার করে সেগুলোর ট্র্যাফিকই এর মধ্য দিয়ে যায়।

## Linux ও ADB দিয়ে Android অ্যাপ ইনস্টল করুন

[Android অ্যাপ](https://support.google.com/chromebook/answer/7021273) ও [Linux](https://support.google.com/chromebook/answer/9145439) সমর্থন করে এমন ব্যক্তিগত Chromebook-এ আপনি [ADB debugging](https://chromeos.dev/en/android-environment/deploying-apps)-এর মাধ্যমে Workbench VPN ইনস্টল করতে পারেন:

ADB চালু করার আগে স্থানীয় ফাইল ব্যাকআপ রাখুন। পরে এটি বন্ধ করতে ফ্যাক্টরি রিসেট (Powerwash) লাগতে পারে।

1. Settings → Developers → Linux development environment খুলুন এবং Turn on বাছুন।
2. Linux development environment-এর নিচে Develop Android apps খুলুন এবং ADB debugging চালু করুন। Chromebook রিস্টার্ট হবে।
3. [ডাউনলোড পাতা](https://proxyworkbench.com/download.bn.html#android) থেকে `.apk` ডাউনলোড করুন: Intel/AMD Chromebook-এর জন্য `x86-64` বা ARM Chromebook-এর জন্য `ARM64` নিন। এটি Linux files ফোল্ডারে সংরক্ষণ করুন।
4. Linux টার্মিনালে দরকার হলে `adb` প্যাকেজ ইনস্টল করুন। `adb connect arc` চালান, প্রম্পটটি নিশ্চিত করুন এবং `adb install filename.apk` চালান।
5. লঞ্চার থেকে Workbench VPN খুলুন, **শুরু করুন** এবং **সংযোগ করুন** চাপুন।

স্কুল বা অফিসের Chromebook প্রায়ই প্রক্সি পরিবর্তন ও ADB দুটিই আটকে রাখে।

## কাজ না হলে

- ADB অপশন নেই বা ধূসর দেখাচ্ছে। পরিচালিত স্কুল বা অফিসের Chromebook স্থানীয় ADB বন্ধ রাখে। অনুমতি থাকলে প্রক্সি পদ্ধতি ব্যবহার করুন, নইলে [নিজের সার্ভারসহ রাউটার](home-router.bn.md) ব্যবহার করুন।
- অ্যাপ ইনস্টল হচ্ছে না। নিশ্চিত করুন যে ফাইলটি প্রসেসরের (`x86-64` বা `ARM64`) সাথে মেলে।
- গোপনীয়তার নোট। অপরিচিতদের বিনামূল্যের সার্ভারে পাসওয়ার্ড দেবেন না বা ব্যাংক খুলবেন না ([এটি কতটা নিরাপদ?](is-it-safe.bn.md))।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা প্রকল্পে লিখুন [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ।
