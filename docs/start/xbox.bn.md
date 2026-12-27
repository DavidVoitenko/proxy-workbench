---
layout: guide
lang: bn
title: "VPN-এর মাধ্যমে Xbox: হটস্পট, কেবল বা রাউটার"
description: "Xbox-এ কোনো প্রক্সি সেটিং নেই। কার্যকর উপায়: Windows হটস্পট, কম্পিউটার থেকে কেবল, অথবা রাউটার।"
entrance: open
order: 19
---

# VPN-এর মাধ্যমে Xbox: হটস্পট, কেবল বা রাউটার

[English](xbox.md)

Xbox Series X|S এবং Xbox One-এর নেটওয়ার্ক মেনুতে কোনো প্রক্সি সেটিং নেই। Settings → General → Network settings → Advanced settings-এ শুধু IP, DNS, alternate MAC address, alternate port এবং QoS tags আছে। ফোন বা কম্পিউটারের ঠিকানা ও পোর্ট এখানে বসানো যায় না। পুরো কম্পিউটারের জন্য VPN চালু রেখে Windows কম্পিউটার অথবা একটি রাউটার ব্যবহার করুন।

**কী লাগবে:** একটি Xbox Series X|S বা Xbox One, এবং Proxy Workbench চালিত Windows কম্পিউটার অথবা আপনার নিজের সার্ভারসহ একটি রাউটার।

**যে বোতামটি দরকার: Entire computer (পুরো কম্পিউটার)**

## Windows কম্পিউটারে মোবাইল হটস্পট

কম্পিউটারের প্রোগ্রামটি এখনও বাংলায় পাওয়া যায় না এবং ইংরেজি দেখায়। তাই এর বোতামগুলোর নাম এখানে ইংরেজিতে, বন্ধনীর মধ্যে অর্থসহ দেওয়া হয়েছে।

