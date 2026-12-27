---
layout: guide
lang: bn
title: "দূর থেকে বাড়ির কম্পিউটার ব্যবহার"
description: "কম্পিউটার চালু রাখুন। HOST-এর জায়গায় বাইরে থেকে পৌঁছানো যায় এমন ঠিকানা দিন। প্রিভিউ কোনো পোর্ট খোলে না। CGNAT হলে রিলে লাগতে পারে।"
entrance: open
order: 34.4
---

# দূর থেকে বাড়ির কম্পিউটার ব্যবহার

[English](home-pc-remote.md)

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## 1. WireGuard · UDP 51820

কম্পিউটার চালু রাখুন। HOST-এর জায়গায় বাইরে থেকে পৌঁছানো যায় এমন ঠিকানা দিন। প্রিভিউ কোনো পোর্ট খোলে না। CGNAT হলে রিলে লাগতে পারে।

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
```

## 2. CODE → WireGuard

একই কম্পিউটারে দুই মিনিটের মধ্যে CODE-এর জায়গায় নিশ্চিতকরণ কোড দিন। দ্বিতীয় কমান্ড অপেক্ষা করলে একবারের আমন্ত্রণটি দিন।

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

শুধু ক্লায়েন্ট প্রোফাইলটি গোপনে অন্য ডিভাইসে পাঠান। পরের প্রোফাইলটি বাড়িতে প্রয়োগ করুন। দুই প্রান্তেই WireGuard ও ফায়ারওয়াল সেট করুন। সরাসরি সংযোগ VPN-এর বাইরে যায়।

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

টানেল বন্ধ করুন। PEER_ID-এর জায়গায় ডিভাইসের আইডি দিন। অনুমতি বাতিল বা মেয়াদ শেষ হলে বাড়িতে নতুন প্রোফাইল প্রয়োগ করুন।

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[ভ্রমণে বাড়ির ইন্টারনেট](home-exit.bn.md) · [বন্ধুর সঙ্গে Minecraft](minecraft-with-friend.bn.md)

কিছু কাজ করছে না? AI-কে জিজ্ঞেস করুন বা [Telegram](https://t.me/david1799) অথবা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পের টিমকে লিখুন।
