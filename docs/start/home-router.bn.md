---
layout: guide
lang: bn
title: "নিজস্ব VPN সার্ভারের জন্য রাউটার ফাইল তৈরি করুন"
description: "ছয় ধরনের রাউটারের জন্য WireGuard প্রোফাইল অথবা OpenClash-এর জন্য VLESS প্রোফাইল বানান। অফলাইনে ফাইল পরীক্ষা করুন এবং ফেরার উপায় রাখুন।"
entrance: open
order: 34.1
---

# নিজস্ব VPN সার্ভারের জন্য রাউটার ফাইল তৈরি করুন

[English](home-router.md)

আপনার [নিজস্ব সার্ভার](own-server.bn.md) এবং রাউটারের জন্য আলাদা একটি ক্লায়েন্ট প্রোফাইল লাগবে। একই WireGuard ক্লায়েন্ট প্রোফাইল একসঙ্গে ফোনে ব্যবহার করবেন না। রাউটারে বিনামূল্যের উন্মুক্ত তালিকা রাখবেন না। কমান্ডটি একটি স্থানীয় ফাইল নেয় এবং সার্ভারটি কার তা যাচাই করতে পারে না।

## ফাইলটি তৈরি করুন

1. **আগে কম্পিউটারে ব্যাকআপ সংরক্ষণ করুন।** বর্তমান DNS, রাউট, ডিভাইস নিয়ম এবং VPN সেটিংস লিখে রাখুন। পরীক্ষার সময় রাউটারে তার দিয়ে যুক্ত থাকুন। একটি নতুন প্রোফাইল নাম ব্যবহার করুন।
2. Proxy Workbench ইনস্টল করা Linux বা macOS-এ একটি ব্যক্তিগত স্থানীয় ফোল্ডারে আপনার প্রোফাইলটি `input.conf` নামে সংরক্ষণ করুন। সীমা ১৬ KiB। একটি সাধারণ ফাইল ব্যবহার করুন এবং চাবিটি কমান্ড লাইনে দেবেন না।
3. নিচের সারণির প্রথম কলাম থেকে একটি নাম বেছে নিন। যেমন Keenetic-এর জন্য চালান:

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. ইমপোর্টের আগে `router-kit/steps.txt` খুলুন। প্রোগ্রামটি অফলাইনে প্রোফাইল পরীক্ষা করে, `0600` অনুমতিসহ ইমপোর্ট ফাইল লেখে এবং রাউটারকে অপরিবর্তিত রাখে। প্রতিবার একটি নতুন ফোল্ডার বেছে নিন। ফোল্ডার ও ব্যাকআপ ব্যক্তিগত রাখুন।

WireGuard-এর জন্য একটি সাধারণ ক্লায়েন্ট ফাইল দরকার, যেখানে একটি interface, একটি peer, একটি IPv4 ঠিকানা এবং `AllowedIPs = 0.0.0.0/0` থাকবে। IPv6 ঠিকানা দিলে তার সঙ্গে `::/0` দিন। শুধু IPv4 প্রোফাইলেও IPv6 ট্রাফিক টানেল এড়িয়ে যাওয়া ঠেকাতে `::/0` দেওয়া যায়। স্ক্রিপ্ট, সার্চ ডোমেইন, AmneziaWG এবং একে অপরের ওপর পড়া রাউট প্রত্যাখ্যান করা হয়। প্রোগ্রামটি একটি পরিষ্কার `home.conf` লেখে এবং আবার পার্স করে। ইমপোর্টের আগে আপনার মডেলে IPv6, DNS ও অতিরিক্ত ঘরের সমর্থন আছে কি না দেখুন।

