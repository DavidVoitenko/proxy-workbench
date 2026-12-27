---
layout: guide
lang: bn
title: "টার্মিনাল থেকে Proxy Workbench চালান"
description: "অ্যাপের উইন্ডো না খুলেই সংযোগ করুন, অবস্থা ও সাইট পরীক্ষা করুন এবং সংযোগ বিচ্ছিন্ন করুন।"
entrance: expert
order: 35
---

# টার্মিনাল থেকে Proxy Workbench চালান

[English](terminal-control.md)

আপনি উইন্ডো না খুলেই টার্মিনাল থেকে সংযোগ করতে, কোনো সাইট খোলে কি না পরীক্ষা করতে ও সংযোগ বিচ্ছিন্ন করতে চান, অথবা আগে থেকেই চালু থাকা কোনো সংযোগ নিয়ন্ত্রণ করতে চান।

Python প্যাকেজের সঙ্গে কমান্ডটি হলো `proxy-workbench`। Windows ইনস্টলারের ক্ষেত্রে এটি হলো `proxy-workbench-cli`।

1. সংযোগের কম্পোনেন্টটি না থাকলে একবার ইনস্টল করুন: `proxy-workbench unblock install`। ডাউনলোড বন্ধ থাকলে `--file FILE` দিয়ে সংরক্ষিত একটি Mihomo আর্কাইভ বা `.pwopen` ফাইল দিন।
2. ঐচ্ছিক: `proxy-workbench unblock add` (লাইনটি পেস্ট করে Ctrl+D চাপুন) অথবা `proxy-workbench unblock add --file FILE` দিয়ে আপনার নিজের কী বা প্রক্সি সংরক্ষণ করুন। স্বয়ংক্রিয় মোডের জন্য এই ধাপটি বাদ দিন।
3. সংযোগ করুন এবং এই টার্মিনালটি খোলা রাখুন:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   প্রশ্ন ছাড়াই পাবলিক সার্ভার অনুমোদন করতে `--agree` যোগ করুন, অথবা শুধু আপনার নিজের কী ব্যবহার করতে `--own` ব্যবহার করুন। `--system-proxy` বাদ দিলে শুধু একটি লোকাল `127.0.0.1:PORT` প্রক্সি (HTTP এবং SOCKS5) পাবেন। পাঁচ মিনিট পর নিজে থেকেই সংযোগ বিচ্ছিন্ন করতে `--try-minutes 5` যোগ করুন।
4. দ্বিতীয় একটি টার্মিনালে অবস্থা ও সাইট পরীক্ষা করুন:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   সাইটের নাম না দিলে `check` AI সেবাগুলো পরীক্ষা করে।
5. প্রথম টার্মিনালে `Ctrl+C` চেপে সংযোগ বিচ্ছিন্ন করুন, অথবা অন্য টার্মিনাল থেকে `proxy-workbench unblock down` চালান।
6. স্ক্রিপ্টের জন্য `up`, `status`, `check` বা `down`-এর সঙ্গে `--json` যোগ করুন।

## কাজ না করলে

- **কম্পোনেন্ট নেই (`core_missing`)।** আগে `proxy-workbench unblock install` চালান, অথবা `up`-এর সঙ্গে `--archive FILE` যোগ করুন।
- **কোনো কী সংরক্ষিত নেই।** `proxy-workbench unblock add` চালান অথবা `up`-এ `--auto --agree` দিন।
- **অন্য টার্মিনাল সংযোগটি দেখতে পাচ্ছে না।** দুটি কমান্ডেই একই `--data FOLDER` দিন।
- **ক্র্যাশের পর নেটওয়ার্ক সেটিংস বদলানো অবস্থায় রয়ে গেছে।** `proxy-workbench unblock recover` চালান।
- **আরও অপশন।** দেখুন [সংযোগ সম্পর্কে সবকিছু](../vpn/connection-control.md) এবং [স্ক্রিন ছাড়া একটি Linux সার্ভার](../vpn/linux-server.md)।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পে লিখুন।
