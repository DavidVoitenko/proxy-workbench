---
layout: guide
lang: bn
title: "আপনার iPhone: আপনার জন্য মানানসই একটি উপায়"
description: "সর্বোচ্চ তিনটি ছোট প্রশ্নের উত্তর দিন এবং প্রতিটি ধাপসহ iPhone বা iPad-এ আটকানো সাইট খোলার একটি পরিষ্কার উপায় পান।"
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# আপনার iPhone: আপনার জন্য মানানসই একটি উপায়

[English](iphone.md)

App Store-এ আমাদের নিজস্ব অ্যাপ নেই। বিনামূল্যের sing-box অ্যাপে আমাদের প্রোফাইল যোগ করুন বা ফোনের নিজস্ব VPN ব্যবহার করুন। অন্যদের সার্ভারের দায়িত্ব আমাদের নয়।

[sing-box · বাড়তি সেটিংসসহ প্রোফাইল](iphone-auto-switch.bn.md) · [অ্যাপ বা App Store ছাড়া](iphone-built-in-vpn.bn.md) · [হোম স্ক্রিনে Proxy Workbench রাখুন](iphone-home-screen.bn.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>বিনামূল্যের সার্ভার সম্পর্কে:</strong> অপরিচিত লোকেরা এগুলো চালান এবং আপনি কোন সাইট খোলেন তা দেখতে পান। বিনামূল্যের সার্ভার দিয়ে ব্যাংক খুলবেন না বা পাসওয়ার্ড লিখবেন না।</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="প্রশ্ন {done} / {total}" data-done-label="আপনার উপায় তৈরি" data-next-tpl="{way} চেষ্টা করুন" data-announce-tpl="প্রস্তাবিত উপায়: {way}" data-reset-announce="উত্তর মুছে ফেলা হয়েছে। প্রথম প্রশ্ন থেকে আবার শুরু করুন।" markdown="1">
<section class="iphone-picker plate" aria-label="আপনার iPhone-এর জন্য একটি উপায় বেছে নিন" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">প্রশ্ন 1 / 2</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>আবার শুরু করুন</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>আপনার পাশে কি একটি কম্পিউটার আছে?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">হ্যাঁ</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">না</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>আপনার কি নিজের কী বা সার্ভার আছে?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">হ্যাঁ</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">না</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">এটি কী তা জানি না</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>আপনি কী খুলতে চান?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">ব্রাউজারে সাইট</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">সব অ্যাপ</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">পরের ধাপ দেখতে ওপরের যেকোনো উত্তরে চাপুন।</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="আমাদের তালিকাসহ Hiddify" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>আপনার জন্য সবচেয়ে উপযুক্ত</span></p>

## এক ট্যাপে আমাদের তালিকাসহ Hiddify

এটি আপনার iPhone বা iPad-এর সব অ্যাপে কাজ করে এবং কোনো কম্পিউটার লাগে না। App Store থেকে একটি বিনামূল্যের অ্যাপ ইনস্টল করুন এবং আমাদের উন্মুক্ত সার্ভার তালিকা যোগ করুন (প্রতি ৩ ঘণ্টায় যাচাই করা হয়)।

1. [App Store](https://apps.apple.com/app/id6596777532) থেকে **Hiddify Proxy & VPN** ইনস্টল করুন, নির্মাতা Holistic Resilience। এটি বিনামূল্যের এবং এর জন্য iOS বা iPadOS 15.5 কিংবা তার পরের সংস্করণ দরকার।
2. Hiddify খুলুন। প্রথমবার চালানোর সময় **অঞ্চল** (Region) অংশে আপনি এখন যে দেশে আছেন সেটি বেছে নিন, না থাকলে **অন্যান্য** (Other) বেছে নিয়ে **শুরু করুন** (Start) চাপুন।
3. iPhone-এ আমাদের পুরো সার্ভার তালিকা যোগ করতে নিচের এক ট্যাপের বোতামটি চাপুন (অথবা [সার্ভারের পাতা](https://proxyworkbench.com/servers.bn.html) খুলে নিজের দেশ ছাড়া যেকোনো দেশের সারিতে **Hiddify** চাপুন)। Hiddify খোলার অনুমতি দিন।

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">Hiddify-তে আমাদের তালিকা যোগ করুন</a></p>

4. Hiddify জানতে চাইবে **প্রোফাইল যোগ করবেন?** (Add profile?) **ঠিক আছে** (OK) চাপুন এবং তালিকা যোগ হওয়া পর্যন্ত অপেক্ষা করুন।
5. বড় গোলাকার **সংযোগ করতে ট্যাপ করুন** (Tap to connect) বোতামটি চাপুন। Hiddify নিজেই সবচেয়ে দ্রুত সার্ভারটি বেছে নেবে।
6. iPhone VPN কনফিগারেশনের বিষয়ে জানতে চাইবে: **Allow** চাপুন, তারপর iPhone-এর passcode লিখুন। এটি শুধু একবারই করতে হয়।
7. **সংযুক্ত** (Connected) লেখা আসা পর্যন্ত অপেক্ষা করুন এবং আপনার দরকারি সাইট বা অ্যাপ খুলুন।

কোনো সাইট তবুও না খুললে Hiddify হয়তো আপনার নিজের দেশের সার্ভার বেছে নিয়েছে: বড় বোতামের নিচে সার্ভারের কার্ডটি চাপুন এবং অন্য দেশের একটি সার্ভার নিন।

এক ট্যাপের লিংকে কিছু না হলে [সার্ভারের পাতা](https://proxyworkbench.com/servers.bn.html) খুলে **লিংক কপি করুন** চাপুন (অথবা পাশে থাকা **প্রতিলিপি** লিংকে আঙুল চেপে ধরে কপি করুন), তারপর Hiddify-তে ওপরে ডানদিকে **+** চেপে **ক্লিপবোর্ড** (Clipboard) চাপুন। পরে নতুন তালিকা পেতে প্রোফাইল কার্ডে দুটি তীরচিহ্নওয়ালা বোতামটি চাপুন। Hiddify অন্য লোকেরা তৈরি করেন এবং এই প্রকল্প সেটি নিয়ন্ত্রণ করে না।

<div class="caution" role="note"><p>এই বিনামূল্যের সার্ভারগুলো অপরিচিত লোকেরা চালান এবং আপনি কোন সাইট খোলেন তা দেখতে পান। এগুলোর মাধ্যমে পাসওয়ার্ড লিখবেন না বা ব্যাংক খুলবেন না।</p></div>

আরও বিস্তারিত: [কম্পিউটার ছাড়া iPhone-এ বিনামূল্যের VPN](iphone-without-computer.bn.md#আপনার-app-store-এ-hiddify-না-থাকলে)।

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">কাজ করছে না?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">পরের উপায় চেষ্টা করুন</button>
    <button type="button" class="station iphone-prev" hidden>আগের উপায়</button>
    <a class="iphone-alt-link" href="it-does-not-work.bn.html" hidden>সাহায্য নির্দেশিকা খুলুন</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>আপনার জন্য সবচেয়ে উপযুক্ত</span></p>

## Karing (Hiddify কাজ না করলে দ্বিতীয় অ্যাপ)

আপনার App Store-এ Hiddify না থাকলে, সংযোগ না হলে, অথবা নিচের iPhone Shortcuts অটোমেশন চাইলে **Karing** ব্যবহার করুন। Karing বিনামূল্যের (নির্মাতা Supernova Nebula LLC, iOS বা iPadOS 15.0 কিংবা তার পরের সংস্করণ)।

1. App Store থেকে [Karing](https://apps.apple.com/app/id6472431552) ইনস্টল করুন।
2. iPhone-এ [সার্ভারের পাতা](https://proxyworkbench.com/servers.bn.html) খুলে আপনার পছন্দের দেশের সারিতে **লিংক কপি করুন** চাপুন (নিজের দেশ এড়িয়ে চলুন)। GitHub না খুললে পাশে থাকা **প্রতিলিপি** লিংকে আঙুল চেপে ধরে সেটিই কপি করুন।
3. Karing খুলে **সম্মত হন এবং চালিয়ে যান** (Accept & Continue) চাপুন। আপনার ভাষা বেছে নিয়ে ওপরে ডানদিকে **পরবর্তী** (Next) চাপুন। **দেশ বা অঞ্চল** (Country Or Region) অংশে আপনি এখন কোথায় আছেন তা বেছে নিন। আর কিছু না বদলে **পরবর্তী** চাপুন, তারপর শেষ পর্দায় **সম্পন্ন** (Done) চাপুন। তালিকা যোগ করার মেনু নিজে থেকেই খুলবে।
4. **ক্লিপবোর্ড থেকে আমদানি করুন** (Import From Clipboard) চাপুন এবং iPhone জানতে চাইলে পেস্ট করার অনুমতি দিন।
5. **প্রোফাইল লিংক যুক্ত করুন** (Add Profile Link) পর্দায় ঠিকানাটি আগে থেকেই বসানো থাকে। **মন্তব্য** (Remark) ঘরটি ফাঁকা থাকলে যেকোনো নাম লিখুন। ওপরে ডানদিকে টিকচিহ্নে চাপুন, **সফলভাবে যুক্ত করা হয়েছে** (Added successfully) দেখালে **ঠিক আছে** (Ok) চাপুন।
6. মূল পর্দায় ফিরতে ওপরে বাঁ দিকের তীরচিহ্নে চাপুন, তারপর নিচে লাল ঢালওয়ালা গোলাকার বোতামটি চাপুন। iPhone VPN কনফিগারেশনের বিষয়ে জানতে চাইলে **Allow** চাপুন এবং passcode লিখুন।
7. ঢালটি সবুজ হলে আপনার দরকারি সাইট বা অ্যাপ খুলুন।

VPN বন্ধ করতে সেই একই ঢালটি চাপুন। Karing নিজেই প্রতি ১২ ঘণ্টায় তালিকাটি হালনাগাদ করে। হাতে হালনাগাদ করতে **আমার প্রোফাইল** (My Profiles) খুলে তীরচিহ্নওয়ালা মেঘের চিহ্নে চাপুন। টাকা নেওয়া নকল অ্যাপ থেকে বাঁচতে App Store-এ নির্মাতার নাম (Supernova Nebula LLC) দেখে নিন।

<div class="caution" role="note"><p>এই বিনামূল্যের সার্ভারগুলো অপরিচিত লোকেরা চালান এবং আপনি কোন সাইট খোলেন তা দেখতে পান। এগুলোর মাধ্যমে পাসওয়ার্ড লিখবেন না বা ব্যাংক খুলবেন না।</p></div>

আরও বিস্তারিত: [কম্পিউটার ছাড়া iPhone-এ বিনামূল্যের VPN](iphone-without-computer.bn.md#আপনার-app-store-এ-hiddify-না-থাকলে)।

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">কাজ করছে না?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">পরের উপায় চেষ্টা করুন</button>
    <button type="button" class="station iphone-prev" hidden>আগের উপায়</button>
    <a class="iphone-alt-link" href="it-does-not-work.bn.html" hidden>সাহায্য নির্দেশিকা খুলুন</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="আপনার নিজের কী" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>আপনার জন্য সবচেয়ে উপযুক্ত</span></p>

## আপনার নিজের কী বা সার্ভার

আপনার কাছে আগে থেকেই কোনো সার্ভার লিংক (`vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`) বা `https://` সাবস্ক্রিপশন থাকলে তা সরাসরি iPhone-এ যোগ করুন। এটি কম্পিউটার ছাড়াই চলে এবং বাড়ির বাইরে গেলেও কাজ করে।

1. প্রথম অক্ষর থেকে শেষ অক্ষর পর্যন্ত পুরো লাইনটি কপি করুন।
2. [App Store](https://apps.apple.com/app/id6596777532) থেকে **Hiddify Proxy & VPN** ইনস্টল করুন (নির্মাতা Holistic Resilience)। আপনার App Store-এ না থাকলে [Karing](https://apps.apple.com/app/id6472431552) ইনস্টল করুন (নির্মাতা Supernova Nebula LLC)।
3. Hiddify-তে ওপরে ডানদিকে **+** চেপে **ক্লিপবোর্ড** (Clipboard) চাপুন (জানতে চাইলে পেস্ট করার অনুমতি দিন)। Karing-এ **আমার প্রোফাইল** (My Profiles) বা যোগ করার মেনু খুলে **ক্লিপবোর্ড থেকে আমদানি করুন** (Import From Clipboard) চাপুন, ফাঁকা থাকলে **মন্তব্য** (Remark) ঘরে নাম লিখুন এবং ওপরে ডানদিকে টিকচিহ্নে চাপুন।
4. বড় সংযোগ বোতামটি চাপুন (Karing-এ গোলাকার ঢাল)। iPhone VPN কনফিগারেশনের বিষয়ে জানতে চাইলে **Allow** চাপুন এবং passcode লিখুন।
5. আপনার দরকারি সাইট বা অ্যাপ খুলুন।

**লগইন ও পাসওয়ার্ডসহ কেনা প্রক্সি আছে, অথবা কম্পিউটারে QR কোড তৈরি করতে চান?** কম্পিউটারের প্রোগ্রামটি এখনও বাংলায় পাওয়া যায় না এবং ইংরেজি দেখায়, তাই বোতামগুলোর নাম ইংরেজিতে ও বন্ধনীতে অর্থসহ দেওয়া হলো। কম্পিউটারে Proxy Workbench খুলুন, **Internet** (ইন্টারনেট) বেছে নিন, **I have my own proxy** (আমার নিজের প্রক্সি আছে) চাপুন, লাইনটি পেস্ট করে **Check and connect** (যাচাই ও সংযোগ করুন) চাপুন। এরপর **All ways and settings** (সব উপায় ও সেটিংস), **Connect a phone, a TV, a console or a router** (ফোন, টিভি, কনসোল বা রাউটার যুক্ত করুন), **iPhone ও Apple TV** এবং **With my server** (আমার সার্ভার দিয়ে) চাপুন। iPhone-এর ক্যামেরা দিয়ে কোডটি স্ক্যান করে পাতার নির্দেশনা অনুসরণ করুন।

লিংকটি গোপন রাখুন: যার কাছেই এটি থাকবে, সে আপনার সার্ভার ব্যবহার করতে পারবে। ট্রাফিক কোথায় যাচ্ছে তা হোস্টিং কোম্পানি বা প্রক্সি বিক্রেতা দেখতে পায়। নির্দেশিকা: [নিজের সার্ভার যুক্ত করুন](i-have-a-key.bn.md) · [নিজের প্রক্সি দিয়ে সংযোগ করুন](own-proxy.bn.md) · [নিজের সার্ভার তৈরি করুন](own-server.bn.md)।

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">কাজ করছে না?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">পরের উপায় চেষ্টা করুন</button>
    <button type="button" class="station iphone-prev" hidden>আগের উপায়</button>
    <a class="iphone-alt-link" href="it-does-not-work.bn.html" hidden>সাহায্য নির্দেশিকা খুলুন</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="একই Wi-Fi-এ কম্পিউটার" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>আপনার জন্য সবচেয়ে উপযুক্ত</span></p>

## একই Wi-Fi-এ কম্পিউটারের মাধ্যমে (একটি QR কোড)

iPhone-এ কোনো অ্যাপ লাগবে না। আপনার কম্পিউটার চালু থাকবে এবং বাড়ির Wi-Fi দিয়ে Safari ও বেশির ভাগ অ্যাপের সঙ্গে নিজের VPN সংযোগ শেয়ার করবে। এখনও Proxy Workbench নেই? [কম্পিউটারের জন্য ডাউনলোড করুন](https://proxyworkbench.com/download.bn.html)।

কম্পিউটারের প্রোগ্রামটি এখনও বাংলায় পাওয়া যায় না এবং ইংরেজি দেখায়। তাই এর বোতামগুলোর নাম এখানে ইংরেজিতে, বন্ধনীর মধ্যে অর্থসহ দেওয়া হয়েছে।

1. কম্পিউটারে Proxy Workbench খুলুন, **Internet** (ইন্টারনেট) বাছুন, **Connect** (সংযোগ করুন) চাপুন এবং **You are connected** (আপনি সংযুক্ত) দেখা পর্যন্ত অপেক্ষা করুন।
2. **All ways and settings** (সব উপায় ও সেটিংস) চাপুন, তারপর **Connect a phone, a TV, a console or a router** (ফোন, টিভি, কনসোল বা রাউটার যুক্ত করুন), **iPhone ও Apple TV** এবং **Without apps, over this Wi-Fi** (অ্যাপ ছাড়া, এই Wi-Fi-এ) চাপুন। একটি QR কোড দেখা যাবে।
3. iPhone-এর ক্যামেরা কোডটির দিকে ধরুন এবং পাতাটি খুলুন। ওই পাতায় **Copy the address** (ঠিকানা কপি করুন) চাপুন।
4. iPhone-এ **Settings → Wi-Fi** খুলে আপনার নেটওয়ার্কের পাশের “i” চিহ্নে চাপুন।
5. একেবারে নিচে **Configure Proxy** খুলুন, **Automatic** বাছুন, **URL** ঘরে ঠিকানাটি পেস্ট করুন এবং **Save** চাপুন।
6. ফোনের পাতায় ফিরে **Check** (যাচাই করুন) চাপুন।

**জানা ভালো:** কল, গেম, মেইল এবং কিছু মেসেঞ্জার কম্পিউটার এড়িয়ে চলে যায় (Telegram-এর জন্য ওই পাতাতেই আলাদা বোতাম আছে)। একসঙ্গে সর্বোচ্চ ৮টি ডিভাইস যুক্ত হতে পারে। কম্পিউটার বন্ধ হলে বা প্রায় দেড় মিনিট সংযোগ হারালে iPhone চুপচাপ সরাসরি ইন্টারনেটে ফিরে যায়। **কাজ শেষে Configure Proxy আবার Off করে দিন**, যাতে কম্পিউটার বন্ধ থাকলে সাইট আটকে না থাকে।

<div class="caution" role="note"><p>কম্পিউটার বিনামূল্যের সার্ভার ব্যবহার করলে অপরিচিত লোকেরা তা চালান এবং আপনি কোন সাইট খোলেন তা দেখতে পান। এগুলোর মাধ্যমে পাসওয়ার্ড লিখবেন না বা ব্যাংক খুলবেন না।</p></div>

আরও বিস্তারিত: [iPhone যুক্ত করুন: তিনটি উপায়](phone-iphone.bn.md#2-অ্যাপ-ছাড়া-এই-wi-fi-এর-মাধ্যমে)।

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">কাজ করছে না?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">পরের উপায় চেষ্টা করুন</button>
    <button type="button" class="station iphone-prev" hidden>আগের উপায়</button>
    <a class="iphone-alt-link" href="it-does-not-work.bn.html" hidden>সাহায্য নির্দেশিকা খুলুন</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="হোম গেটওয়ে" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>আপনার জন্য সবচেয়ে উপযুক্ত</span></p>

## হোম গেটওয়ে (সব অ্যাপ, iPhone-এ কোনো অ্যাপ ছাড়া)

এটি এমন একটি Linux কম্পিউটারের জন্য যেটি বাড়িতে চালু থাকে এবং রাউটারের সঙ্গে ইথারনেট কেবলে যুক্ত (Docker-সহ NAS, Raspberry Pi বা মিনি কম্পিউটার; [প্রয়োজনীয়তা](home-gateway.bn.md#এটি-কি-আমার-জন্য-উপযুক্ত) দেখুন)। Linux কম্পিউটারের Wi-Fi এতে কাজ করে না, আর Windows ও Mac-এর Docker বাড়ির নেটওয়ার্কে কনটেইনারকে আলাদা ঠিকানা দিতে পারে না। iPhone-এ কিছু ইনস্টল করতে হয় না, আর বাড়ির Wi-Fi-এ থাকা অবস্থায় প্রতিটি অ্যাপের IPv4 ট্রাফিক গেটওয়ে দিয়ে যায় (ট্রাফিক যাতে এড়িয়ে না যায় তাই রাউটারে IPv6 বন্ধ রাখুন)।

1. আপনার Linux কম্পিউটারের একটি ফোল্ডারে [compose.gateway.yml](../../compose.gateway.yml) ডাউনলোড করুন।
2. `ip route` থেকে পাওয়া মান দিয়ে পাশে একটি `.env` ফাইল তৈরি করুন (মানগুলো সিঙ্গেল কোটের মধ্যে দিন):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   নিজের কী বা সাবস্ক্রিপশন আছে? সেটিকে `PW_VPN_KEY='...'`-এ বসান এবং `PW_VPN_STRANGERS` মুছে দিন।
3. কনটেইনার চালু করুন: `docker compose -f compose.gateway.yml up -d`।
4. `docker compose -f compose.gateway.yml ps` কমান্ডে `healthy` না দেখানো পর্যন্ত অপেক্ষা করুন।
5. আপনার iPhone-এর জন্য সঠিক সংখ্যাগুলো বের করুন:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   রাউটার IPv6 দিলে আগে রাউটারের সেটিংসে IPv6 বন্ধ করুন, নইলে ট্রাফিকের কিছু অংশ VPN এড়িয়ে যাবে।

6. iPhone-এ **Settings → Wi-Fi** খুলে বাড়ির নেটওয়ার্কের পাশের “i” চিহ্নে চাপুন। **Configure IP** খুলে **Manual** বাছুন, ওপরের আউটপুট থেকে **IP Address**, **Subnet Mask** এবং **Router** লিখে **Save** চাপুন। তারপর **Configure DNS** খুলে **Manual** বাছুন, পুরোনো DNS এন্ট্রিগুলো মুছে দিন, আউটপুট থেকে **DNS** ঠিকানা যোগ করুন এবং **Save** চাপুন।

বাড়ি থেকে বের হলে বা সাধারণ ইন্টারনেট ফিরে চাইলে **Configure IP** এবং **Configure DNS** আবার **Automatic** করে দিন। কোনো VPN সার্ভার সাড়া না দিলে সরাসরি বের না হয়ে IPv4 ট্রাফিক থেমে যায় (রাউটারে IPv6 বন্ধ থাকলে কিছুই সরাসরি বের হয় না)।

<div class="caution" role="note"><p><code>PW_VPN_STRANGERS='yes'</code> থাকলে অপরিচিত লোকেরা সার্ভার চালান এবং আপনি কোন সাইট খোলেন তা দেখতে পান (ঠিকানা আড়াল করা চালু না থাকলে আমাদের তালিকার ব্যাংক, পেমেন্ট সেবা, বিক্রেতা অ্যাকাউন্ট ও সরকারি সেবা সরাসরি যায়)। বিনামূল্যের সার্ভার দিয়ে পাসওয়ার্ড লিখবেন না বা ব্যাংক খুলবেন না।</p></div>

আরও বিস্তারিত: [পুরো বাড়ির জন্য VPN: কনসোল, টিভি, iPhone](home-gateway.bn.md)।

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">কাজ করছে না?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">পরের উপায় চেষ্টা করুন</button>
    <button type="button" class="station iphone-prev" hidden>আগের উপায়</button>
    <a class="iphone-alt-link" href="it-does-not-work.bn.html" hidden>সাহায্য নির্দেশিকা খুলুন</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## নিজে থেকেই চালু হওয়া

Apple-এর **Shortcuts** অ্যাপ এবং **Karing** দিয়ে আপনি ঠিক করতে পারেন যে কোনো নির্দিষ্ট অ্যাপ খুললেই iPhone নিজে থেকে VPN চালু করবে। আগে Karing-এর ভেতর থেকে অন্তত একবার হাতে সংযোগ করুন, যাতে iOS VPN কনফিগারেশনটি সংরক্ষণ করে।

1. iPhone-এ **Shortcuts** অ্যাপ খুলে নিচে **Automation** ট্যাবে যান।
2. নতুন অটোমেশন তৈরি করতে **+** চাপুন, তারপর **App** বাছুন।
3. আপনার দরকারি অ্যাপটি বাছুন, **Is Opened** চিহ্নিত রাখুন, **Run Immediately** বেছে নিয়ে **Next** চাপুন।
4. **New Blank Automation** চাপুন, **Karing** খুঁজুন, এর VPN সুইচ অ্যাকশনটি যোগ করুন এবং **ON** সুইচটি চালু করুন।
5. **Done** চাপুন। এখন ওই অ্যাপ খুললে Karing সংযোগের চেষ্টা করবে। অ্যাপ বন্ধ করলে VPN বন্ধ করতে চাইলে **Is Closed** এবং সুইচটি বন্ধ রেখে দ্বিতীয় একটি অটোমেশন বানান।

**সব সময় সংযুক্ত রাখুন (Connect On Demand):** Karing iOS-এর **Connect On Demand**-ও সমর্থন করে। **Settings → VPN** খুলুন, **Karing**-এর পাশের “i” চিহ্নে চাপুন এবং **Connect On Demand** চালু করুন (অথবা Karing-এর ভেতরে **Always keep connected**)।

**Hiddify সম্পর্কে:** কোনো অ্যাপ খুললে VPN চালু করার মতো iOS Shortcuts অ্যাকশন Hiddify দেয় না, কারণ এর iOS টানেল অ্যাপের ভেতর থেকেই চালু হয় (সেটিংসে শুধু সংযোগ কাটলে আবার যুক্ত হওয়ার জন্য **Always-on VPN** আছে)। নির্দিষ্ট অ্যাপ খোলার সঙ্গে সঙ্গে VPN চালু করতে চাইলে **Karing** ব্যবহার করুন। কিছু iOS সংস্করণে Karing-এর Shortcuts সুইচটি অবস্থা ঠিকমতো বদলাতে নাও পারে: এমন হলে Karing-এর ভেতরে ঢালটি চালু করুন।

</section>

iPhone-এর আরও নির্দেশিকা: [পাঁচটি বিনামূল্যের অ্যাপ](iphone-apps.bn.md) · [পুরোনো iPhone (iOS 12–14)](iphone-old.bn.md) · [Wi-Fi বা নির্দিষ্ট অ্যাপে নিজে থেকে চালু](iphone-auto-vpn.bn.md) · [একটি অ্যাপের জন্য VPN এড়িয়ে যাওয়া](iphone-exclude-app.bn.md) · [iOS আপডেটের পর কাজ না করলে](iphone-after-update.bn.md) · [এনক্রিপ্ট করা DNS ও Wi-Fi প্রক্সি](iphone-dns-proxy.bn.md)।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা প্রকল্পে লিখুন [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ।
