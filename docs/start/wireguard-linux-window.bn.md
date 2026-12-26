---
layout: guide
lang: bn
title: "উইন্ডোসহ Linux-এ WireGuard"
description: "Linux-এ Proxy Workbench উইন্ডোতে আপনার WireGuard বা AmneziaWG .conf ফাইলটি সংযোগ করুন।"
entrance: expert
order: 37
---

# উইন্ডোসহ Linux-এ WireGuard

[English](wireguard-linux-window.md)

Linux-এ আপনার কাছে একটি WireGuard `.conf` ফাইল আছে এবং হাতে `wg-quick` চালানোর বদলে Proxy Workbench উইন্ডো থেকে সংযোগ করতে চান।

Proxy Workbench আগে থেকেই Linux-এ `.conf` ফাইল ব্যবহারের দুটি উপায় সমর্থন করে: **Internet** (ইন্টারনেট) উইন্ডোতে এটি পেস্ট করা (WireGuard এবং AmneziaWG উভয়ই সমর্থন করে), অথবা NetworkManager-এ একটি অস্থায়ী প্রোফাইল নিবন্ধন করা।

কম্পিউটারের প্রোগ্রামটি এখনও বাংলায় পাওয়া যায় না এবং ইংরেজি দেখায়। তাই এর বোতামগুলোর নাম এখানে ইংরেজিতে, বন্ধনীর মধ্যে অর্থসহ দেওয়া হয়েছে।

1. Linux-এ Proxy Workbench খুলুন এবং বাঁ দিক থেকে **Internet** (ইন্টারনেট) বেছে নিন। অ্যাপটি নেই? [ডাউনলোড করুন](https://proxyworkbench.com/download.bn.html) এবং [নিরাপদে খুলুন](../program/download-warnings.md#if-your-system-warns-about-a-download)।
2. একটি টেক্সট এডিটরে আপনার `.conf` ফাইলটি খুলুন এবং এর সবকিছু কপি করুন (`[Interface]` এবং `[Peer]` দুটোই)। টার্মিনাল থেকে একবার ফাইলটি পড়তে চাইলে `proxy-workbench unblock add --file tunnel.conf` চালান এবং ধাপ ৩ বাদ দিন।
3. **I have my own proxy** (আমার নিজের প্রক্সি আছে) চাপুন, ঘরের মধ্যে লেখাটি পেস্ট করুন এবং **Check and connect** (পরীক্ষা করে সংযোগ করুন) চাপুন।
4. **You are connected** (সংযুক্ত) লেখা আসা পর্যন্ত অপেক্ষা করুন। ব্রাউজারের বাইরের অ্যাপগুলোকেও WireGuard দিয়ে পাঠাতে **All ways and settings** (সব উপায় ও সেটিংস) খুলে **Entire computer** (পুরো কম্পিউটার) চালু করুন (দেখুন [VPN-এর মাধ্যমে কী যাবে বেছে নিন](whole-computer.bn.md))।
5. স্বাভাবিক ইন্টারনেটে ফিরতে চাইলে **Disconnect** (সংযোগ বিচ্ছিন্ন করুন) চাপুন।

## নেটিভ NetworkManager মোড (কী পেস্ট না করে)

কোনো টেক্সট বক্সে কী পেস্ট না করেই Linux NetworkManager দিয়ে টানেল চালাতে চাইলে `PROXY_WORKBENCH_HOST_VPN=1` দিয়ে Desktop চালু করুন (প্রয়োজন NetworkManager, `nmcli`, JSON-সহ `busctl` এবং PyGObject)। গেটওয়েতে LAN অ্যাক্সেস বন্ধ করুন, **Gateway → Temporary WireGuard** (গেটওয়ে → অস্থায়ী WireGuard) খুলুন, আপনার `.conf` ফাইলের পুরো পাথ লিখুন (অনুমতি `0400` বা `0600`), তারপর **Review registration → Register profile** (নিবন্ধন পর্যালোচনা করুন → প্রোফাইল নিবন্ধন করুন) এবং **Preview connect → Connect VPN** (সংযোগের প্রাক্‌দর্শন → VPN সংযোগ করুন) চাপুন। সম্পূর্ণ প্রয়োজনীয়তা: [WireGuard প্রোফাইল গাইড](../vpn/wireguard-profile.md) (রুশ ভাষায়)।

## কাজ না করলে

- **লেখাটি চিনতে পারছে না।** নিশ্চিত করুন যে আপনি `[Interface]` (`PrivateKey`, `Address`) এবং `[Peer]` (`PublicKey`, `Endpoint`) দুটোই পুরোপুরি কপি করেছেন।
- **Linux-এ Entire computer (পুরো কম্পিউটার) লুকানো আছে।** `polkit` (`pkexec`) ইনস্টল করুন এবং Proxy Workbench রিস্টার্ট করুন।
- **Temporary WireGuard (অস্থায়ী WireGuard) ফাইলটি প্রত্যাখ্যান করছে।** `chmod 600 file.conf` চালান, LAN গেটওয়ে অ্যাক্সেস বন্ধ করুন এবং `PreUp`/`PostUp` কমান্ড বা AmneziaWG ফিল্ডগুলো সরিয়ে দিন। AmneziaWG-এর জন্য ওপরের **Internet** (ইন্টারনেট) ট্যাবের ধাপগুলো ব্যবহার করুন।
- **কীগুলো গোপন রাখা দরকার।** কখনোই কোনো চ্যাট বা পাবলিক রিপোর্টে `.conf` ফাইল বা এর কী পাঠাবেন না।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পে লিখুন।
