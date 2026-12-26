---
layout: guide
lang: bn
title: "যেকোনো VPN বন্ধ করবেন বা মুছে ফেলবেন কীভাবে"
description: "iPhone, Android, Windows বা Mac-এ VPN বন্ধ করুন বা মুছে ফেলুন, আর ইন্টারনেট চলে গেলে ফিরিয়ে আনুন।"
entrance: both
order: 6
---

# যেকোনো VPN বন্ধ করবেন বা মুছে ফেলবেন কীভাবে

[English](turn-off-vpn.md)

VPN বন্ধ করলে সেটি ডিভাইসেই থাকে। মুছে ফেললে পুরোপুরি সরে যায়। পেইড প্ল্যান দুই ক্ষেত্রেই চলতে থাকে: দেখুন [সাবস্ক্রিপশন বাতিল করবেন কীভাবে](cancel-vpn-subscription.bn.md)। ডিভাইসটি কি অফিস বা স্কুলের? আগে যারা সেটির দেখাশোনা করেন তাঁদের জিজ্ঞেস করুন।

## iPhone এবং iPad

1. **Settings → General → VPN & Device Management** খুলুন।
2. VPN বন্ধ করতে সেখানে সেটি ডিসকানেক্ট করুন।
3. মুছে ফেলতে তার পাশের “i”-তে চাপুন, তারপর **Delete VPN** চেপে নিশ্চিত করুন ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web))।
4. VPN অ্যাপটিও মুছে ফেলুন: তার আইকনে আঙুল চেপে ধরে **Remove App** বেছে নিয়ে মুছে ফেলুন ([Apple](https://support.apple.com/en-us/101550))।

## iPhone-এ VPN নিজে থেকেই চালু হয়ে যায়

- **Connect On Demand.** VPN-এর পাশের “i”-তে চাপুন। **Connect On Demand** দেখালে সেটি বন্ধ করুন।
- **অ্যাপটি।** একটি VPN অ্যাপ নিজেই আবার VPN যোগ করতে পারে। অ্যাপের ভেতরে নিজে থেকে সংযোগ হওয়া বন্ধ করুন, অথবা অ্যাপটি মুছে ফেলুন।
- **একটি প্রোফাইল।** **Settings → General → VPN & Device Management**-এ অপ্রয়োজনীয় প্রোফাইলটি চেপে **Delete Profile** চাপুন এবং iPhone রিস্টার্ট করুন। প্রোফাইলের সঙ্গে আসা সেটিংস ও অ্যাপগুলোও চলে যাবে ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web))।

## Android

1. **Settings → Network & internet → VPN** খুলুন। ফোনের ভিত্তিতে নাম আলাদা হয়: না পেলে সেটিংসে “VPN” লিখে খুঁজুন।
2. VPN-এর পাশের গিয়ার আইকনে চাপুন। VPN বন্ধ করুন। **Always-on VPN** চালু থাকলে সেটিও বন্ধ করুন।
3. মুছে ফেলতে **Forget** চাপুন ([Google](https://support.google.com/android/answer/9089766))।
4. এটি কি কোনো অ্যাপের সঙ্গে এসেছিল? **Google Play**-তে আপনার প্রোফাইল ছবি, তারপর **Manage apps & devices**, **Manage** চাপুন, অ্যাপটি বেছে নিয়ে **Uninstall** চাপুন ([Google](https://support.google.com/googleplay/answer/13627402))।

## Windows

1. বন্ধ করতে টাস্কবারের নেটওয়ার্ক আইকনে ক্লিক করে VPN বন্ধ করুন। একই VPN-গুলো **Settings → Network & internet → VPN**-এও থাকে ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows))।
2. আলাদা প্রোগ্রামওয়ালা VPN: **Settings → Apps → Installed apps** খুলুন, সেটি খুঁজে তিনটি বিন্দুতে চেপে **Uninstall** দিন ([Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98))।
3. হাতে যোগ করা Windows সংযোগ PowerShell দিয়ে সরানো যায়: `Get-VpnConnection` নামগুলো দেখায়, আর `Remove-VpnConnection -Name "the name"` একটি সংযোগ মুছে দেয় ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection))।

