---
layout: guide
lang: bn
title: "Amazon Fire ট্যাবলেটে VPN"
description: "আপনার Fire ট্যাবলেটে Fire OS 7 নাকি তার পুরোনো সংস্করণ চলছে দেখে নিন, তারপর Workbench VPN ইনস্টল করুন বা Wi-Fi প্রক্সি ব্যবহার করুন।"
entrance: open
order: 3.7
---

# Amazon Fire ট্যাবলেটে VPN

[English](amazon-fire-tablet.md)

Amazon Fire ট্যাবলেটে Google Play থাকে না, আর পুরোনো Fire OS সংস্করণগুলো Workbench VPN (Android অ্যাপ)-এর জন্য বেশি পুরোনো।

## আপনার Fire OS সংস্করণ দেখে নিন

Fire OS সংস্করণ দেখতে **Settings → Device Options → System Updates** খুলুন ([Amazon-এর ট্যাবলেট মডেলের তালিকা](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices) দেখুন):

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8) (Android 11, API 30-এর ওপর ভিত্তি করে) Android সংস্করণের শর্ত পূরণ করে। উদাহরণ হিসেবে আছে Fire 7 (১২তম প্রজন্ম, ২০২২), Fire HD 8 (১২তম প্রজন্ম, ২০২২ ও ২০২৪), Fire HD 10 (১৩তম প্রজন্ম, ২০২৩) এবং Fire Max 11 (১৩তম প্রজন্ম, ২০২৩)।
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7) (Android 9-এর ওপর ভিত্তি করে) হলেও চলবে।
- Fire OS 6 (Android 7.1-এর ওপর ভিত্তি করে) বা পুরোনো সংস্করণ: Workbench VPN-এর জন্য Android 8 বা পরের সংস্করণ লাগে এবং এটি ইনস্টল হবে না। [ফোন](share-from-phone.bn.md) বা [কম্পিউটার](tv-console-router.bn.md#old-phone) থেকে Wi-Fi প্রক্সি, অথবা একটি [রাউটার](home-router.bn.md) ব্যবহার করুন।

## Fire OS 7+-এ Android অ্যাপ ইনস্টল করুন

1. ট্যাবলেটে Silk Browser খুলুন, [ডাউনলোড পাতায়](https://proxyworkbench.com/download.bn.html#android) যান এবং `ARM64` `.apk` ফাইলটি ডাউনলোড করুন। এটি ইনস্টল না হলে `ARMv7` চেষ্টা করুন।
2. **Settings → Security & Privacy → Apps from Unknown Sources** (অথবা Install unknown apps) খুলুন।
3. Silk Browser (অথবা যে Files অ্যাপ দিয়ে `.apk` ফাইলটি খুলবেন) কে অ্যাপ ইনস্টল করার অনুমতি দিন।
4. ডাউনলোড করা `.apk` ফাইলটি খুলে **Install** চাপুন।
5. ধাপ ২-এর একই সেটিংয়ে ফিরে গিয়ে অনুমতিটি আবার বন্ধ করে দিন।
6. Workbench VPN খুলুন, **শুরু করুন**, তারপর **সংযোগ করুন** চাপুন এবং VPN-এর অনুমতি নিশ্চিত করুন।

বিনামূল্যের সার্ভারগুলো অপরিচিত লোকের, আর আপনি কোন সাইট ভিজিট করেন তারা তা দেখতে পারে। এগুলোর মাধ্যমে ব্যাংকের কাজ ও পাসওয়ার্ড ব্যবহার এড়িয়ে চলুন ([এটি কতটা নিরাপদ?](is-it-safe.bn.md))।

## কাজ না হলে

- **“There was a problem parsing the package.”** বেশির ভাগ সময় ট্যাবলেটে Fire OS 6 বা তার পুরোনো সংস্করণ (Android 7.1 বা পুরোনো) চলে, অথবা ডাউনলোড অসম্পূর্ণ হয়েছে। ফাইলটি মুছে আগে আপনার Fire OS সংস্করণ দেখে নিন।
- ভুল আর্কিটেকচারের ত্রুটি। একই ডাউনলোড পাতা থেকে `ARMv7` `.apk` চেষ্টা করুন।
- অজানা ডেভেলপার সম্পর্কে সতর্কবার্তা। Amazon Appstore-এর বাইরে এটি স্বাভাবিক। কোনো সতর্কবার্তায় ম্যালওয়্যার বা ভাইরাসের কথা থাকলে থেমে যান এবং নিরাপত্তা পরীক্ষা বন্ধ করবেন না।
- অন্য উপায় দরকার। [কম্পিউটার](tv-console-router.bn.md#old-phone) বা [Android ফোন](share-from-phone.bn.md) থেকে Wi-Fi প্রক্সির মাধ্যমে VPN শেয়ার করুন।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা প্রকল্পে লিখুন [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ।
