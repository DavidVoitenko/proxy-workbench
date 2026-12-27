---
layout: guide
lang: ur
title: "دوسری VPN ایپ سے منتقل ہوں"
description: "ہم آہنگ سرور لنکس، سبسکرپشنز اور ویب سائٹ استثنیات Proxy Workbench میں لائیں۔"
entrance: both
order: 4.5
---

# دوسری VPN ایپ سے منتقل ہوں

[English](move-from-another-app.md)

آپ کسی دوسری VPN یا پراکسی ایپ سے Proxy Workbench پر آ رہے ہیں اور اپنا کنکشن توڑے بغیر اپنے سرور اور ویب سائٹس کی فہرستیں ساتھ لانا چاہتے ہیں۔

کمپیوٹر کا پروگرام ابھی اردو میں دستیاب نہیں ہے اور انگریزی دکھاتا ہے۔ اس لیے اس کے بٹنوں کے نام یہاں انگریزی میں، اور معنی قوسین میں دیے گئے ہیں۔

**کیا منتقل ہوتا ہے:** لنکس (`vless://`، `vmess://`، `ss://` بشمول Outline، `trojan://`، `hysteria2://`، `tuic://`، `anytls://`، `wireguard://`، AmneziaVPN کا `vpn://`)، `https://` سبسکرپشنز، Clash/Mihomo YAML، sing-box JSON، Xray/V2Ray JSON، SIP008 JSON، WireGuard/AmneziaWG `.conf`، Base64 فہرستیں اور `.pwopen`۔

**کیا منتقل نہیں ہوتا:** OpenVPN (`.ovpn`)، IKEv2، SoftEther، اور وہ بند ادائیگی والی VPN ایپس جو صرف ای میل اور پاس ورڈ سے لاگ اِن ہوتی ہیں۔ اگر کوئی فراہم کنندہ اپنے اکاؤنٹ پینل میں WireGuard `.conf` فائل دیتا ہے تو آپ وہ فائل امپورٹ کر سکتے ہیں۔

1. اپنی پرانی ایپ (مثلاً Hiddify، v2rayN، Nekobox، Clash، Outline، WireGuard یا AmneziaVPN) سے اپنے سرور لنکس یا سبسکرپشن URL کاپی کریں، یا کنفیگریشن فائل ایکسپورٹ کریں۔ کلیدیں خفیہ رکھیں۔
2. پرانی VPN ایپ منقطع اور بند کریں تاکہ دونوں ایپس ایک دوسرے کے کام میں رکاوٹ نہ ڈالیں ([کوئی بھی VPN کیسے بند کریں یا ہٹائیں](turn-off-vpn.ur.md))۔
3. Proxy Workbench کھولیں، **Internet** (انٹرنیٹ) میں جائیں اور **I have my own proxy** (میرے پاس اپنا پراکسی ہے) دبائیں۔
4. اپنے لنکس یا `https://` سبسکرپشن چسپاں کریں، یا `.conf`، YAML یا JSON فائل لوڈ کرنے کے لیے **What else fits → Open the file** (اور کیا موزوں ہے → فائل کھولیں) دبائیں۔ Android پر **مزید → میرا اپنا سرور یا پراکسی** کھولیں، پھر چسپاں کریں، **QR کوڈ اسکین کریں** یا **فائل کھولیں**۔
5. **Check and connect** (جانچیں اور کنیکٹ کریں) دبائیں۔ اگر آپ کے پاس براہ راست کھلنے والی ویب سائٹس کے استثنیات تھے (جیسے آپ کا بینک)، تو انہیں **All ways and settings → Choose which sites go through the connection → Everything except** (تمام طریقے اور ترتیبات → چنیں کہ کون سی ویب سائٹس کنکشن سے گزریں → ان کے سوا سب کچھ) میں شامل کریں ([چنیں کہ کیا VPN سے گزرے](whole-computer.ur.md))۔

## اگر کام نہ کرے

- **ایپ فائل نہیں پہچانتی۔** ہمارا انجن `.ovpn`، IKEv2 اور SoftEther کنفیگریشنز سپورٹ نہیں کرتا۔ دیکھیں کہ آپ کا فراہم کنندہ VLESS، Shadowsocks یا WireGuard ایکسپورٹ دیتا ہے یا نہیں۔
- **کوئی سرور جواب نہیں دیتا۔** یقینی بنائیں کہ پرانا VPN پوری طرح بند ہے اور آپ کی کلید کی میعاد ختم نہیں ہوئی ([اپنا سرور کنیکٹ کریں](i-have-a-key.ur.md))۔
- **خود Proxy Workbench کو دوسرے کمپیوٹر پر لے جانا ہے۔** اس کے بجائے [نئے کمپیوٹر پر منتقل ہوں](new-computer.ur.md) استعمال کریں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر پروجیکٹ کو لکھیں۔
