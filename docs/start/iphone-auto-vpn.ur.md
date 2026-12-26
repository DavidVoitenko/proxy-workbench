---
layout: guide
lang: ur
title: "iPhone پر VPN کا خودکار آغاز: اجنبی Wi-Fi اور منتخب ایپس"
description: "Shortcuts، Connect On Demand اور ہمارے کنفیگریشن پروفائل جنریٹر کی مدد سے iPhone پر VPN خود بخود آن کرنے کا طریقہ۔"
entrance: open
order: 14.1
---

# iPhone پر VPN کا خودکار آغاز: اجنبی Wi-Fi اور منتخب ایپس

[English](iphone-auto-vpn.md)

کمپیوٹر کے بغیر، آپ کا iPhone جب آپ کوئی منتخب ایپ کھولیں یا گھر کا Wi-Fi چھوڑیں تو Apple کی **Shortcuts** ایپ ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) اور [Karing](https://apps.apple.com/app/id6472431552) کی مدد سے VPN خود بخود آن کر سکتا ہے۔ VPN کو مسلسل آن رکھنے کے لیے iOS کا **Connect On Demand** استعمال کریں ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web))۔

## منتخب ایپ کے ساتھ

Hiddify میں باہر سے ٹنل شروع کرنے کا Shortcuts ایکشن نہیں ہے، اس لیے **Karing** استعمال کریں۔ پہلے ایک بار Karing کے اندر دستی طور پر کنیکٹ کریں تاکہ iOS VPN کنفیگریشن محفوظ کر لے۔

1. **Shortcuts** کھولیں اور **Automation** ٹیب پر جائیں۔
2. **+** پر ٹیپ کریں اور **App** منتخب کریں۔
3. مطلوبہ ایپ منتخب کریں، **Is Opened** برقرار رکھیں، **Run Immediately** چنیں اور **Next** پر ٹیپ کریں۔
4. **New Blank Automation** پر ٹیپ کریں، **Karing** تلاش کریں، اس کا VPN ٹوگل ایکشن شامل کریں اور **ON** کو آن پر رکھیں۔
5. **Done** پر ٹیپ کریں۔ ایپ بند کرنے پر VPN بند کرنے کے لیے **Is Closed** اور سوئچ آف کے ساتھ دوسری آٹومیشن بنائیں۔

کچھ iOS ورژنز پر Karing کا Shortcuts ٹوگل صورتحال اپ ڈیٹ کرنے میں ناکام ہو سکتا ہے: ایسا ہو تو سیدھے Karing کے اندر ڈھال پر ٹیپ کریں۔

## اجنبی Wi-Fi پر

Shortcuts کسی بھی انجانے Wi-Fi کے بجائے نامزد نیٹ ورکس پر چلتا ہے، اس لیے اپنے گھر کے نیٹ ورک کو چنیں:

1. **Shortcuts** میں **Automation → + → Wi-Fi** کھولیں ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios))۔
2. اپنے گھر کا نیٹ ورک چنیں، اس سے منقطع ہونے کا انتخاب کریں، **Run Immediately** چنیں اور VPN آن کرنے کے لیے **Karing** کا ایکشن شامل کریں۔
3. ایک دوسری آٹومیشن بنائیں جو گھر کے نیٹ ورک سے جڑنے پر **Karing** بند کر دے۔

VPN کو ہر وقت کنیکٹ رکھنے کے لیے **Settings → VPN** کھولیں، **Karing** کے ساتھ “i” پر ٹیپ کریں اور **Connect On Demand** آن کریں (یا Karing کے اندر **Always keep connected**)۔

اگر VPN خود بخود آن ہوتا رہے اور آپ اسے روکنا چاہیں تو [کسی بھی VPN کو بند یا ختم کرنے کا طریقہ](turn-off-vpn.ur.md) دیکھیں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا پروجیکٹ کو [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر لکھیں۔
