---
layout: guide
lang: ur
title: "پورا Linux ایک ہی پتے سے گزاریں"
description: "آزمائش اور جانچ کے ساتھ پورے Linux سسٹم کو ایک پراکسی یا سرور پتے سے گزاریں۔"
entrance: expert
order: 36
---

# پورا Linux ایک ہی پتے سے گزاریں

[English](linux-whole-system.md)

براؤزر کی پراکسی ترتیبات ٹرمینل ٹولز، پس منظر کی سروسز اور بہت سی Linux ایپس کو براہ راست جانے دیتی ہیں۔ آپ ایک تیار کمانڈ اور جانچ کے ساتھ پوری Linux مشین کو ایک پتے سے گزار سکتے ہیں۔

مکمل تحفظ (`--device --kill-switch`) root کے طور پر چلتا ہے اور اسے Linux کرنل 5.12 یا نیا چاہیے (خودکار آغاز کے لیے `systemd` بھی)۔ ہر صارف کی کلیدیں الگ محفوظ ہوتی ہیں، اس لیے ہر قدم پر `sudo` لگاتے رہیں۔

1. root کے لیے Mihomo جزو انسٹال کریں: `sudo proxy-workbench unblock install`۔
2. اپنا پتہ محفوظ کریں (کوئی پراکسی جیسے `socks5://user:pass@host:port`، `http://...`، یا کوئی سرور لنک جیسے `vless://...`، `wireguard://...`): `sudo proxy-workbench unblock add` چلائیں، لائن چسپاں کریں اور Ctrl+D دبائیں۔ اسکیم کے بغیر سادہ `host:port` پراکسی کے لیے `--kind socks5` یا `--kind http` شامل کریں۔
3. پہلے پانچ منٹ کی آزمائش سے شروع کریں تاکہ اگر رسائی ٹوٹ جائے تو سب کچھ خود واپس آ جائے:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   SSH کے دوران ایپ SSH پورٹ ڈھونڈ کر کھلا رکھتی ہے۔ اگر پورٹ نہ ملے تو `--open-port 22` شامل کریں۔ جانچ کے بعد `--try-minutes 5` ہٹا دیں (یا عوامی سرورز کے لیے `--own` کی جگہ `--auto --agree` لکھیں)۔
4. دوسرے ٹرمینل میں حالت اور باہر دکھنے والا پتہ جانچیں:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. `Ctrl+C` یا `sudo proxy-workbench unblock down` سے منقطع کریں۔ Linux کے ساتھ خودکار شروع کرنے کے لیے:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

ونڈو والے Linux ڈیسک ٹاپ پر اس کے بجائے **Internet → All ways and settings → Entire computer** (انٹرنیٹ → تمام طریقے اور ترتیبات → پورا کمپیوٹر) آن کریں (اسے `polkit`/`pkexec` چاہیے؛ دیکھیں [چنیں کہ کیا VPN سے گزرے](whole-computer.ur.md))۔

کمپیوٹر کا پروگرام ابھی اردو میں دستیاب نہیں ہے اور انگریزی دکھاتا ہے۔ اس لیے اس کے بٹنوں کے نام یہاں انگریزی میں، اور معنی قوسین میں دیے گئے ہیں۔

## اگر کام نہ کرے

- **دوسرا VPN (WireGuard، Tailscale) چل رہا ہے۔** `--device` انکار کر دیتا ہے تاکہ وہ ٹنل محفوظ رہے؛ پہلے اسے بند کریں یا براہ راست SSH سے لاگ اِن کریں۔
- **root کہتا ہے کہ کوئی کلید نہیں ہے۔** `sudo` کے بغیر `add` چلانے سے کلیدیں آپ کے عام صارف میں محفوظ ہو گئی تھیں؛ `sudo proxy-workbench unblock add` چلائیں۔
- **کسی آنے والی سروس کا پورٹ کھلا رکھنا ہے۔** `--open-port PORT` شامل کریں (خود ہوسٹ پر TCP؛ Docker کنٹینرز kill switch سے بلاک رہتے ہیں)۔
- **مزید تفصیل۔** دیکھیں [اسکرین کے بغیر Linux سرور](../vpn/linux-server.md)۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر پروجیکٹ کو لکھیں۔
