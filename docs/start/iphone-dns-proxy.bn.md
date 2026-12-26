---
layout: guide
lang: bn
title: "এক ফাইলে এনক্রিপ্ট করা DNS এবং এক লাইনের Wi-Fi প্রক্সি"
description: "কোনো অ্যাপ ছাড়া iPhone-এর জন্য Proxy Workbench-এ ইতিমধ্যে যা আছে: এনক্রিপ্ট করা DNS প্রোফাইল এবং এক লাইনের স্বয়ংক্রিয় Wi-Fi প্রক্সি।"
entrance: open
order: 14.6
---

# এক ফাইলে এনক্রিপ্ট করা DNS এবং এক লাইনের Wi-Fi প্রক্সি

[English](iphone-dns-proxy.md)

দুটি সুবিধাই Proxy Workbench-এ আগে থেকে আছে এবং একই Wi-Fi-এ থাকা একটি কম্পিউটারের মাধ্যমে কাজ করে: এনক্রিপ্ট করা DNS প্রোফাইল টার্মিনাল থেকে দেওয়া হয়, আর এক লাইনের Wi-Fi প্রক্সি সরাসরি ডেস্কটপ অ্যাপের ভেতরেই রয়েছে। বাড়ির Wi-Fi-এর বাইরে কোনোটিই পূর্ণাঙ্গ VPN-এর বিকল্প নয়।

## এক ফাইলে এনক্রিপ্ট করা DNS (iOS 14 এবং তার পরের সংস্করণ)

একটি `.mobileconfig` প্রোফাইল Cloudflare (`cloudflare`), Google (`google`), Quad9 (`quad9`) বা AdGuard (`adguard`)-এর মাধ্যমে DNS অনুসন্ধান এনক্রিপ্ট করে। এটি VPN নয়: এটি শুধু সাধারণ বাধা থেকে DNS প্রশ্নগুলো আড়াল করে এবং আপনার IP ঠিকানা বদলায় না ([প্রক্সি, VPN, Tor না কি DNS](vpn-proxy-tor-dns.bn.md))।

1. কম্পিউটারের টার্মিনালে চালান:

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   আপনি `cloudflare`-এর বদলে `google`, `quad9` বা `adguard` বসাতে পারেন।
2. একই Wi-Fi-এ থাকা iPhone-এর ক্যামেরা দিয়ে QR কোডটি স্ক্যান করুন এবং পাতাটি **Safari**-তে খুলুন (অন্য ব্রাউজার প্রোফাইল ইনস্টল করবে না)। আপনার কম্পিউটারের সনদ নিয়ে সতর্কবার্তাটি স্বাভাবিক: ঠিকানা মিলে গেলেই শুধু এগিয়ে যান।
3. **Download the setting** (সেটিং ডাউনলোড করুন) এবং **Allow** চাপুন।
4. ৮ মিনিটের মধ্যে **Settings → Profile Downloaded** খুলে **Install** চাপুন ([Apple](https://support.apple.com/102400))।

পরে প্রোফাইলটি সরাতে **Settings → General → VPN & Device Management** খুলে **Remove Profile** চাপুন ([Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web))। ওয়েবসাইটে এখনই ডেস্কটপ বোতাম বা সরাসরি `.mobileconfig` ডাউনলোডের সুবিধা নেই: আপাতত এটি শুধু টার্মিনাল থেকেই কাজ করে। আরও বিস্তারিত: [কম্পিউটার থেকে ফোন যুক্ত করুন](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone)।

## Wi-Fi-তে এক লাইনের প্রক্সি

এতে iPhone-এ কোনো অ্যাপ ছাড়াই Safari এবং বেশির ভাগ অ্যাপ আপনার কম্পিউটারের Proxy Workbench সংযোগ দিয়ে চলে ([Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios))।

কম্পিউটারের প্রোগ্রামটি এখনও বাংলায় পাওয়া যায় না এবং ইংরেজি দেখায়। তাই এর বোতামগুলোর নাম এখানে ইংরেজিতে, বন্ধনীর মধ্যে অর্থসহ দেওয়া হয়েছে।

1. কম্পিউটারে **Internet** (ইন্টারনেট) খুলুন, **Connect** (সংযোগ করুন) চাপুন এবং **You are connected** (আপনি সংযুক্ত) দেখানো পর্যন্ত অপেক্ষা করুন।
2. **All ways and settings** (সব উপায় ও সেটিংস) → **Connect a phone, a TV, a console or a router** (ফোন, টিভি, কনসোল বা রাউটার যুক্ত করুন) → **iPhone** → **Without apps, over this Wi-Fi** (অ্যাপ ছাড়া, এই Wi-Fi-এ) চাপুন। (টার্মিনালে: `proxy-workbench unblock share --wifi`।)
3. iPhone-এ QR কোডটি স্ক্যান করে **Copy the address** (ঠিকানা কপি করুন) চাপুন।
4. **Settings → Wi-Fi** খুলে আপনার নেটওয়ার্কের পাশের “i” চিহ্নে চাপুন, নিচে **Configure Proxy** খুলে **Automatic** বাছুন, **URL** ঘরে ঠিকানাটি পেস্ট করুন এবং **Save** চাপুন।
5. ফোনের পাতায় ফিরে **Check** (যাচাই করুন) চাপুন।

**সীমাবদ্ধতা:** এটি শুধু কম্পিউটার একই Wi-Fi-এ চালু থাকলেই কাজ করে (কাছে কম্পিউটার ছাড়া দূরবর্তী এক লাইনের প্রক্সি নেই)। কল, গেম, মেইল এবং কিছু মেসেঞ্জার কম্পিউটার এড়িয়ে চলে যায়। কাজ শেষে **Configure Proxy** আবার **Off** করে দিন, নইলে কম্পিউটার বন্ধ থাকলে সাইট আটকে থাকবে। আরও বিস্তারিত: [iPhone যুক্ত করুন: তিনটি উপায়](phone-iphone.bn.md#2-অ্যাপ-ছাড়া-এই-wi-fi-এর-মাধ্যমে)।

আপনার কম্পিউটার বিনামূল্যের সার্ভার ব্যবহার করলে অপরিচিত লোকেরা তা চালায় এবং আপনি কোন সাইট খোলেন তা দেখতে পায়। এগুলোর মাধ্যমে পাসওয়ার্ড লিখবেন না বা ব্যাংকের সাইট খুলবেন না।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা প্রকল্পে লিখুন [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ।
