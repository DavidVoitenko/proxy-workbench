---
layout: guide
lang: bn
title: "নিবন্ধন ছাড়া Linux-এর জন্য বিনামূল্যের VPN"
description: "AppImage, এক কমান্ডে ইনস্টল বা CLI দিয়ে Linux-এ Proxy Workbench চালান, সাথে আলাদা অ্যাপের নিয়ম ও পর্দাবিহীন সার্ভারের সহায়তা।"
entrance: open
order: 64
---

# নিবন্ধন ছাড়া Linux-এর জন্য বিনামূল্যের VPN

[English](free-vpn-linux.md)

Proxy Workbench হলো Linux ডেস্কটপ ও সার্ভারের জন্য কোনো অ্যাকাউন্ট ও বিজ্ঞাপন ছাড়া একটি বিনামূল্যের ওপেন-সোর্স VPN (AGPL-3.0-only)। আপনার ব্রাউজার, একটি প্রোগ্রাম বা পুরো মেশিন চালাতে AppImage, এক কমান্ডের ইনস্টলার অথবা টার্মিনাল CLI ব্যবহার করুন।

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.bn.html">Proxy Workbench ডাউনলোড করুন</a></p>

## Linux-এ যেভাবে ইনস্টল ও সংযোগ করবেন

1. [ডাউনলোড পাতা](https://proxyworkbench.com/download.bn.html) থেকে Linux AppImage নামিয়ে `sha256sum 'FILE'` দিয়ে যাচাই করুন। অথবা এক কমান্ডে ইনস্টল করুন: `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([বিস্তারিত](connect.bn.md#one-command))।
2. সরাসরি AppImage ব্যবহার করলে `chmod u+x 'FILE'` চালিয়ে সেটি খুলুন। অ্যাপটি আপনার ব্রাউজারে খুলবে।
3. বাঁ দিক থেকে **Internet** (ইন্টারনেট) বেছে নিয়ে **Connect** (সংযোগ করুন) চাপুন।
4. বিনামূল্যের সার্ভারের প্রথমবারের নোটটি পড়ে **Got it, connect** (বুঝেছি, সংযোগ করুন), অথবা সেগুলো বাদ দিতে **Only without other people’s servers** (শুধু অন্যদের সার্ভার ছাড়া) বাছুন।
5. টার্মিনাল টুল ও সিস্টেম প্রক্সি না মানা অ্যাপগুলোর জন্য [**Entire computer** (পুরো কম্পিউটার)](whole-computer.bn.md) চালু করুন এবং `polkit`/`pkexec` অনুমতিটি নিশ্চিত করুন।

বিনামূল্যের সার্ভার অপরিচিতদের: এগুলোতে পাসওয়ার্ড, ব্যাংকিং ও কাজের চাবি এড়িয়ে চলুন ([এটি কতটা নিরাপদ?](is-it-safe.bn.md))। WireGuard-এর ডেস্কটপ উইন্ডো পছন্দ করলে দেখুন [উইন্ডোসহ Linux-এ WireGuard](wireguard-linux-window.bn.md)।

## পর্দাবিহীন Linux সার্ভারেও কি এটি কাজ করে?

হ্যাঁ। কার্নেল 5.12 বা তার পরের সংস্করণে `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` পুরো সার্ভারটিকে আপনার ঠিকানার মাধ্যমে পাঠায় এবং SSH পোর্ট চালু রাখে। পুরো ধাপ ও `systemd` সেটআপ: [পুরো Linux একটি ঠিকানা দিয়ে পাঠান](linux-whole-system.bn.md)।

## Linux-এ কি আমি শুধু একটি প্রোগ্রাম VPN দিয়ে পাঠাতে পারি?

হ্যাঁ। ডেস্কটপ অ্যাপে **Choose which sites go through the connection → Programs** (সংযোগের মাধ্যমে কোন সাইট যাবে বেছে নিন → প্রোগ্রাম)-এ গিয়ে **Only these programs through the VPN** (শুধু এই প্রোগ্রামগুলো VPN দিয়ে) বাছুন এবং **Entire computer** (পুরো কম্পিউটার) চালু করুন। টার্মিনালে `--device --only-app /path/to/program` দিন ([বিস্তারিত](whole-computer.bn.md#শুধু-কিছু-প্রোগ্রাম))।

## Proxy Workbench কীভাবে পরিষ্কারভাবে আনইনস্টল করব?

আপনার সিস্টেম প্রক্সি সেটিংস ফিরিয়ে দেওয়ার পর ডেটা রেখেই অ্যাপটি সরাতে `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` চালান। হাতে কিছু পরিষ্কার করার দরকার হলে দেখুন [অ্যাপটি সরিয়ে ফেলুন](remove-the-app.bn.md)।

## কাজ না করলে

- **Entire computer (পুরো কম্পিউটার) সুইচটি লুকানো।** `polkit` (কিছু ডিস্ট্রিবিউশনে `pkexec`) ইনস্টল করে অ্যাপটি আবার চালু করুন।
- **অন্য একটি VPN (WireGuard, Tailscale) চালু আছে।** `--device` সেটিকে বদলাতে রাজি হয় না; আগে সেটি বন্ধ করুন অথবা শুধু ব্রাউজার মোড ব্যবহার করুন।
- **AppImage চালু হচ্ছে না।** `chmod u+x 'FILE'` এবং আপনার সিস্টেমে FUSE সাপোর্ট আছে কি না পরীক্ষা করুন, অথবা টার্মিনাল CLI চেষ্টা করুন।
- **বিনামূল্যের সার্ভার প্রায়ই বন্ধ হয়ে যায়।** প্রতিদিনের সার্ভার বা কাজের মেশিনের জন্য [নিজের সার্ভার](own-server.bn.md) বেশি স্থির।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পে লিখুন।
