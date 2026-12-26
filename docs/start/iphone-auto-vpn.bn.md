---
layout: guide
lang: bn
title: "iPhone-এ VPN নিজে থেকে চালু: অচেনা Wi-Fi ও বাছাই করা অ্যাপ"
description: "Shortcuts, Connect On Demand এবং আমাদের কনফিগারেশন প্রোফাইল জেনারেটর কী সমর্থন করে তা ব্যবহার করে iPhone-এ VPN নিজে থেকে চালু করার উপায়।"
entrance: open
order: 14.1
---

# iPhone-এ VPN নিজে থেকে চালু: অচেনা Wi-Fi ও বাছাই করা অ্যাপ

[English](iphone-auto-vpn.md)

কম্পিউটার ছাড়াই Apple-এর **Shortcuts** অ্যাপ ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) এবং [Karing](https://apps.apple.com/app/id6472431552) দিয়ে কোনো বাছাই করা অ্যাপ খুললে বা বাড়ির Wi-Fi ছাড়লে iPhone-এ VPN নিজে থেকে চালু করা যায়। VPN সব সময় চালু রাখতে iOS-এর **Connect On Demand** ব্যবহার করুন ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web))।

## বাছাই করা অ্যাপের সঙ্গে

অ্যাপের বাইরে থেকে টানেল চালু করার জন্য Hiddify-এর কোনো Shortcuts অ্যাকশন নেই, তাই **Karing** ব্যবহার করুন। আগে Karing-এর ভেতর থেকে একবার হাতে সংযোগ করুন, যাতে iOS VPN কনফিগারেশনটি সংরক্ষণ করে রাখে।

1. **Shortcuts** খুলে **Automation** ট্যাবে যান।
2. **+** চেপে **App** বেছে নিন।
3. যে অ্যাপটি চান সেটি বাছুন, **Is Opened** রাখা অবস্থায় **Run Immediately** বেছে **Next** চাপুন।
4. **New Blank Automation** চাপুন, **Karing** খুঁজে তার VPN চালু-বন্ধের অ্যাকশনটি যোগ করুন এবং **ON** সুইচটি চালু করুন।
5. **Done** চাপুন। অ্যাপ বন্ধ করলে VPN বন্ধ করতে চাইলে **Is Closed** এবং সুইচটি বন্ধ রেখে দ্বিতীয় একটি অটোমেশন তৈরি করুন।

iOS-এর কিছু সংস্করণে Karing-এর Shortcuts সুইচটি অবস্থা ঠিকমতো বদলাতে পারে না: এমন হলে সরাসরি Karing-এর ভেতরে ঢালটিতে চাপ দিন।

## অচেনা Wi-Fi-তে

Shortcuts যেকোনো অচেনা Wi-Fi-এর বদলে নির্দিষ্ট নামওয়ালা নেটওয়ার্কে কাজ করে, তাই আপনার বাড়ির নেটওয়ার্কটি বাছুন:

1. **Shortcuts**-এ **Automation → + → Wi-Fi** খুলুন ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios))।
2. আপনার বাড়ির নেটওয়ার্ক বেছে নিয়ে সেখান থেকে বিচ্ছিন্ন হওয়ার বিকল্পটি বাছুন, **Run Immediately** দিন এবং VPN চালু করার জন্য **Karing** অ্যাকশনটি যোগ করুন।
3. বাড়ির নেটওয়ার্কে যুক্ত হলে **Karing** বন্ধ করার জন্য দ্বিতীয় একটি অটোমেশন তৈরি করুন।

VPN সব সময় চালু রাখতে **Settings → VPN** খুলুন, **Karing**-এর পাশের “i” চিহ্নে চাপুন এবং **Connect On Demand** চালু করুন (অথবা Karing-এর ভেতরে **Always keep connected**)।

VPN নিজে থেকেই বারবার চালু হয়ে গেলে এবং তা বন্ধ করতে চাইলে [যেকোনো VPN বন্ধ বা সরানোর উপায়](turn-off-vpn.bn.md) দেখুন।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা প্রকল্পে লিখুন [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ।
