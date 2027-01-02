---
layout: guide
lang: bn
title: "নিবন্ধন ছাড়া Mac-এর জন্য বিনামূল্যের VPN"
description: "কোনো অ্যাকাউন্ট বা বিজ্ঞাপন ছাড়াই macOS (Apple Silicon ও Intel)-এ Proxy Workbench ব্যবহার করুন, Safari এবং পুরো Mac মোডসহ।"
entrance: open
order: 62
---

# নিবন্ধন ছাড়া Mac-এর জন্য বিনামূল্যের VPN

[English](free-vpn-mac.md)

Proxy Workbench হলো macOS (Apple Silicon ও Intel)-এর জন্য কোনো অ্যাকাউন্ট, বিজ্ঞাপন ও নিবন্ধন ছাড়া একটি বিনামূল্যের ওপেন-সোর্স VPN। ডিফল্টভাবে এটি macOS সিস্টেম প্রক্সি সেট করে যাতে Safari ও অন্য ব্রাউজারগুলো সঙ্গে সঙ্গে কাজ করে, আর সংযোগ বিচ্ছিন্ন করলে আপনার আগের সেটিংস ফিরিয়ে দেয়।

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.bn.html">Proxy Workbench ডাউনলোড করুন</a></p>

## Mac-এ যেভাবে সংযোগ করবেন

1. [ডাউনলোড পাতা](https://proxyworkbench.com/download.bn.html) থেকে আপনার Mac-এর জন্য `.dmg` ফাইলটি নামান (অথবা Terminal দিয়ে ইনস্টল করুন: `curl -fsSL https://proxyworkbench.com/install.sh | sh`) এবং আগে এর SHA-256 চেকসামটি মিলিয়ে নিন।
2. ডিস্ক ইমেজটি খুলে Proxy Workbench-কে **Applications** ফোল্ডারে টেনে নিন।
3. অ্যাপটি চালু করুন। macOS যদি বলে এটি অ্যাপটি যাচাই করতে পারেনি, তবে **Done** ক্লিক করুন, **System Settings → Privacy & Security → Security** খুলে **Open Anyway** ক্লিক করুন ([বিস্তারিত](../program/download-warnings.md#if-your-system-warns-about-a-download))।
4. বাঁ দিক থেকে **Internet** (ইন্টারনেট) বেছে নিয়ে **Connect** (সংযোগ করুন) চাপুন। প্রক্সি সেটিংস বদলাতে সিস্টেম চাইলে আপনার macOS অ্যাডমিনিস্ট্রেটর পাসওয়ার্ড দিয়ে নিশ্চিত করুন।
5. **You are connected** (সংযুক্ত) অথবা **On, without a server** (চালু, সার্ভার ছাড়া) দেখা পর্যন্ত অপেক্ষা করুন। অ্যাপ থেকে অথবা ঘড়ির পাশের মেনু বার আইকন থেকে সংযোগ বিচ্ছিন্ন করুন।

বিনামূল্যের সার্ভার অপরিচিতদের: এগুলোর মাধ্যমে অনলাইন ব্যাংকিং, পাসওয়ার্ড বা কাজের কাগজপত্র খুলবেন না ([এটি কতটা নিরাপদ?](is-it-safe.bn.md))। যে প্রোগ্রামগুলো সিস্টেম প্রক্সি মানে না, সেগুলোর জন্য [**Entire computer** (পুরো কম্পিউটার)](whole-computer.bn.md) চালু করুন।

## macOS কেন বলে এটি অ্যাপটি যাচাই করতে পারেনি?

Mac বিল্ডটিতে এখনো পেইড Apple Developer সাইনিং নেই, তাই আসল ফাইলের ক্ষেত্রেও Gatekeeper সতর্ক করে। এই বার্তার মানে ম্যালওয়্যার পাওয়া গেছে তা নয়। **Open Anyway** ব্যবহার করার আগে ডাউনলোড পাতার SHA-256 চেকসাম মিলিয়ে নিন।

## এটি কি Safari-এর সাথে কাজ করে?

হ্যাঁ। ডিফল্ট **Browser and most programs** (ব্রাউজার ও বেশিরভাগ প্রোগ্রাম) মোডে Proxy Workbench macOS-এর HTTP ও HTTPS প্রক্সি সেটিংস হালনাগাদ করে, তাই কোনো ব্রাউজার এক্সটেনশন ছাড়াই Safari এই সংযোগ ব্যবহার করে ([Mac-এ Safari নির্দেশিকা](safari-mac.bn.md))।

## Mac-এ কি আমি আলাদা আলাদা অ্যাপ VPN দিয়ে পাঠাতে বেছে নিতে পারি?

না। কোন প্রোগ্রাম সংযোগ খুলেছে তা macOS নির্ভরযোগ্যভাবে অ্যাপকে জানায় না, তাই Mac-এ অ্যাপের তালিকা লুকানো থাকে। এর বদলে **Choose which sites go through the connection** (সংযোগের মাধ্যমে কোন সাইট যাবে বেছে নিন)-এ গিয়ে **Everything except** (এগুলো বাদে সবকিছু) অথবা **Only sites from my list** (শুধু আমার তালিকার সাইট) ব্যবহার করুন ([বিস্তারিত](whole-computer.bn.md#শুধু-কিছু-সাইট))।

## কাজ না করলে

- **Safari এখনো আপনার পুরোনো দেশ দেখাচ্ছে।** macOS সেটিংসে iCloud Private Relay সাময়িকভাবে বন্ধ করুন অথবা [**Entire computer** (পুরো কম্পিউটার)](whole-computer.bn.md) চালু করুন ([Safari নির্দেশিকা](safari-mac.bn.md))।
- **Open Anyway বোতামটি দেখা যাচ্ছে না।** আগে অ্যাপটি একবার চালু করুন যাতে macOS চেষ্টাটি নথিভুক্ত করে; বোতামটি প্রায় এক ঘণ্টার জন্য দেখা যায়।
- **Done বোতাম নেই।** আপনার macOS 14 বা তার পুরোনো। **Cancel** চাপুন, **Applications**-এ Control চেপে ধরে অ্যাপটিতে ক্লিক করুন, **Open** এবং তারপর আবার **Open** বেছে নিন।
- **অন্য একটি VPN চালু আছে।** আগে অন্য VPN-টি বন্ধ করুন, অথবা দেখুন [সংযুক্ত, কিন্তু কিছুই খুলছে না](connected-but-nothing-opens.bn.md)।
- **ক্র্যাশের পর ইন্টারনেট নেই।** প্রক্সি সেটিংস ফিরিয়ে আনতে Proxy Workbench আবার খুলুন, অথবা [VPN-এর পর ইন্টারনেট ঠিক করুন](fix-internet.bn.md) অনুসরণ করুন।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পে লিখুন।
