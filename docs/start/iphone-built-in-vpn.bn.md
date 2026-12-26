---
layout: guide
lang: bn
title: "iPhone-এর বিল্ট-ইন VPN: কী পারে আর কী পারে না"
description: "কেন iPhone Settings আপনার নিজের IKEv2 সার্ভার সমর্থন করে, কিন্তু VLESS, WireGuard বা খোলা সার্ভার তালিকা নয়।"
entrance: open
order: 14.8
---

# iPhone-এর বিল্ট-ইন VPN: কী পারে আর কী পারে না

[English](iphone-built-in-vpn.md)

আপনি App Store থেকে কোনো অ্যাপ ইনস্টল না করেই শুধু Apple-এর বিল্ট-ইন **Settings → VPN** অথবা `.mobileconfig` প্রোফাইল দিয়ে iPhone-এ VPN চালাতে চান।

- **যা করতে পারে:** হাতে লিখে অথবা `.mobileconfig` প্রোফাইলের মাধ্যমে **আপনার নিজের IKEv2 সার্ভারে** (যেমন strongSwan) সংযোগ করতে পারে, আধুনিক এনক্রিপশনসহ (যেমন AES-256-GCM ও SHA2-256), ইউজারনেম ও পাসওয়ার্ড (EAP), সার্টিফিকেট বা শেয়ার করা কী, MOBIKE এবং On-Demand নিয়মসহ। iPhone এনক্রিপ্টেড DNS-এর জন্যও `.mobileconfig` প্রোফাইল নেয় (`proxy-workbench unblock share --dns`), তবে শুধু DNS কোনো VPN নয়।
- **যা করতে পারে না:** Apple-এর বিল্ট-ইন ক্লায়েন্ট `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` বা `WireGuard` সমর্থন করে না। বিল্ট-ইন VPN সেটিংস দিয়ে খোলা সার্ভার তালিকা সংযুক্ত হয় না। Proxy Workbench-এর নিজস্ব সার্ভার সেটআপ IKEv2-এর বদলে Mihomo ইনস্টল করে, তাই অ্যাপ তৈরি করা `.mobileconfig` VPN প্রোফাইল দেয় না। এছাড়া IKEv2-এ ট্রাফিকের কোনো ছদ্মবেশ নেই, তাই যে নেটওয়ার্ক VPN প্রোটোকল ছাঁকে সেখানে এটি সহজেই আটকে যায়।

1. আগে থেকেই নিজের IKEv2 সার্ভার থাকলে **Settings → General → VPN & Device Management → VPN → Add VPN Configuration** খুলুন, **IKEv2** বেছে নিন, Server, Remote ID, Local ID এবং আপনার লগইন বা সার্টিফিকেট লিখে চালু করুন।
2. আপনার IKEv2 সার্ভার থেকে `.mobileconfig` ফাইল পেলে সেটি **Safari**-তে খুলুন (অন্য ব্রাউজার শুধু ফাইলটি সংরক্ষণ করে), **Allow** চাপুন এবং ৮ মিনিটের মধ্যে **Settings → Profile Downloaded → Install** খুলুন ([Apple](https://support.apple.com/102400))।
3. কম্পিউটার ছাড়া iPhone-এ আমাদের খোলা সার্ভার তালিকা অথবা VLESS, Trojan, Shadowsocks বা WireGuard কী ব্যবহার করতে App Store থেকে একটি বিনামূল্যের অ্যাপ ইনস্টল করুন: দেখুন [আপনার iPhone: উপযুক্ত একটি উপায়](iphone.bn.md) এবং [iPhone-এর জন্য পাঁচটি বিনামূল্যের অ্যাপ](iphone-apps.bn.md)।
4. অ্যাপ ইনস্টল করা না গেলে এবং একই Wi-Fi-তে একটি কম্পিউটার থাকলে এক-লাইনের Wi-Fi প্রক্সি বা এনক্রিপ্টেড DNS প্রোফাইল ব্যবহার করুন: দেখুন [এনক্রিপ্টেড DNS ও Wi-Fi প্রক্সি](iphone-dns-proxy.bn.md)।

## কাজ না করলে

- **বিল্ট-ইন IKEv2 Connecting-এ আটকে থাকে বা কেটে যায়।** নেটওয়ার্কটি হয়তো IKEv2 (UDP 500/4500) আটকে রাখছে, অথবা সার্ভার পুরোনো সাইফার ব্যবহার করছে যা নতুন iOS বাদ দিয়েছে। [Hiddify বা Karing](iphone.bn.md)-এ ছদ্মবেশী প্রোটোকলে চলে যান।
- **ডাউনলোড করা `.mobileconfig` হারিয়ে গেছে।** ৮ মিনিটের মধ্যে **Settings → Profile Downloaded** থেকে ইনস্টল করুন। পুরোনো প্রোফাইলগুলো **Settings → General → VPN & Device Management** থেকে মুছে ফেলুন।
- **আপনার iPhone-এর জন্য কোন উপায় ভালো বুঝতে পারছেন না।** [আপনার iPhone: উপযুক্ত একটি উপায়](iphone.bn.md)-এ তিনটি ছোট প্রশ্নের উত্তর দিন।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পে লিখুন।