## Mac

1. **System Settings** খুলে বাঁ দিকে **VPN** ক্লিক করুন। সুইচটি বন্ধ করুন।
2. মুছে ফেলতে তার পাশের “i” ক্লিক করুন, তারপর **Remove Configuration** দিন ([Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac))। একই পাতায় **Connect on demand** থাকে: VPN ফিরে এলে সেটি বন্ধ করুন।
3. প্রোফাইল: **System Settings → General → Device Management** খুলে সেটি বেছে নিয়ে সরান ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web))।
4. অ্যাপ: আনইনস্টলার থাকলে সেটি চালান, নাহলে **Applications** থেকে টেনে Trash-এ ফেলুন ([Apple](https://support.apple.com/en-us/102610))।

## VPN-এর পর ইন্টারনেট নেই

VPN কোনো প্রক্সি বা DNS সেটিং রেখে যেতে পারে। আগে কম্পিউটার রিস্টার্ট করুন, তারপর এখানে দেখুন। অফিসের কম্পিউটারে এই সেটিংস ইচ্ছে করেই দেওয়া থাকতে পারে।

- **Windows, প্রক্সি।** **Settings → Network & internet → Proxy**: **Use a proxy server**-এর পাশে **Set up** চেপে সেটি বন্ধ করুন এবং **Save** চাপুন। **Use setup script**-এর জন্যও একই কাজ করুন ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows))।
- **Windows, DNS।** **Settings → Network & internet → Wi-Fi** বা **Ethernet**, আপনার নেটওয়ার্ক খুলুন, **IP assignment**-এর পাশে **Edit** চেপে **Automatic (DHCP)** বেছে নিন এবং **Save** চাপুন ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows))। আগে পুরোনো মানগুলো লিখে রাখুন।
- **Mac, প্রক্সি।** **System Settings → Network**, আপনার সংযোগ, **Details → Proxies**: আপনি সেটআপ করেননি এমন প্রক্সি বন্ধ করুন, তারপর **OK** চাপুন।
- **Mac, DNS।** একই **Details**, তারপর **DNS**: আপনি যোগ করেননি এমন সার্ভার বেছে মাইনাস বোতামে চাপুন ([Apple](https://support.apple.com/guide/mac-help/mh14127/mac))।

## VPN-টি যদি Proxy Workbench হয়ে থাকে

- **Disconnect** (সংযোগ বিচ্ছিন্ন করুন) চাপলে অ্যাপ যে ইন্টারনেট সেটিংস বদলেছিল তা ফিরে আসে।
- ক্র্যাশের পর অ্যাপটি আবার চালু করুন। সেটিংস ফেরেনি বললে **Details** (আরও তথ্য) চাপুন, তারপর **Restore the settings** (সেটিংস ফিরিয়ে আনুন) চাপুন।
- পুরো কম্পিউটারের জন্য এনক্রিপ্টেড DNS চালু করেছিলেন? **Put the previous settings back** (আগের সেটিংস ফিরিয়ে আনুন) চাপুন।
- সবকিছু সরাতে [অ্যাপটি মুছে ফেলুন](remove-the-app.bn.md) অনুসরণ করুন।

অ্যাপ শুধু নিজের পরিবর্তনগুলোই ফিরিয়ে আনে। অন্য কোনো VPN যা রেখে গেছে, ওপরে বলা মতো আপনাকে হাতে তা সরাতে হবে।

কোনো কিছু কাজ করছে না? কোনো কৃত্রিম বুদ্ধিমত্তাকে জিজ্ঞেস করুন অথবা [Telegram](https://t.me/david1799) বা [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions)-এ প্রকল্পে লিখুন।
