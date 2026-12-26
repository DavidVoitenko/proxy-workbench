---
layout: guide
lang: ur
title: "ٹرمینل سے Proxy Workbench کنٹرول کریں"
description: "ایپ ونڈو کھولے بغیر کنیکٹ کریں، حالت اور ویب سائٹس جانچیں، اور منقطع کریں۔"
entrance: expert
order: 35
---

# ٹرمینل سے Proxy Workbench کنٹرول کریں

[English](terminal-control.md)

آپ ونڈو کھولے بغیر ٹرمینل سے کنیکٹ کرنا، یہ جانچنا کہ کوئی ویب سائٹ کھلتی ہے یا نہیں، اور منقطع کرنا چاہتے ہیں، یا پہلے سے چلتے کنکشن کو کنٹرول کرنا چاہتے ہیں۔

Python پیکیج کے ساتھ کمانڈ `proxy-workbench` ہے اور Windows انسٹالر کے ساتھ `proxy-workbench-cli` ہے۔

1. اگر کنکشن والا حصہ موجود نہ ہو تو اسے ایک بار انسٹال کریں: `proxy-workbench unblock install`۔ اگر ڈاؤن لوڈ بلاک ہو تو محفوظ کیا ہوا Mihomo آرکائیو یا `.pwopen` فائل `--file FILE` کے ساتھ دیں۔
2. اختیاری: اپنی کلید یا پراکسی محفوظ کرنے کے لیے `proxy-workbench unblock add` (لائن پیسٹ کر کے Ctrl+D دبائیں) یا `proxy-workbench unblock add --file FILE` چلائیں۔ خودکار موڈ کے لیے یہ قدم چھوڑ دیں۔
3. کنیکٹ کریں اور یہ ٹرمینل کھلا رہنے دیں:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   بغیر سوال عوامی سروروں کی اجازت کے لیے `--agree` شامل کریں، یا صرف اپنی کلیدوں کے لیے `--own` استعمال کریں۔ صرف مقامی `127.0.0.1:PORT` پراکسی (HTTP اور SOCKS5) لینے کے لیے `--system-proxy` ہٹا دیں۔ پانچ منٹ بعد خودکار منقطع ہونے کے لیے `--try-minutes 5` شامل کریں۔
4. دوسرے ٹرمینل میں حالت اور ویب سائٹس جانچیں:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   ویب سائٹ کے نام کے بغیر `check` مصنوعی ذہانت کی سروسز جانچتا ہے۔
5. پہلے ٹرمینل میں `Ctrl+C` دبا کر منقطع کریں، یا دوسرے ٹرمینل سے `proxy-workbench unblock down` چلائیں۔
6. اسکرپٹس کے لیے `up`، `status`، `check` یا `down` کے ساتھ `--json` شامل کریں۔

## اگر کام نہ کرے

- **حصہ موجود نہیں (`core_missing`)۔** پہلے `proxy-workbench unblock install` چلائیں، یا `up` کے ساتھ `--archive FILE` دیں۔
- **کوئی کلید محفوظ نہیں۔** `proxy-workbench unblock add` چلائیں یا `up` کو `--auto --agree` دیں۔
- **دوسرے ٹرمینل کو کنکشن نظر نہیں آتا۔** دونوں کمانڈوں کو ایک ہی `--data FOLDER` دیں۔
- **کریش کے بعد نیٹ ورک ترتیبات بدلی رہ گئیں۔** `proxy-workbench unblock recover` چلائیں۔
- **مزید اختیارات۔** [کنکشن کے بارے میں سب کچھ](../vpn/connection-control.md) اور [بغیر اسکرین والا Linux سرور](../vpn/linux-server.md) دیکھیں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا پروجیکٹ کو [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر لکھیں۔
