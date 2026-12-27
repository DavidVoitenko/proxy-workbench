---
layout: guide
lang: ur
title: "Steam Deck: پہلی اپ ڈیٹ اور Gaming Mode میں VPN"
description: "نئے Steam Deck کو VPN نیٹ ورک پر اپ ڈیٹ کریں اور SteamOS تبدیل کیے بغیر Gaming Mode میں WireGuard VPN چالو رکھیں۔"
entrance: open
order: 19.5
---

# Steam Deck: پہلی اپ ڈیٹ اور Gaming Mode میں VPN

[English](steam-deck.md)

نیا Steam Deck کسی پابندی والے نیٹ ورک پر پہلی اپ ڈیٹ ڈاؤن لوڈ نہیں کر پا رہا، یا Gaming Mode پر واپس جانے پر آپ کا VPN بند ہو جاتا ہے۔

## پہلی شروعات اور اپ ڈیٹ

ابتدائی سیٹ اپ اسکرین میں پراکسی کا خانہ نہیں ہوتا، اور عام Android ہاٹ اسپاٹ VPN کو نظرانداز کرتا ہے۔ Steam Deck کو ایسے نیٹ ورک سے جوڑیں جو پہلے سے VPN لے جا رہا ہو:

- [اپنے سرور والا روٹر](home-router.ur.md)، یا [Linux پر ہوم گیٹ وے](home-gateway.ur.md)۔
- ایسا Windows کمپیوٹر جس پر Proxy Workbench چل رہا ہو، **Entire computer** (پورا کمپیوٹر) آن ہو اور ہاٹ اسپاٹ کے لیے انٹرنیٹ شیئرنگ سیٹ ہو (دیکھیں [Xbox](xbox.ur.md))۔

[Valve کے رہنما](https://help.steampowered.com/en/faqs/view/69E3-14AF-9764-4C28) کے مطابق، LCD ماڈل بیٹری اسٹوریج موڈ میں آتے ہیں: Deck آن کرنے سے پہلے تھوڑی دیر چارجر لگائیں۔

## Gaming Mode میں VPN

Desktop Mode میں WireGuard پروفائل شامل کرنے سے یہ NetworkManager میں محفوظ رہتی ہے، اور SteamOS کی سسٹم فائلوں میں کوئی تبدیلی نہیں کرنی پڑتی ([Steam Deck Desktop FAQ](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C)):

1. STEAM → Power → Switch to Desktop دبائیں (دائیں ٹریک پیڈ سے ماؤس چلتا ہے؛ STEAM + X سے کی بورڈ کھلتا ہے)۔
2. [اپنے سرور](i-have-a-key.ur.md) کے لیے WireGuard `.conf` فائل محفوظ کریں اور اسے Steam Deck پر کاپی کریں۔
3. System Settings → Connections (یا Network) → + → Import VPN connection کھولیں، `.conf` فائل منتخب کریں اور محفوظ کریں۔
4. نئے VPN کنکشن پر Connect پر کلک کریں اور براؤزر میں کوئی ویب سائٹ کھول کر جانچیں۔
5. ڈیسک ٹاپ پر Return to Gaming Mode پر ڈبل کلک کریں۔ موڈ بدلنے کے بعد دیکھیں کہ VPN اب بھی چالو ہے یا نہیں۔ یہ فرض نہ کریں کہ یہ نیند (sleep) یا ری اسٹارٹ کے بعد بھی چلتا رہے گا۔ اسے بند کرنے کے لیے Desktop Mode پر واپس جا کر منقطع کریں۔

اپنے سرور کے بغیر آپ Desktop Mode کی نیٹ ورک ترتیبات میں [Android کے VPN شیئر کریں](share-from-phone.ur.md) یا کمپیوٹر سے ملا **پتہ** اور **پورٹ** استعمال کر کے دستی HTTP/HTTPS پراکسی لگا سکتے ہیں۔ صرف وہ ایپس جو پراکسی استعمال کرتی ہیں اپنا TCP ٹریفک اس سے گزارتی ہیں۔ UDP والے آن لائن گیمز آپ کا اصل پتہ دکھا سکتے ہیں۔

## اگر کام نہ کرے

- نیند یا اپ ڈیٹ کے بعد VPN غائب ہو گیا۔ Desktop Mode پر جائیں اور محفوظ کی ہوئی WireGuard پروفائل دوبارہ کنیکٹ کریں۔ `pacman` کے ذریعے VPN ٹولز انسٹال نہ کریں، کیونکہ SteamOS اپ ڈیٹس سسٹم کی تبدیلیاں مٹا دیتی ہیں۔
- شیئرنگ بند کرنے کے بعد انٹرنیٹ نہیں آتا۔ Desktop Mode کی نیٹ ورک ترتیبات میں دستی پراکسی بند کریں۔
- پہلی اپ ڈیٹ اٹک جاتی ہے۔ VPN والے روٹر سے تار والا Ethernet ایڈاپٹر جوڑ کر آزمائیں، یا کوئی قریبی سرور چنیں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر پروجیکٹ کو لکھیں۔
