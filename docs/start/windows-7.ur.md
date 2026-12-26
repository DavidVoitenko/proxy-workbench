---
layout: guide
lang: ur
title: "Windows 7: نئے کمپیوٹر سے VPN شیئر کریں"
description: "گھر کے کسی نئے کمپیوٹر پر چل رہے Proxy Workbench کے ذریعے Windows 7 پی سی کا براؤزر ٹریفک گزاریں۔"
entrance: open
order: 40
---

# Windows 7: نئے کمپیوٹر سے VPN شیئر کریں

[English](windows-7.md)

Proxy Workbench، Windows 7 پر نہیں چلتا، اس لیے پرانا Windows 7 کمپیوٹر اسی گھر کے نیٹ ورک پر موجود نئے کمپیوٹر کا VPN استعمال کر سکتا ہے۔

کمپیوٹر کا پروگرام ابھی اردو میں دستیاب نہیں ہے اور انگریزی دکھاتا ہے۔ اس لیے اس کے بٹنوں کے نام یہاں انگریزی میں، اور معنی قوسین میں دیے گئے ہیں۔

1. اسی گھر کے نیٹ ورک پر کسی نئے Windows، macOS یا Linux کمپیوٹر پر Proxy Workbench کھولیں، **Internet** (انٹرنیٹ) پر جائیں اور **Connect** (کنیکٹ کریں) دبائیں۔
2. **All ways and settings → Connect a phone, a TV, a console or a router → TV and console → Console, or a TV with a proxy setting** (تمام طریقے اور ترتیبات → فون، ٹی وی، کنسول یا روٹر جوڑیں → ٹی وی اور کنسول → کنسول، یا پراکسی ترتیب والا ٹی وی) کھولیں، پھر **Show the address and the port** (پتہ اور پورٹ دکھائیں) دبائیں۔ **Address** (پتہ) اور **Port** (پورٹ) نوٹ کر لیں (عام طور پر `8888`، `8080` یا `3128`)۔
3. Windows 7 پی سی کو اسی گھر کے روٹر سے جوڑیں (Wi-Fi یا کیبل، گیسٹ نیٹ ورک نہیں)۔
4. Windows 7 پر **Control Panel → Network and Internet → Internet Options → Connections → LAN settings** کھولیں۔
5. **Use a proxy server for your LAN** پر نشان لگائیں، نئے کمپیوٹر کا **Address** (پتہ) اور **Port** (پورٹ) لکھیں، **Bypass proxy server for local addresses** پر نشان لگائیں، اور دو بار **OK** کلک کریں۔
6. Windows 7 پر کوئی ویب صفحہ کھولیں (پہلی بار شاید ناکام ہو جائے)، نئے کمپیوٹر پر **Yes, allow** (ہاں، اجازت دیں) دبائیں، اور صفحہ دوبارہ لوڈ کریں۔

[Microsoft نے جنوری 2020 میں Windows 7 کے سیکیورٹی اپ ڈیٹس بند کر دیے تھے](https://learn.microsoft.com/en-us/lifecycle/products/windows-7)۔ Windows 7 کو آن لائن بینکنگ، ای میل پاس ورڈ یا حساس اکاؤنٹس کے لیے استعمال نہ کریں، اور اجنبیوں کے مفت سروروں سے لاگ اِن نہ بھیجیں ([یہ کتنا محفوظ ہے؟](is-it-safe.ur.md))۔

کچھ پروگرام Windows کی LAN پراکسی ترتیبات کو نظر انداز کر دیتے ہیں۔ Firefox میں **Use system proxy settings** منتخب کریں یا وہی پتہ اور پورٹ درج کریں۔ جب نیا کمپیوٹر بند ہو یا شیئرنگ رک جائے تو Windows 7 پر **Use a proxy server for your LAN** سے نشان ہٹا دیں تاکہ انٹرنیٹ دوبارہ چل سکے۔

## اگر کام نہ کرے

- **نیا کمپیوٹر اجازت نہیں مانگتا۔** یقینی بنائیں کہ دونوں پی سی ایک ہی غیر گیسٹ نیٹ ورک پر ہیں۔ اگر نئے پی سی کا فائر وال آنے والے کنکشنز کے بارے میں پوچھے تو اجازت دے دیں۔
- **پہلے چلا اور ری اسٹارٹ کے بعد رک گیا۔** ہو سکتا ہے آپ کے روٹر نے نئے کمپیوٹر کو نیا پتہ دیا ہو۔ صفحہ چیک کریں اور Windows 7 پر پتہ اپ ڈیٹ کر دیں۔
- **بند کرنے کے بعد انٹرنیٹ نہیں چل رہا۔** Windows 7 کی **LAN settings** میں **Use a proxy server for your LAN** سے نشان ہٹا دیں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا پروجیکٹ کو [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر لکھیں۔
