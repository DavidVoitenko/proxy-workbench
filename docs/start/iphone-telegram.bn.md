---
layout: guide
lang: bn
title: "Telegram Mini App দিয়ে iPhone-এ বিনামূল্যের VPN"
description: "আমাদের এক-ট্যাপের iPhone পাতাটি Safari ও Telegram-এর ভেতরে কীভাবে কাজ করে, কেন VPN অ্যাপের আগে Safari খোলে এবং Telegram বন্ধ থাকলে কী করবেন।"
entrance: open
order: 14.8
---

# Telegram Mini App দিয়ে iPhone-এ বিনামূল্যের VPN

[English](iphone-telegram.md)

Telegram নিজে iPhone-এ VPN চালু করতে পারে না: Apple শুধু ইনস্টল করা অ্যাপকে এর অনুমতি দেয়। এমনকি একটি Telegram Mini App সরাসরি অন্য অ্যাপও খুলতে পারে না, কারণ Telegram সেটিকে শুধু সাধারণ `http` ও `https` লিংক খুলতে দেয়।

আমাদের [iPhone VPN পাতা](https://proxyworkbench.com/iphone.bn.html) কোনো সার্ভার বা বট ব্যাকএন্ড ছাড়াই সরাসরি Safari-তে এবং Telegram Mini App হিসেবে কাজ করে।

## কীভাবে সংযোগ করবেন

1. [iPhone VPN পাতা](https://proxyworkbench.com/iphone.bn.html) খুলুন (অথবা প্রকাশিত হওয়ার পর Telegram-এর ভেতরে প্রকল্পের বট থেকে খুলুন)।
2. **Karing**, **Hiddify** বা **Happ** বেছে নিন এবং আগে থেকে না থাকলে App Store থেকে ইনস্টল করুন।
3. একটি দেশ বেছে নিন (নিজের দেশ এড়িয়ে চলুন) অথবা **All countries** রাখুন।
4. **Add to Karing** (বা আপনার বেছে নেওয়া অ্যাপ) চাপুন।
   - **Safari**-তে ব্রাউজার সাথে সাথেই অ্যাপটি খোলার অনুমতি চাইবে।
   - **Telegram**-এ আগে একটি বোতামসহ Safari খুলবে। সেখানে **Open** চাপুন, তারপর নিশ্চিতকরণের বার্তায় অনুমতি দিন।
5. অ্যাপে সাবস্ক্রিপশন যোগ করা নিশ্চিত করুন এবং connect চাপুন। প্রথমবার iPhone VPN কনফিগারেশনের অনুমতি চাইবে: **Allow** চেপে আপনার পাসকোড দিন।

প্রতিটি অ্যাপের পূর্ণ ধাপভিত্তিক স্ক্রিনশট ও সমস্যার সমাধানের জন্য দেখুন [কম্পিউটার ছাড়া iPhone-এ বিনামূল্যের VPN](iphone-without-computer.bn.md), [পাঁচটি বিনামূল্যের অ্যাপের তালিকা](iphone-apps.bn.md) এবং [iPhone উপায় বাছাই](iphone.bn.md)।

## নিরাপত্তা ও গোপনীয়তা

- অচেনা লোক বিনামূল্যের সার্ভার চালান এবং আপনি কোন সাইট খোলেন তা দেখতে পান। এগুলোর মাধ্যমে পাসওয়ার্ড লিখবেন না বা ব্যাংক খুলবেন না।
- **অ্যাপগুলো অন্য লোকের তৈরি।** App Store-এ নির্মাতার নাম মিলিয়ে নিন (Karing-এর জন্য Supernova Nebula LLC, Hiddify-এর জন্য Holistic Resilience, Happ-এর জন্য Flyfrog LLC)।
- **Telegram থেকে কিছুই পড়া হয় না।** আমাদের পাতা `telegram.org` থেকে কোনো বাইরের স্ক্রিপ্ট লোড করে না। Telegram-এর ভেতরে খুললে এটি সাথে সাথেই পাতার ঠিকানা থেকে Telegram শুরুর তথ্য (নাম, অ্যাকাউন্ট ID ও ভাষা) মুছে ফেলে, কখনোই পড়ে না এবং প্রকল্পে কিছুই পাঠায় না। পাতা ও সার্ভার তালিকা লোড করার সময় GitHub যেকোনো ওয়েবসাইটের মতো আপনার IP ঠিকানা দেখে।

## Telegram খুলছে না?

Telegram নিজে বন্ধ থাকলে Mini App লোড হতে পারে না। সরাসরি Safari-তে [iPhone VPN পাতা](https://proxyworkbench.com/iphone.bn.html) খুলুন, অথবা বিনামূল্যের SOCKS5 প্রক্সি ও কম্পিউটারের লোকাল ব্রিজের জন্য [Telegram-এর জন্য কার্যকর বিনামূল্যের প্রক্সি](free-telegram-proxy.bn.md) দেখুন।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পে লিখুন।
