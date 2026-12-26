---
layout: guide
lang: bn
title: "পুরো Linux একটি ঠিকানা দিয়ে পাঠান"
description: "একটি পরীক্ষামূলক চালু ও যাচাইসহ পুরো Linux সিস্টেমকে একটি প্রক্সি বা সার্ভার ঠিকানা দিয়ে পাঠান।"
entrance: expert
order: 36
---

# পুরো Linux একটি ঠিকানা দিয়ে পাঠান

[English](linux-whole-system.md)

ব্রাউজারের প্রক্সি সেটিংস টার্মিনাল টুল, ব্যাকগ্রাউন্ড সেবা এবং অনেক Linux অ্যাপকে সরাসরিই যেতে দেয়। একটি প্রস্তুত কমান্ড ও পরীক্ষা দিয়ে আপনি পুরো Linux মেশিনকে একটি ঠিকানা দিয়ে পাঠাতে পারেন।

পূর্ণ সুরক্ষা (`--device --kill-switch`) root হিসেবে চলে এবং Linux কার্নেল 5.12 বা তার নতুন সংস্করণ লাগে (স্বয়ংক্রিয় শুরুর জন্য `systemd`)। প্রতিটি ব্যবহারকারীর কী আলাদা থাকে, তাই প্রতি ধাপে `sudo` রাখুন।

1. root-এর জন্য Mihomo অংশটি ইনস্টল করুন: `sudo proxy-workbench unblock install`।
2. আপনার ঠিকানা সংরক্ষণ করুন (`socks5://user:pass@host:port`, `http://...`-এর মতো প্রক্সি বা `vless://...`, `wireguard://...`-এর মতো সার্ভার লিংক): `sudo proxy-workbench unblock add` চালিয়ে লাইনটি পেস্ট করুন ও Ctrl+D চাপুন। স্কিম ছাড়া সাধারণ `host:port` প্রক্সির জন্য `--kind socks5` বা `--kind http` যোগ করুন।
3. প্রথমে পাঁচ মিনিটের পরীক্ষামূলক চালু দিয়ে শুরু করুন, যাতে সংযোগ হারালে সবকিছু নিজেই আগের অবস্থায় ফিরে আসে:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   SSH দিয়ে যুক্ত থাকলে অ্যাপ SSH পোর্ট খুঁজে সেটি খোলা রাখে। পোর্ট না পেলে `--open-port 22` যোগ করুন। যাচাই করার পর `--try-minutes 5` সরিয়ে দিন (অথবা পাবলিক সার্ভারের জন্য `--own`-এর বদলে `--auto --agree` দিন)।
4. দ্বিতীয় একটি টার্মিনালে অবস্থা ও দৃশ্যমান বাইরের ঠিকানা পরীক্ষা করুন:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. `Ctrl+C` অথবা `sudo proxy-workbench unblock down` দিয়ে সংযোগ বিচ্ছিন্ন করুন। Linux-এর সাথে স্বয়ংক্রিয়ভাবে চালু করতে:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

কম্পিউটারের প্রোগ্রামটি এখনও বাংলায় পাওয়া যায় না এবং ইংরেজি দেখায়। তাই এর বোতামগুলোর নাম এখানে ইংরেজিতে, বন্ধনীর মধ্যে অর্থসহ দেওয়া হয়েছে।

উইন্ডোসহ Linux ডেস্কটপে এর বদলে **Internet → All ways and settings → Entire computer** (ইন্টারনেট → সব উপায় ও সেটিংস → পুরো কম্পিউটার) চালু করুন (`polkit`/`pkexec` লাগে; দেখুন [VPN দিয়ে কী যাবে বেছে নিন](whole-computer.bn.md))।

## কাজ না করলে

- **অন্য একটি VPN (WireGuard, Tailscale) চালু আছে।** `--device` সেই টানেল অক্ষত রাখতে বাধা দেয়; আগে সেটি বন্ধ করুন অথবা সরাসরি SSH দিয়ে লগইন করুন।
- **Root বলছে কোনো কী নেই।** `sudo` ছাড়া `add` চালালে কী সাধারণ ব্যবহারকারীর কাছে সংরক্ষিত হয়েছে; `sudo proxy-workbench unblock add` চালান।
- **ভেতরে আসা কোনো সার্ভিস পোর্ট খোলা রাখতে হবে।** `--open-port PORT` যোগ করুন (হোস্টের নিজের TCP; কিল সুইচের কারণে Docker কনটেইনার বন্ধই থাকে)।
- **আরও বিস্তারিত।** দেখুন [স্ক্রিন ছাড়া একটি Linux সার্ভার](../vpn/linux-server.md)।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পে লিখুন।
