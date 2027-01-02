---
layout: guide
lang: bn
title: "Proxy Workbench-এর মাধ্যমে Spotify"
description: "কম্পিউটারে Spotify-তে লোকাল প্রক্সি ঠিকানা লিখুন, অথবা Android-এ Spotify সংযোগ করুন।"
entrance: open
order: 25
---

# Proxy Workbench-এর মাধ্যমে Spotify

[English](spotify.md)

আপনার নেটওয়ার্কে Spotify খুলছে না, অথবা আপনি চান শুধু Spotify ডেস্কটপ অ্যাপটিই Proxy Workbench ব্যবহার করুক।

## কম্পিউটারে

1. Proxy Workbench খুলুন এবং বাঁ দিক থেকে **ইন্টারনেট** বেছে নিন। অ্যাপটি নেই? [ডাউনলোড করুন](https://proxyworkbench.com/download.bn.html) এবং [নিরাপদে খুলুন](../program/download-warnings.md#if-your-system-warns-about-a-download)।
2. **সব উপায় ও সেটিংস** চাপুন, তারপর **কোন সাইট সংযোগ দিয়ে যাবে বেছে নিন** চাপুন।
3. **শুধু যে প্রোগ্রামগুলো আমি নিজে সেট করব** বেছে নিয়ে **সংরক্ষণ করুন** চাপুন (অন্য অ্যাপেরও দরকার হলে সাধারণ VPN মোড চালু রাখুন; দেখুন [VPN-এর মাধ্যমে একটি প্রোগ্রাম](one-program.bn.md))।
4. দরকার হলে একটি **দেশ** বেছে নিন। **সংযোগ করুন** চাপুন। অন্য অ্যাপগুলো তাদের সাধারণ সংযোগেই থাকবে এবং আপনার আসল ঠিকানা দেখাতে পারে।
5. **বিস্তারিত** খুলে **স্থানীয় ঠিকানা** (`127.0.0.1` এবং পোর্ট নম্বর) কপি করুন।
6. Spotify ডেস্কটপ অ্যাপে প্রোফাইল মেনু → Settings খুলুন, Proxy settings অংশে যান, HTTP বা SOCKS5 বেছে নিয়ে `127.0.0.1` এবং ওই পোর্ট নম্বরটি লিখুন, তারপর Spotify আবার চালু করুন।

## Android ফোনে

Android-এর Spotify অ্যাপে প্রক্সি বসানোর ঘর নেই। [Workbench VPN](phone-android.bn.md) খুলুন, **দেশগুলো** থেকে সমর্থিত একটি দেশ বেছে নিন এবং **সংযোগ করুন** চাপুন।

## Spotify-এর নিয়ম কী বলে

[Spotify Abuse Detection](https://support.spotify.com/us/article/abuse-detection/) জানায় যে VPN বা প্রক্সি সুরক্ষা ত্রুটি ঘটাতে পারে এবং ব্যবহারকারীদের সেগুলো বন্ধ করতে বলে। আপনার অ্যাকাউন্টের দেশ আপনি যেখান থেকে সাইন আপ করেছেন এবং আপনার পেমেন্ট পদ্ধতির সঙ্গে যুক্ত ([Spotify Country or region settings](https://support.spotify.com/us/article/country-region-settings/))। বিনামূল্যের পাবলিক সার্ভারে আপনার Spotify পাসওয়ার্ড বা পেমেন্ট কার্ডের তথ্য দেবেন না ([এটি কতটা নিরাপদ?](is-it-safe.bn.md))।

## কাজ না করলে

- Spotify বলছে যে এটি অনুরোধটি প্রক্রিয়া করতে পারছে না। কোনো শেয়ার করা ঠিকানা চিহ্নিত হয়ে থাকলে **অন্য সার্ভার** চাপুন অথবা [নিজের প্রক্সি](own-proxy.bn.md) চেষ্টা করুন।
- কোনো Proxy অংশ নেই বা এটি কাজ করছে না। Spotify-এর প্রক্সি আবার No Proxy বা Auto-detect করে দিন, তারপর Proxy Workbench-কে **সব**-এ ফিরিয়ে **পুরো কম্পিউটার** চালু করুন ([কী কী VPN-এর মাধ্যমে যাবে তা বেছে নিন](whole-computer.bn.md))।
- Proxy Workbench বন্ধ করার পর Spotify কাজ করা বন্ধ করে দিয়েছে। অ্যাপটি না চললে Spotify-এর প্রক্সি সেটিংস আবার Auto-detect বা No Proxy করে দিন।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পে লিখুন।
