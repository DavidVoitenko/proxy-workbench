---
layout: guide
lang: bn
title: "Windows 7: নতুন একটি কম্পিউটার থেকে VPN শেয়ার করুন"
description: "বাড়ির নতুন একটি কম্পিউটারে চালু থাকা Proxy Workbench-এর মাধ্যমে Windows 7 পিসির ব্রাউজার ট্রাফিক পাঠান।"
entrance: open
order: 40
---

# Windows 7: নতুন একটি কম্পিউটার থেকে VPN শেয়ার করুন

[English](windows-7.md)

Windows 7-এ Proxy Workbench চলে না, তাই একটি পুরোনো Windows 7 কম্পিউটার এর বদলে একই হোম নেটওয়ার্কের নতুন একটি কম্পিউটারের VPN ব্যবহার করতে পারে।

কম্পিউটারের প্রোগ্রামটি এখনও বাংলায় পাওয়া যায় না এবং ইংরেজি দেখায়। তাই এর বোতামগুলোর নাম এখানে ইংরেজিতে, বন্ধনীর মধ্যে অর্থসহ দেওয়া হয়েছে।

1. একই হোম নেটওয়ার্কের নতুন একটি Windows, macOS বা Linux কম্পিউটারে Proxy Workbench খুলুন, **Internet** (ইন্টারনেট)-এ যান এবং **Connect** (সংযোগ করুন) চাপুন।
2. **All ways and settings → Connect a phone, a TV, a console or a router → TV and console → Console, or a TV with a proxy setting** (সব উপায় ও সেটিংস → ফোন, টিভি, কনসোল বা রাউটার সংযোগ করুন → টিভি ও কনসোল → কনসোল, বা প্রক্সি সেটিংসহ টিভি) খুলুন, তারপর **Show the address and the port** (ঠিকানা ও পোর্ট দেখান) চাপুন। **Address** (ঠিকানা) এবং **Port** (পোর্ট) (সাধারণত `8888`, `8080` বা `3128`) লিখে রাখুন।
3. Windows 7 পিসিটি একই হোম রাউটারে সংযোগ করুন (Wi-Fi বা তারে, গেস্ট নেটওয়ার্কে নয়)।
4. Windows 7-এ **Control Panel → Network and Internet → Internet Options → Connections → LAN settings** খুলুন।
5. **Use a proxy server for your LAN**-এ টিক দিন, নতুন কম্পিউটারের **Address** (ঠিকানা) ও **Port** (পোর্ট) লিখুন, **Bypass proxy server for local addresses**-এ টিক দিন এবং দুবার **OK** ক্লিক করুন।
6. Windows 7-এ একটি ওয়েব পাতা খুলুন (প্রথমবার ব্যর্থ হতে পারে), নতুন কম্পিউটারে **Yes, allow** (হ্যাঁ, অনুমতি দিন) চাপুন এবং পাতাটি রিলোড করুন।

[Microsoft Windows 7-এর নিরাপত্তা আপডেট বন্ধ করেছে](https://learn.microsoft.com/en-us/lifecycle/products/windows-7) ২০২০ সালের জানুয়ারিতে। অনলাইন ব্যাংকিং, ইমেইল পাসওয়ার্ড বা সংবেদনশীল অ্যাকাউন্টের জন্য Windows 7 ব্যবহার করবেন না, এবং অপরিচিতদের বিনামূল্যের সার্ভারের মাধ্যমে লগইন পাঠাবেন না ([এটি কতটা নিরাপদ?](is-it-safe.bn.md))।

কিছু প্রোগ্রাম Windows LAN প্রক্সি সেটিংস উপেক্ষা করে। Firefox-এ **Use system proxy settings** বেছে নিন অথবা একই ঠিকানা ও পোর্ট লিখুন। নতুন কম্পিউটার বন্ধ করা হলে বা শেয়ারিং থামানো হলে Windows 7-এ **Use a proxy server for your LAN**-এর টিক তুলে দিন, যাতে এটি আবার ইন্টারনেটে পৌঁছাতে পারে।

## কাজ না করলে

- **নতুন কম্পিউটার অনুমতি চাইছে না।** নিশ্চিত করুন যে দুটি পিসিই একই নন-গেস্ট নেটওয়ার্কে আছে। নতুন পিসির ফায়ারওয়াল ইনকামিং সংযোগ সম্পর্কে জিজ্ঞেস করলে অনুমতি দিন।
- **কাজ করছিল, কিন্তু রিস্টার্টের পর বন্ধ হয়ে গেছে।** আপনার রাউটার হয়তো নতুন কম্পিউটারকে নতুন ঠিকানা দিয়েছে। পাতাটি দেখে Windows 7-এ ঠিকানাটি হালনাগাদ করুন।
- **বন্ধ করার পর ইন্টারনেট নেই।** Windows 7-এর **LAN settings**-এ **Use a proxy server for your LAN**-এর টিক তুলে দিন।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পে লিখুন।