VLESS হলো [OpenClash](https://github.com/vernesong/OpenClash) এবং সামঞ্জস্যপূর্ণ Mihomo কোর সহ `openwrt`-এর জন্য। ইনপুট ফাইলে TLS সনদ যাচাই বা Reality সহ একটি VLESS লিংক সংরক্ষণ করুন। কমান্ডটি `home.yaml` তৈরি করবে। OpenClash-এ **Config Manage → Upload** ব্যবহার করুন। চালু করার আগে এর রাউটিং ও DNS সেটিংস পরীক্ষা করুন। এটি OpenWrt-এর জন্য আলাদা একটি প্যাকেজ। সারণির অন্য কোনো লক্ষ্য এই কমান্ডে VLESS গ্রহণ করে না।

## WireGuard কোথায় ইমপোর্ট করবেন

আপনার মডেলের নির্মাতার নির্দেশিকা ব্যবহার করুন। নাম করা ক্লায়েন্ট বা ইমপোর্ট অপশন না থাকলে এখানেই থামুন।

| নাম | ইমপোর্ট ও রাউটিং |
| --- | --- |
| `openwrt` | [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js) সহ [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client)। Network → Interfaces-এ `pwhome` নামে একটি WireGuard VPN ইন্টারফেস যোগ করুন। Load configuration ব্যবহার করুন। ফায়ারওয়াল জোন, ফরওয়ার্ডিং এবং Route Allowed IPs পরীক্ষা করুন। একটি ডিফল্ট রাউট পুরো বাড়িতে প্রভাব ফেলতে পারে। |
| `keenetic` | WireGuard সহ [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html)। Other connections → WireGuard-এ Import from a file বেছে নিন। [টানেল দিয়ে ইন্টারনেট অ্যাক্সেস](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) এবং সংযোগের অগ্রাধিকার পরীক্ষা করুন। |
| `mikrotik` | `wg-import config-file` সহ [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/)। Files-এ `home.conf` আপলোড করুন, তারপর `steps.txt`-এর ইমপোর্ট কমান্ডটি চালান। ইমপোর্টের পর আপলোড করা ফাইলটি মুছে দিন। ইন্টারফেস ঠিকানা, রাউট, ফায়ারওয়াল এবং source NAT পরীক্ষা করুন। শুধু ইমপোর্ট করলেই টিভি VPN দিয়ে যায় না। |
| `asus-merlin` | WireGuard Client সহ [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog)। VPN → VPN Client-এ WireGuard বেছে নিন, ফাইলটি ইমপোর্ট করুন এবং VPN Director-এ ডিভাইসের নিয়ম দিন। |
| `gl-inet` | [GL.iNet ফার্মওয়্যার 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/)। VPN → WireGuard Client-এ হাতে একটি প্রোফাইল যোগ করে ফাইলটি আপলোড করুন। VPN Dashboard-এ প্রোফাইল ও ডিভাইস বেছে নিন। |
| `fritzbox` | [WireGuard প্রোভাইডার ইমপোর্ট সহ FRITZ!OS](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/)। Internet → Permit Access → VPN (WireGuard)-এ একটি নেটওয়ার্ক সংযোগ যোগ করুন। রিমোট সাইডের জন্য বিদ্যমান কনফিগারেশন বেছে নিন এবং ফাইলটি ইমপোর্ট করুন। কোন ডিভাইসগুলো এটি ব্যবহার করবে তা দেখে নিন। |

## পরীক্ষা ও আগের অবস্থায় ফেরানো

চালু করার আগে DNS, IPv6 এবং টানেল বন্ধ হয়ে গেলে ট্রাফিক বন্ধ রাখার সুবিধা পরীক্ষা করুন। না হলে রাউটার সরাসরি ট্রাফিক পাঠাতে পারে। সম্ভব হলে একটি ডিভাইস দিয়ে শুরু করুন। [এর ঠিকানা পরীক্ষা করুন](check-connection.bn.md) এবং নিশ্চিত করুন যে VPN সার্ভার বিচ্ছিন্ন করলে একটি নতুন পাতা লোড হওয়া বন্ধ হয়।

ফেরাতে আপনার নতুন ডিভাইস নিয়মটি সরান, নতুন প্রোফাইল বন্ধ করে মুছে দিন, তারপর আগের রাউট, ফায়ারওয়াল ও DNS ফিরিয়ে আনুন। OpenWrt-এ `ifdown pwhome` শুধু ওই নামে তৈরি ইন্টারফেসটি বন্ধ করে। OpenClash-এর জন্য এটি বন্ধ করে আগের ফাইল ও মোড ফিরিয়ে আনুন। MikroTik-এ বন্ধ করার আগে ইন্টারফেসের নাম দেখে নিন। পুরো ব্যাকআপ ফেরালে পরের পরিবর্তনগুলোও বাতিল হবে এবং রাউটার রিবুট হবে। আগে `steps.txt`-এর আলাদা ধাপগুলো পড়ুন।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা প্রকল্পকে লিখুন [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ।
