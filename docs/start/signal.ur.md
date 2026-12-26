---
layout: guide
lang: ur
title: "Signal کے پیغامات، کالز اور TLS پراکسی"
description: "Signal کے پیغامات اور کالز کو VPN کے ذریعے جوڑیں، یا Signal TLS پراکسی کا ربط درج کریں۔"
entrance: open
order: 31
---

# Signal کے پیغامات، کالز اور TLS پراکسی

[English](signal.md)

آپ کے نیٹ ورک پر Signal پیغامات نہیں بھیجتا یا وائس اور ویڈیو کالز کنیکٹ نہیں کر پاتا۔

## کیا کرنا ہے

کمپیوٹر کا پروگرام ابھی اردو میں دستیاب نہیں ہے اور انگریزی دکھاتا ہے۔ اس لیے اس کے بٹنوں کے نام یہاں انگریزی میں، اور معنی قوسین میں دیے گئے ہیں۔

1. اگر آپ کے آلے پر دستیاب ہو تو پہلے Signal میں موجود سنسرشپ سے بچاؤ کی سہولت آزمائیں (Signal Settings → Privacy → Advanced → Censorship circumvention)۔
2. کمپیوٹر پر Proxy Workbench کھولیں، **Internet** (انٹرنیٹ) منتخب کریں، **Connect** (کنیکٹ کریں) دبائیں اور **Entire computer** (پورا کمپیوٹر) آن کریں ([منتخب کریں کہ VPN سے کیا گزرے](whole-computer.ur.md)) تاکہ Signal Desktop اور UDP کال ٹریفک VPN سے گزریں۔
3. فون پر کسی قابل اعتماد شخص کا بھیجا ہوا Signal پراکسی ربط (`https://signal.tube/#...`) کھولیں اور Signal میں اس کی تصدیق کریں ([Signal Proxy Support](https://support.signal.org/hc/articles/360056058012-Proxy-Support))۔
4. کسی سرور پر اپنا TLS پراکسی چلانے کے لیے سرکاری [Signal-TLS-Proxy](https://github.com/signalapp/Signal-TLS-Proxy) رہنما پر عمل کریں۔ Proxy Workbench خودکار طور پر Signal TLS پراکسی سیٹ نہیں کرتا۔

## Android فون پر

1. [Workbench VPN](phone-android.ur.md) کھولیں، **کس لیے: ہر کام** پر ٹیپ کریں اور **کالز** منتخب کریں۔
2. **کنیکٹ کریں** پر ٹیپ کریں اور اگر آواز ٹھیک نہ آ رہی ہو تو **مزید** → **گیم اور کال** دیکھیں۔

Signal پیغامات اور کالز کو شروع سے آخر تک انکرپٹ کرتا ہے، اس لیے پراکسی یا VPN سرور پیغامات کا مواد نہیں پڑھ سکتا، البتہ پراکسی آپ کا IP پتہ دیکھتی ہے۔ Signal کالز کو TCP 443 درکار ہوتا ہے اور گروپ کالز کے لیے UDP (بشمول پورٹس 3478 اور 10000) کھلا ہونے پر یہ سب سے بہتر کام کرتی ہیں ([Signal Support](https://support.signal.org/hc/articles/360056058012-Proxy-Support))۔

## اگر کام نہ کرے

- پیغامات چلتے ہیں لیکن کالز نہیں لگتیں۔ سرور شاید UDP بلاک کر رہا ہے۔ کمپیوٹر پر **Another server** (دوسرا سرور) دبائیں، یا Android پر **گیم اور کال** استعمال کریں۔
- Signal Desktop آف لائن رہتا ہے۔ دیکھیں کہ **Entire computer** (پورا کمپیوٹر) آن ہے یا نہیں۔
- TLS پراکسی کا ربط کنیکٹ نہیں ہوتا۔ اسے چلانے والے شخص سے رابطہ کریں، یا اس کے بجائے VPN استعمال کریں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر پروجیکٹ کو لکھیں۔