1. Windows-এ Proxy Workbench খুলে বাঁ দিক থেকে **Internet** (ইন্টারনেট) বেছে নিন। অ্যাপটি নেই? [ডাউনলোড করুন](https://proxyworkbench.com/download.bn.html) এবং [নিরাপদে খুলুন](../program/download-warnings.md#if-your-system-warns-about-a-download)। **Connect** (সংযোগ করুন) চাপুন।
2. **All ways and settings** (সব উপায় ও সেটিংস) খুলে **Entire computer** (পুরো কম্পিউটার) চালু করুন। Windows অনুমতি চাইলে **Yes** চাপুন এবং **All browsers and apps** (সব ব্রাউজার ও অ্যাপ) আসা পর্যন্ত অপেক্ষা করুন। দেখুন [VPN-এর মাধ্যমে কী যাবে বেছে নিন](whole-computer.bn.md)।
3. Windows-এ Settings → Network & internet → Mobile hotspot খুলুন। কোন ইন্টারনেট সংযোগ শেয়ার করবেন বেছে নিন, Wi-Fi নিন, নেটওয়ার্কের নাম ও পাসওয়ার্ড লিখে রাখুন এবং Mobile hotspot চালু করুন।
4. Xbox-এ Xbox বোতাম চাপুন, Profile & system → Settings → General → Network settings খুলুন এবং ওই Windows Wi-Fi নেটওয়ার্কে সংযোগ করুন।

কিছু Windows সংস্করণে Mobile hotspot VPN টানেলের বদলে সরাসরি ফিজিক্যাল Wi-Fi বা Ethernet অ্যাডাপ্টার শেয়ার করে। Xbox স্টোর বা অ্যাপ VPN-এর দেশ দেখছে কি না পরীক্ষা করুন; যদি Xbox তবুও আপনার সাধারণ ঠিকানা বা অঞ্চল দেখায়, তবে নিচের Ethernet কেবল পদ্ধতি বা রাউটার ব্যবহার করুন।

## Windows কম্পিউটার থেকে Ethernet কেবল

1. একটি Ethernet কেবল দিয়ে Xbox-কে Windows কম্পিউটারের সঙ্গে যুক্ত করুন। Proxy Workbench-এ **Entire computer** (পুরো কম্পিউটার) চালু রাখুন।
2. Windows-এ Win+R চাপুন, `ncpa.cpl` লিখে Enter চাপুন। সক্রিয় VPN নেটওয়ার্ক অ্যাডাপ্টারের Properties খুলুন, Sharing ট্যাবে যান, এই কম্পিউটারের ইন্টারনেট সংযোগ দিয়ে অন্য নেটওয়ার্ক ব্যবহারকারীদের সংযোগের অনুমতি দিন এবং Xbox যুক্ত থাকা Ethernet অ্যাডাপ্টারটি বেছে নিন।
3. Xbox-এ Profile & system → Settings → General → Network settings → Advanced settings খুলুন। IP settings এবং DNS settings অটোমেটিক রাখুন।

## একটি রাউটার

Xbox-এর জন্য এটি সবচেয়ে নির্ভরযোগ্য উপায়, আর কম্পিউটার বন্ধ রাখলেও চলে। এর জন্য [আপনার নিজের সার্ভার](i-have-a-key.bn.md) দরকার। Proxy Workbench-এ **All ways and settings → Connect a phone, a TV, a console or a router** → **Router** (সব উপায় ও সেটিংস → ফোন, টিভি, গেম কনসোল বা রাউটার সংযোগ করুন → রাউটার) খুলে WireGuard বা OpenClash-এর জন্য ফাইল সংরক্ষণ করুন। দেখুন [টিভি, গেম কনসোল বা রাউটার](tv-console-router.bn.md) এবং [রাউটার সেটআপ](../phone/other-devices.md#router)।

রাউটারের সঙ্গে Ethernet কেবল দিয়ে যুক্ত, সব সময় চালু থাকে এবং Docker আছে এমন Linux কম্পিউটার থাকলে আপনি [পুরো বাড়ির জন্য VPN](home-gateway.bn.md)-ও ব্যবহার করতে পারেন: রাউটার না বদলে Xbox-এর IP, Gateway ও DNS ওই কনটেইনারের দিকে দিন। UDP-এর মাধ্যমে অনলাইন গেম ও ভয়েস চ্যাটের জন্য বিনামূল্যের সার্ভারের চেয়ে আপনার নিজের সার্ভার তবুও ভালো।

## Xbox Cloud Gaming

[Microsoft-এর প্রয়োজনীয়তা](https://support.xbox.com/en-US/help/games-apps/cloud-gaming/getting-started-cloud-gaming) অনুযায়ী ক্লাউড গেমিংয়ের জন্য Ethernet বা 5 GHz Wi-Fi-তে অন্তত 20 Mbps ডাউনলোড গতি (1080p-এর জন্য সর্বোচ্চ 18 Mbps এবং 1440p-এর জন্য সর্বোচ্চ 30 Mbps), কম লেটেন্সি ও কম প্যাকেট লস দরকার। কম্পিউটারে [গতি ও ঠিকানা](check-connection.bn.md) পরীক্ষা করুন; Android-এ **আরও → গেম ও কল** এবং **আরও → গতি ও ঠিকানা** খুলুন ([Android](phone-android.bn.md))। বিনামূল্যের সার্ভার খুব কমই স্থির স্ট্রিম ধরে রাখতে পারে; [আপনার নিজের সার্ভার](i-have-a-key.bn.md) ব্যবহার করুন।

## কাজ করছে কি না কীভাবে বুঝবেন

Xbox-এ Test network connection চালান এবং স্টোর বা কোনো ভিডিও অ্যাপ খুলুন: এটি VPN-এর দেশ দেখাবে।

## কী এর মধ্য দিয়ে যায় এবং কীভাবে আগের অবস্থায় ফিরবেন

- Windows টানেল বা রাউটারের মাধ্যমে স্টোর, ভিডিও ও ডাউনলোড VPN ব্যবহার করে; UDP-তে অনলাইন গেম ও ভয়েস রাউটারে নিজের সার্ভার দিয়ে সবচেয়ে ভালো চলে।
- কাজ শেষে Windows-এ Mobile hotspot বা ইন্টারনেট শেয়ার বন্ধ করুন এবং Xbox আবার বাড়ির Wi-Fi-তে যুক্ত করুন।

## কাজ না হলে

- **Xbox আপনার সাধারণ ঠিকানা দেখছে।** Windows Mobile hotspot VPN এড়িয়ে গেছে: Ethernet কেবল শেয়ার বা রাউটার ব্যবহার করুন।
- **অনলাইন গেম বা ভয়েস চ্যাট কাজ করছে না।** প্রায়ই বিনামূল্যের সার্ভারে UDP বা NAT-এর সমস্যা হয়: অন্য সার্ভার বা রাউটারে নিজের সার্ভার চেষ্টা করুন।
- **কেবল খুলে ফেলার পর ইন্টারনেট নেই।** অটোমেটিক IP ও DNS দিয়ে Xbox আবার বাড়ির Wi-Fi-তে যুক্ত করুন।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পে লিখুন।
