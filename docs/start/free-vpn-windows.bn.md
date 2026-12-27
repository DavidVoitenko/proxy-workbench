---
layout: guide
lang: bn
title: "নিবন্ধন ছাড়া Windows-এর জন্য বিনামূল্যের VPN"
description: "কোনো অ্যাকাউন্ট বা বিজ্ঞাপন ছাড়াই Windows 10 বা 11-এ Proxy Workbench ইনস্টল করুন, ফাইলটি যাচাই করুন এবং এক বোতামে সংযোগ করুন।"
entrance: open
order: 61
---

# নিবন্ধন ছাড়া Windows-এর জন্য বিনামূল্যের VPN

[English](free-vpn-windows.md)

Proxy Workbench হলো Windows 10 ও 11 (64-bit)-এর জন্য কোনো অ্যাকাউন্ট, বিজ্ঞাপন ও কাগজপত্র ছাড়া একটি বিনামূল্যের ওপেন-সোর্স VPN। **Connect** (সংযোগ করুন) চাপলে আপনার ব্রাউজারের সেটিংস সহজে ফিরিয়ে আনার ব্যবস্থা রেখেই অ্যাপটি একটি সচল সার্ভার বা প্রক্সি খুঁজে নেয়।

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.bn.html">Proxy Workbench ডাউনলোড করুন</a></p>

## Windows-এ যেভাবে সংযোগ করবেন

1. [ডাউনলোড পাতা](https://proxyworkbench.com/download.bn.html) থেকে Windows ইনস্টলার (অথবা পোর্টেবল আর্কাইভ) নামিয়ে খোলার আগে এর SHA-256 চেকসাম মিলিয়ে নিন। আপনি PowerShell-ও ব্যবহার করতে পারেন: `irm https://proxyworkbench.com/install.ps1 | iex` ([এক কমান্ডের বিস্তারিত](connect.bn.md#one-command))।
2. ফাইলটি চালান। Windows যদি “Windows protected your PC” দেখায়, তবে **More info** এবং তারপর **Run anyway** ক্লিক করুন ([কেন সতর্ক করে](../program/download-warnings.md#if-your-system-warns-about-a-download))।
3. Proxy Workbench খুলুন, বাঁ দিক থেকে **Internet** (ইন্টারনেট) বেছে নিন এবং **Connect** (সংযোগ করুন) চাপুন।
4. বিনামূল্যের সার্ভার সম্পর্কে প্রথমবারের নোটটি পড়ুন: অপরিচিতরা এগুলো চালায় এবং আপনি কোন সাইট খোলেন তা দেখে। **Got it, connect** (বুঝেছি, সংযোগ করুন), অথবা সেগুলো বাদ দিতে **Only without other people’s servers** (শুধু অন্যদের সার্ভার ছাড়া) চাপুন।
5. **You are connected** (সংযুক্ত) অথবা **On, without a server** (চালু, সার্ভার ছাড়া) আসা পর্যন্ত অপেক্ষা করুন। ব্রাউজারের বাইরের অ্যাপের জন্য [**Entire computer** (পুরো কম্পিউটার)](whole-computer.bn.md) চালু করুন। কাজ শেষ হলে **Disconnect** (সংযোগ বিচ্ছিন্ন করুন) চাপুন।

বিনামূল্যের সার্ভার অপরিচিতদের: সাধারণ পাতা ও ভিডিওর জন্য ঠিক আছে, তবে পাসওয়ার্ড, ব্যাংকিং বা কাজের কাগজপত্রের জন্য নয় ([এটি কতটা নিরাপদ?](is-it-safe.bn.md))। সোর্স কোড AGPL-3.0-only লাইসেন্সে উন্মুক্ত।

## Windows SmartScreen ইনস্টলার নিয়ে সতর্ক করে কেন?

Windows বিল্ডটিতে এখনো পেইড প্রকাশকের সাইনিং নেই, তাই আসল ফাইলের ক্ষেত্রেও SmartScreen “Unknown publisher” দেখায়। আগে ডাউনলোড পাতায় SHA-256 চেকসাম মিলিয়ে নিন এবং Smart App Control বা অ্যান্টিভাইরাস সতর্কতা কখনো বন্ধ করবেন না।

## এটি কি Windows 7-এ বা Smart App Control চালু রেখে কাজ করে?

Proxy Workbench Windows 7-এ চলে না; এর বদলে একটি পুরোনো PC একই হোম নেটওয়ার্কের নতুন কম্পিউটার থেকে সংযোগ নিতে পারে ([Windows 7 নির্দেশিকা](windows-7.bn.md))। Smart App Control সাইনিং ছাড়া অ্যাপ আটকে দেয়, তাই সেটি চালু রাখুন এবং অন্য কম্পিউটার বা একটি [Android ফোন](phone-android.bn.md) ব্যবহার করুন।

## Windows-এ কি আমি শুধু একটি প্রোগ্রাম VPN দিয়ে চালাতে পারি?

হ্যাঁ। **All ways and settings → Choose which sites go through the connection → Programs** (সব উপায় ও সেটিংস → সংযোগের মাধ্যমে কোন সাইট যাবে বেছে নিন → প্রোগ্রাম)-এ গিয়ে **Only these programs through the VPN** (শুধু এই প্রোগ্রামগুলো VPN দিয়ে) বাছুন, প্রোগ্রামটি যোগ করুন এবং **Whole computer, every program (VPN)** (পুরো কম্পিউটার, প্রতিটি প্রোগ্রাম) চালু করুন ([বিস্তারিত](one-program.bn.md))।

## কাজ না করলে

- **অ্যান্টিভাইরাস `mihomo-` সরিয়ে দিচ্ছে।** ওটি অ্যাপের সাথে থাকা ওপেন-সোর্স নেটওয়ার্ক হেল্পার। অ্যান্টিভাইরাস বন্ধ না করে [নির্দিষ্ট ধাপগুলো](../program/download-warnings.md#the-antivirus-removes-only-the-network-component) অনুসরণ করুন।
- **শুধু ব্রাউজার VPN ব্যবহার করছে।** [**Entire computer** (পুরো কম্পিউটার)](whole-computer.bn.md) চালু করুন এবং Windows-এর অনুমতি ডায়ালগ নিশ্চিত করুন।
- **ক্র্যাশের পর ইন্টারনেট নেই।** প্রক্সি সেটিংস ফিরিয়ে আনতে Proxy Workbench আবার খুলুন, অথবা পড়ুন [VPN-এর পর ইন্টারনেট ঠিক করুন](fix-internet.bn.md)।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পে লিখুন।
