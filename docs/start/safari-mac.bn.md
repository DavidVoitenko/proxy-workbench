---
layout: guide
lang: bn
title: "Proxy Workbench-এর মাধ্যমে Mac-এ Safari ব্যবহার করুন"
description: "ব্রাউজার এক্সটেনশন ছাড়াই macOS সিস্টেম প্রক্সি সেটিংস ব্যবহার করে Proxy Workbench-এর মাধ্যমে Safari চালান।"
entrance: open
order: 41
---

# Proxy Workbench-এর মাধ্যমে Mac-এ Safari ব্যবহার করুন

[English](safari-mac.md)

আপনি Mac-এ Safari ব্যবহার করেন এবং সেটিকে Proxy Workbench-এর মাধ্যমে চালাতে চান, কারণ আমাদের ব্রাউজার এক্সটেনশন Safari-র বদলে Chrome ও Firefox-এ কাজ করে।

কম্পিউটারের প্রোগ্রামটি এখনও বাংলায় পাওয়া যায় না এবং ইংরেজি দেখায়। তাই এর বোতামগুলোর নাম এখানে ইংরেজিতে, বন্ধনীর মধ্যে অর্থসহ দেওয়া হয়েছে।

1. আপনার Mac-এ Proxy Workbench খুলুন, বাঁ দিক থেকে **Internet** (ইন্টারনেট) বেছে নিন এবং **Connect** (সংযোগ করুন) চাপুন।
2. **You are connected** (সংযুক্ত) অথবা **On, without a server** (চালু, সার্ভার ছাড়া) লেখা আসা পর্যন্ত অপেক্ষা করুন। ডিফল্ট **Browser and most programs** (ব্রাউজার ও বেশিরভাগ প্রোগ্রাম) মোডে Proxy Workbench আপনার সক্রিয় নেটওয়ার্ক সার্ভিসে macOS-এর HTTP ও HTTPS প্রক্সি সেট করে এবং Safari তা নিজে থেকেই ব্যবহার করে ([Apple প্রক্সি সেটিংস](https://support.apple.com/guide/mac-help/mchlp2591/mac))।
3. নেটওয়ার্ক প্রক্সি সেটিংস বদলানোর জন্য macOS যদি আপনার অ্যাডমিনিস্ট্রেটর পাসওয়ার্ড চায়, তাহলে সিস্টেম উইন্ডোতে সেটি নিশ্চিত করুন।
4. Safari খুলুন এবং সাইটগুলো কোন ঠিকানা দেখছে তা পরীক্ষা করুন ([গতি ও ঠিকানা পরীক্ষা করুন](check-connection.bn.md))। অ্যাপে **On, without a server** (চালু, সার্ভার ছাড়া) দেখালে সাইটগুলো তখনও আপনার নিজের ঠিকানাই দেখে।
5. কাজ শেষ হলে অ্যাপে অথবা ঘড়ির পাশে Mac মেনু বারে **Disconnect** (সংযোগ বিচ্ছিন্ন করুন) চাপুন। Proxy Workbench আগের macOS প্রক্সি সেটিংস ফিরিয়ে আনে।

অপরিচিতদের বিনামূল্যের সার্ভারের মাধ্যমে পাসওয়ার্ড লিখবেন না বা ব্যাংকিং খুলবেন না ([এটি কতটা নিরাপদ?](is-it-safe.bn.md))।

## কাজ না করলে

- **Safari প্রক্সি এড়িয়ে যাচ্ছে বা আপনার আগের দেশ দেখাচ্ছে।** **System Settings → Apple Account → iCloud → Private Relay**-তে গিয়ে [iCloud Private Relay](https://support.apple.com/en-us/102602) দেখুন এবং Proxy Workbench ব্যবহার করার সময় সেটি থামিয়ে রাখুন, অথবা [**Entire computer** (পুরো কম্পিউটার)](whole-computer.bn.md) চালু করুন।
- **macOS কী প্রয়োগ করেছে তা দেখতে চান।** Safari-তে **Safari → Settings → Advanced → Proxies → Change Settings** খুলুন ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac))।
- **আগে থেকেই অন্য একটি VPN চালু আছে।** সেটি বন্ধ করুন অথবা দেখুন [ব্রাউজ করার সময় অন্য একটি VPN চালু রাখুন](../vpn/connection-control.md#keep-another-vpn-on-while-browsing)।
- **ক্র্যাশের পর ইন্টারনেট নেই।** Proxy Workbench আবার খুলুন যাতে এটি সেটিংস ফিরিয়ে আনে, অথবা দেখুন [VPN-এর পরে ইন্টারনেট ঠিক করুন](fix-internet.bn.md)।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পে লিখুন।
