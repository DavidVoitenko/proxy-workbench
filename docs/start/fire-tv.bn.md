---
layout: guide
lang: bn
title: "Fire TV Stick: আমাদের VPN অ্যাপ ইনস্টল করুন"
description: "Fire OS 7 বা তার পরের সংস্করণের Fire TV-তে Workbench VPN রাখুন, রিমোট দিয়ে ব্যবহার করুন এবং সরিয়ে ফেলুন।"
entrance: open
order: 20.6
---

# Fire TV Stick: আমাদের VPN অ্যাপ ইনস্টল করুন

[English](fire-tv.md)

**যে বোতামটি দরকার: সংযোগ করুন**

## এটি কি আমার Fire TV-তে চলবে

Settings → My Fire TV (অথবা Device & Software) → About খুলে সিস্টেমের সংস্করণ দেখুন।

- **Fire OS 7 বা তার পরের সংস্করণ:** অ্যাপটি ইনস্টল করা যাবে। [Amazon-এর তালিকা](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) অনুযায়ী এগুলোর মধ্যে আছে Fire TV Stick 4K (2023), 4K Max (2023) এবং 4K Plus (2025)। এর মধ্যে আছে ৩য় প্রজন্মের Stick, Stick Lite এবং প্রথম 4K Max।
- **Fire OS 6 বা তার আগের সংস্করণ:** এটি ইনস্টল হবে না, কারণ আমাদের অ্যাপের Android 8 দরকার এবং [Fire OS 6 হলো Android 7.1](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html)।
- **Vega OS:** আমাদের Android ফাইল সেখানে ইনস্টল হয় না। এমন স্টিকগুলো হলো, যেমন, 4K Select এবং ২০২৬ সালের স্টিকগুলো, দেখুন [তালিকা](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html)।

না মিললে কম্পিউটার থেকে HDMI কেবল ব্যবহার করুন অথবা [নিজের সার্ভারসহ রাউটার](tv-console-router.bn.md#অভিজ্ঞদের-জন্য-রাউটার) ব্যবহার করুন।

## আমাদের Android অ্যাপ ইনস্টল করুন

1. Settings → My Fire TV → About খুলুন, ডিভাইসের নামটি বাছুন এবং মাঝের বোতামটি ৭ বার চাপুন। Developer Options দেখা যাবে।
2. Amazon Appstore থেকে ঠিকানা দিয়ে ফাইল ডাউনলোড করে এমন একটি অ্যাপ ইনস্টল করুন, যেমন Downloader।
3. Developer Options-এ ওই অ্যাপটির জন্য [অজানা উৎসের অ্যাপ অনুমোদন করুন](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (Install unknown apps)।
4. এটিতে [ডাউনলোড পাতা](https://proxyworkbench.com/download.bn.html) খুলুন এবং `android-armv7.apk` ফাইলটি নিন ([কোন ফাইলটি নেবেন](../phone/personal-vpn-android.md#which-file-to-take))। Fire TV এটি না নিলে `android-arm64.apk` নিন।
5. এটি ইনস্টল করুন, **Workbench VPN** খুলুন এবং ৩ নম্বর ধাপের অনুমতিটি আবার বন্ধ করে দিন।
6. **সংযোগ করুন** চাপুন, **বুঝেছি, সংযোগ করুন** (অপরিচিতদের সার্ভারও) অথবা **সবার জন্য উন্মুক্ত সার্ভার ছাড়া** বাছুন এবং VPN অনুরোধে সম্মতি দিন।

অপরিচিতদের সার্ভারে পাসওয়ার্ড দেবেন না বা ব্যাংক খুলবেন না।

## আমাদের Android অ্যাপে রিমোট

- তীরচিহ্নগুলো উজ্জ্বল ফ্রেমটি সরায়, মাঝের বোতাম চাপে, Back আগের পাতায় ফিরিয়ে নেয়।
- **মূল পর্দা**, **দেশগুলো** এবং **আরও** পর্যন্ত পৌঁছাতে শেষ সারির নিচে চাপুন।
- টিভিতে ক্যামেরা নেই: সেখানে আপনার নিজের সার্ভারের QR কোড স্ক্যান করা যায় না।
- অ্যাপ যদি বলে Android কোনো অনুমতির উইন্ডো দেখায়নি, তবে VPN চালু হতে পারবে না। স্থায়ী হিসেবে সেট করা অন্য কোনো VPN বন্ধ করুন। তাতেও কাজ না হলে কেবল বা রাউটার ব্যবহার করুন।

## অ্যাপ সরিয়ে ফেলুন

**সংযোগ বিচ্ছিন্ন করুন** চাপুন, তারপর Fire TV-তে Settings → Applications → Manage Installed Applications → Workbench VPN → [Uninstall](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48) খুলুন।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা প্রকল্পে লিখুন [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ।
