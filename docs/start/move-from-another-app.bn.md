---
layout: guide
lang: bn
title: "অন্য VPN অ্যাপ থেকে চলে আসুন"
description: "মানানসই সার্ভার লিংক, সাবস্ক্রিপশন ও সাইটের ব্যতিক্রমগুলো Proxy Workbench-এ নিয়ে আসুন।"
entrance: both
order: 4.5
---

# অন্য VPN অ্যাপ থেকে চলে আসুন

[English](move-from-another-app.md)

আপনি অন্য কোনো VPN বা প্রক্সি অ্যাপ থেকে Proxy Workbench-এ আসছেন এবং সংযোগ না ভেঙে নিজের সার্ভার ও সাইটের তালিকা নিয়ে আসতে চান।

**যা স্থানান্তর করা যায়:** লিংক (`vless://`, `vmess://`, `ss://`, Outline-সহ, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`, AmneziaVPN থেকে `vpn://`), `https://` সাবস্ক্রিপশন, Clash/Mihomo YAML, sing-box JSON, Xray/V2Ray JSON, SIP008 JSON, WireGuard/AmneziaWG `.conf`, Base64 তালিকা ও `.pwopen`।

**যা স্থানান্তর করা যায় না:** OpenVPN (`.ovpn`), IKEv2, SoftEther এবং শুধু ইমেইল ও পাসওয়ার্ড দিয়ে লগইন করা বন্ধ পেইড-VPN অ্যাপ। কোনো সেবাদাতা অ্যাকাউন্ট প্যানেলে WireGuard `.conf` ফাইল দিলে তার বদলে সেটি ইমপোর্ট করতে পারেন।

কম্পিউটারের প্রোগ্রামটি এখনও বাংলায় পাওয়া যায় না এবং ইংরেজি দেখায়। তাই এর বোতামগুলোর নাম এখানে ইংরেজিতে, বন্ধনীর মধ্যে অর্থসহ দেওয়া হয়েছে।

1. আপনার পুরোনো অ্যাপে (যেমন Hiddify, v2rayN, Nekobox, Clash, Outline, WireGuard বা AmneziaVPN) সার্ভার লিংক বা সাবস্ক্রিপশন URL কপি করুন অথবা কনফিগ ফাইল এক্সপোর্ট করুন। কীগুলো গোপন রাখুন।
2. পুরোনো VPN অ্যাপটি সংযোগ বিচ্ছিন্ন করে বন্ধ করুন, যাতে দুটি অ্যাপ একে অপরকে বাধা না দেয় ([যেকোনো VPN কীভাবে বন্ধ বা মুছবেন](turn-off-vpn.bn.md))।
3. Proxy Workbench খুলুন, **Internet** (ইন্টারনেট)-এ যান এবং **I have my own proxy** (আমার নিজের প্রক্সি আছে) চাপুন।
4. আপনার লিংক বা `https://` সাবস্ক্রিপশন পেস্ট করুন, অথবা `.conf`, YAML বা JSON ফাইল নিতে **What else fits → Open the file** (আর কী মানায় → ফাইলটি খুলুন) চাপুন। Android-এ খুলুন **আরও → নিজের সার্ভার বা প্রক্সি**, তারপর পেস্ট করুন, **QR কোড স্ক্যান করুন** অথবা **ফাইল খুলুন** চাপুন।
5. **Check and connect** (পরীক্ষা করে সংযোগ করুন) চাপুন। সরাসরি যাওয়ার মতো সাইটের ব্যতিক্রম (যেমন আপনার ব্যাংক) থাকলে সেগুলো যোগ করুন **All ways and settings → Choose which sites go through the connection → Everything except** (সব উপায় ও সেটিংস → সংযোগ দিয়ে কোন সাইট যাবে বেছে নিন → এগুলো ছাড়া সব) অংশে ([VPN দিয়ে কী যাবে বেছে নিন](whole-computer.bn.md))।

## কাজ না করলে

- **অ্যাপ ফাইলটি চিনতে পারছে না।** `.ovpn`, IKEv2 ও SoftEther কনফিগ আমাদের ইঞ্জিন সমর্থন করে না। দেখুন আপনার সেবাদাতা VLESS, Shadowsocks বা WireGuard এক্সপোর্ট দেয় কি না।
- **কোনো সার্ভার সাড়া দিচ্ছে না।** নিশ্চিত করুন পুরোনো VPN পুরোপুরি বন্ধ আছে এবং আপনার কী-এর মেয়াদ শেষ হয়নি ([নিজের সার্ভার সংযোগ করুন](i-have-a-key.bn.md))।
- **Proxy Workbench নিজেই অন্য কম্পিউটারে নিচ্ছেন।** এর বদলে [নতুন কম্পিউটারে নিন](new-computer.bn.md) ব্যবহার করুন।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পে লিখুন।
