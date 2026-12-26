---
layout: guide
lang: bn
title: "Huawei ফোন বা ট্যাবলেটে VPN"
description: "Workbench VPN ইনস্টল করতে না প্রক্সি ব্যবহার করতে আপনার Huawei ডিভাইসে EMUI/HarmonyOS 2 থেকে 4 নাকি HarmonyOS NEXT (5+) চলছে তা দেখুন।"
entrance: open
order: 2.3
---

# Huawei ফোন বা ট্যাবলেটে VPN

[English](huawei.md)

আপনি একটি Huawei ডিভাইসে Workbench VPN চান, কিন্তু `.apk` ফাইলটি ইনস্টল হবে নাকি কম্পিউটারের প্রক্সি লাগবে তা পরিষ্কার নয়।

## Android সামঞ্জস্যতা পরীক্ষা করুন

Settings → About phone দেখুন ([Huawei সহায়তা](https://consumer.huawei.com/en/support/) এবং [Huawei Developers](https://developer.huawei.com/consumer/en/)):

| সিস্টেম সংস্করণ | Workbench VPN চলবে? | কী করবেন |
| --- | --- | --- |
| EMUI 10 থেকে 14 | ডিভাইসটি Android 10 বা নতুন হলে | নিচের ধাপ অনুযায়ী সরাসরি Workbench VPN ইনস্টল করুন |
| Android অ্যাপ সমর্থনসহ HarmonyOS 2 থেকে 4 | ডিভাইসটি Android 10 বা নতুন হলে | নিচের ধাপ অনুযায়ী সরাসরি Workbench VPN ইনস্টল করুন |
| EMUI 9 বা পুরোনো (Android 9 বা পুরোনো) | না | [কম্পিউটার](tv-console-router.bn.md#old-phone) বা [অন্য ফোন](share-from-phone.bn.md) থেকে Wi-Fi প্রক্সি ব্যবহার করুন |
| HarmonyOS NEXT / HarmonyOS 5+ | না | Android `.apk` ফাইল চলে না; [কম্পিউটার](tv-console-router.bn.md), [অন্য ফোন](share-from-phone.bn.md), বা [রাউটার](home-router.bn.md) থেকে প্রক্সি ব্যবহার করুন |

## EMUI 10+ বা HarmonyOS 2 থেকে 4 (Android)-এ ইনস্টল করুন

1. [ডাউনলোড পাতা](https://proxyworkbench.com/download.bn.html#android) খুলে `ARM64` `.apk` ফাইলটি ডাউনলোড করুন।
2. Settings → Security (বা Security & privacy) → More settings → Install apps from external sources খুলে আপনার ব্রাউজারকে অনুমতি দিন।
3. ডাউনলোড করা `.apk` খুলুন। HarmonyOS App Guard অ্যাপটি AppGallery থেকে নয় বলে সতর্ক করলে শুধু আমাদের অফিসিয়াল পাতা থেকে ডাউনলোড করা এবং SHA-256 মিলিয়ে দেখা থাকলেই এগিয়ে যান।
4. Workbench VPN খুলে **শুরু করুন**, তারপর **সংযোগ করুন** চাপুন এবং VPN অনুরোধে সম্মতি দিন।
5. দ্বিতীয় ধাপের বাহ্যিক উৎসের অনুমতি বন্ধ করুন। চাইলে Settings → Battery → App launch খুলে Workbench VPN খুঁজুন, Manage automatically বন্ধ করুন এবং Run in background চালু রাখুন, যাতে ফোনটি VPN বন্ধ করে না দেয়।

বিনামূল্যের সার্ভার অপরিচিত লোকের, যারা আপনি কোন সাইট দেখেন তা দেখতে পায়। এগুলোতে ব্যাংক ও পাসওয়ার্ড এড়িয়ে চলুন ([এটি কতটা নিরাপদ?](is-it-safe.bn.md))।

## কাজ না হলে

- ফাইলটি খোলে না বা অসামঞ্জস্যপূর্ণ বলে। আপনার ডিভাইসে সম্ভবত HarmonyOS NEXT (5+) অথবা EMUI 9 বা পুরোনো চলছে। [কম্পিউটার](tv-console-router.bn.md) বা [Android ফোন](share-from-phone.bn.md) থেকে Wi-Fi প্রক্সি, অথবা [নিজস্ব সার্ভারসহ রাউটার](home-router.bn.md) ব্যবহার করুন।
- সিস্টেম ম্যালওয়্যার বা ভাইরাস জানায়। সাথে সাথে থামুন এবং সতর্কতাটি এড়িয়ে যাবেন না; ডাউনলোড পাতায় ফাইলটির SHA-256 যাচাই করুন।
- স্ক্রিন বন্ধ হলে VPN বিচ্ছিন্ন হয়। পঞ্চম ধাপের App launch ব্যাটারি সেটিংস পরীক্ষা করুন।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা প্রকল্পকে লিখুন [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ।
