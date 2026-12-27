---
layout: guide
lang: bn
title: "Janitor AI-এর জন্য প্রক্সি: মডেলের ঠিকানা, নেটওয়ার্ক প্রক্সি নয়"
description: "কেন IP:port প্রক্সি Janitor AI-এর Proxy ট্যাবে মানায় না এবং এর বদলে কী লিখবেন।"
entrance: open
order: 6.5
---

# Janitor AI-এর জন্য প্রক্সি: মডেলের ঠিকানা, নেটওয়ার্ক প্রক্সি নয়

[English](janitor-ai-proxy.md)

আপনি "proxy for Janitor AI" খুঁজে `IP:port` ঠিকানা পেয়েছেন, অথবা Proxy Workbench-এর `127.0.0.1` ঠিকানাটি Janitor AI-এর **Proxy** ট্যাবে পেস্ট করে ত্রুটি দেখেছেন।

Janitor AI (**API Settings → Proxy**)-এ **Proxy** শব্দটির অর্থ **OpenAI-সামঞ্জস্যপূর্ণ AI মডেল API ঠিকানা** (যেমন OpenRouter-এর মতো মডেল সেবার `https://` URL), এটি HTTP বা SOCKS5 নেটওয়ার্ক প্রক্সি নয়।

1. নেটওয়ার্ক সংযোগ ও মডেল URL আলাদা রাখুন। আপনার নেটওয়ার্কে Janitor AI ওয়েবসাইটটি নিজেই না খুললে আগে Proxy Workbench-এ [এক বোতামে সংযোগ](connect.bn.md) করুন। Janitor AI সেটিংসে `127.0.0.1` বা কোনো নেটওয়ার্ক প্রক্সি পেস্ট **করবেন না**।
2. OpenAI-সামঞ্জস্যপূর্ণ chat completions API আছে এমন একটি অফিশিয়াল AI মডেল সেবাদাতা বেছে নিন (যেমন [OpenRouter](https://openrouter.ai/) বা আপনার বিশ্বস্ত অন্য কোনো সেবা) এবং সেখানে অ্যাকাউন্ট খুলে একটি API key তৈরি করুন। এই কীটি গোপন রাখুন।
3. সেবাদাতার মডেল তালিকা থেকে একটি অক্ষরও না বদলে সঠিক **Model Name** (মডেল ID) কপি করুন।
4. Janitor AI চ্যাটে মেনু → **API Settings → Proxy** খুলে একটি কনফিগারেশন যোগ করুন এবং পূরণ করুন:
   - **Model Name**: ধাপ ৩-এর সঠিক মডেল ID।
   - **Proxy URL** (API URL): সেবাদাতার chat completions ঠিকানা (OpenRouter-এর জন্য: `https://openrouter.ai/api/v1/chat/completions`, এর শেষে অতিরিক্ত কিছু নয়)।
   - **API Key**: ধাপ ২-এর আপনার API key।
5. **Save Settings** চাপুন এবং **ব্রাউজার ট্যাবটি রিলোড করুন** (`F5`)। রিলোড না করলে Janitor AI নতুন সেটিংস উপেক্ষা করতে পারে।

## কাজ না করলে

- **ত্রুটি `401` বা `403`।** অতিরিক্ত স্পেস ছাড়া API key আবার পেস্ট করুন এবং সেবাদাতার অ্যাকাউন্টে এটি সক্রিয় আছে কি না দেখুন।
- **ত্রুটি `404` বা মডেল পাওয়া যায়নি।** নিশ্চিত করুন URL `/chat/completions` দিয়ে শেষ হয়েছে (OpenRouter-এর জন্য) এবং মডেল ID সেবাদাতার পাতার সাথে হুবহু মিলেছে।
- **ত্রুটি `429` (রেট লিমিট)।** বিনামূল্যের মডেল স্তরে কঠোর অনুরোধের সীমা থাকে; একটু অপেক্ষা করুন বা অন্য মডেল ID বেছে নিন।
- **Janitor AI সাইটটি নিজেই খুলছে না।** দেখুন [ChatGPT ও অন্যান্য AI সেবা](ai-services.bn.md) অথবা [কোনো সাইট বা মেসেঞ্জার খুলছে না](site-does-not-open.bn.md)। অবিশ্বস্ত বিনামূল্যের প্রক্সি দিয়ে কখনো পেইড API key পাঠাবেন না ([এটি কতটা নিরাপদ?](is-it-safe.bn.md))।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পে লিখুন।
