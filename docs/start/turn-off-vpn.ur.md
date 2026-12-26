---
layout: guide
lang: ur
title: "کوئی بھی VPN بند یا حذف کرنے کا طریقہ"
description: "iPhone، Android، Windows یا Mac پر VPN بند یا حذف کریں، اور اگر انٹرنیٹ چلا جائے تو واپس لائیں۔"
entrance: both
order: 6
---

# کوئی بھی VPN بند یا حذف کرنے کا طریقہ

[English](turn-off-vpn.md)

VPN بند کرنے سے یہ آلے پر موجود رہتا ہے۔ اسے ہٹانے سے یہ حذف ہو جاتا ہے۔ پیڈ پلان دونوں صورتوں میں چلتا رہتا ہے: دیکھیں [اسے کیسے منسوخ کریں](cancel-vpn-subscription.ur.md)۔ کیا یہ آلہ آپ کے دفتر یا اسکول کا ہے؟ پہلے اس کی دیکھ بھال کرنے والوں سے پوچھیں۔

## iPhone اور iPad

1. **Settings → General → VPN & Device Management** کھولیں۔
2. VPN بند کرنے کے لیے وہاں اسے منقطع کریں۔
3. اسے ہٹانے کے لیے اس کے ساتھ موجود “i” پر ٹیپ کریں، پھر **Delete VPN**، اور تصدیق کریں ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web))۔
4. VPN کی ایپ بھی حذف کریں: اس کے آئیکون کو دبا کر رکھیں، **Remove App** چنیں اور اسے حذف کریں ([Apple](https://support.apple.com/en-us/101550))۔

## iPhone پر VPN خود آن ہو جاتا ہے

- **Connect On Demand۔** VPN کے ساتھ والے “i” پر ٹیپ کریں۔ اگر **Connect On Demand** نظر آئے تو اسے بند کر دیں۔
- **ایپ۔** کوئی VPN ایپ اسے دوبارہ شامل کر سکتی ہے۔ اس کے اندر خودکار کنکشن بند کریں یا ایپ حذف کر دیں۔
- **پروفائل۔** **Settings → General → VPN & Device Management** میں جو پروفائل نہیں چاہیے اس پر ٹیپ کریں، پھر **Delete Profile**، اور iPhone ری اسٹارٹ کریں۔ پروفائل کے ساتھ آنے والی ترتیبات اور ایپس بھی چلی جاتی ہیں ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web))۔

## Android

1. **Settings → Network & internet → VPN** کھولیں۔ مختلف فونز میں نام الگ ہوتے ہیں: نہ ملے تو ترتیبات میں “VPN” تلاش کریں۔
2. VPN کے ساتھ والے گیئر پر ٹیپ کریں اور اسے بند کریں۔ کیا **Always-on VPN** آن ہے؟ اسے بھی بند کر دیں۔
3. اسے ہٹانے کے لیے **Forget** پر ٹیپ کریں ([Google](https://support.google.com/android/answer/9089766))۔
4. کیا یہ کسی ایپ کے ساتھ آیا تھا؟ **Google Play** میں اپنی پروفائل تصویر، **Manage apps & devices**، **Manage** پر ٹیپ کریں، ایپ چنیں اور **Uninstall** پر ٹیپ کریں ([Google](https://support.google.com/googleplay/answer/13627402))۔

## Windows

1. اسے بند کرنے کے لیے ٹاسک بار پر نیٹ ورک آئیکون چنیں اور VPN بند کر دیں۔ یہی VPN کنکشن **Settings → Network & internet → VPN** میں بھی ہوتے ہیں ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows))۔
2. الگ پروگرام والا VPN: **Settings → Apps → Installed apps** کھولیں، اسے ڈھونڈیں، تین نقطوں پر دبائیں اور **Uninstall** چنیں ([Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98))۔
3. ہاتھ سے شامل کیا گیا Windows کنکشن PowerShell میں ہٹایا جا سکتا ہے: `Get-VpnConnection` نام دکھاتا ہے، `Remove-VpnConnection -Name "the name"` ایک کنکشن ہٹاتا ہے ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection))۔

## Mac

1. **System Settings** کھولیں اور بائیں طرف **VPN** پر کلک کریں۔ سوئچ بند کر دیں۔
2. اسے ہٹانے کے لیے اس کے ساتھ والے “i” پر کلک کریں، پھر **Remove Configuration** ([Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac))۔ **Connect on demand** اسی صفحے پر ہے: اگر VPN واپس آتا ہو تو اسے بند کر دیں۔
3. پروفائل: **System Settings → General → Device Management**، اسے منتخب کریں اور ہٹا دیں ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web))۔
4. ایپ: اگر اس کا ان انسٹالر ہو تو اسے چلائیں، ورنہ اسے **Applications** سے Trash میں کھینچ دیں ([Apple](https://support.apple.com/en-us/102610))۔

## VPN کے بعد انٹرنیٹ نہ ہو

VPN کوئی پراکسی یا DNS ترتیب پیچھے چھوڑ سکتا ہے۔ پہلے کمپیوٹر ری اسٹارٹ کریں، پھر یہاں دیکھیں۔ دفتر کے کمپیوٹر پر یہ ترتیبات جان بوجھ کر رکھی ہو سکتی ہیں۔

- **Windows، پراکسی۔** **Settings → Network & internet → Proxy**: **Use a proxy server** کے ساتھ **Set up** دبائیں، اسے بند کریں اور **Save** دبائیں۔ یہی کام **Use setup script** کے لیے بھی کریں ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows))۔
- **Windows، DNS۔** **Settings → Network & internet → Wi-Fi** یا **Ethernet**، اپنا نیٹ ورک کھولیں، **IP assignment** کے ساتھ **Edit** دبائیں، **Automatic (DHCP)** منتخب کریں اور **Save** دبائیں ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows))۔ پہلے پرانی اقدار نوٹ کر لیں۔
- **Mac، پراکسی۔** **System Settings → Network**، آپ کا کنکشن، **Details → Proxies**: جو پراکسی آپ نے سیٹ نہیں کیں انہیں بند کریں، پھر **OK** دبائیں۔
- **Mac، DNS۔** وہی **Details**، پھر **DNS**: جو سرور آپ نے شامل نہیں کیا اسے منتخب کریں اور مائنس بٹن دبائیں ([Apple](https://support.apple.com/guide/mac-help/mh14127/mac))۔

## اگر وہ VPN Proxy Workbench تھا

کمپیوٹر کا پروگرام ابھی اردو میں دستیاب نہیں ہے اور انگریزی دکھاتا ہے۔ اس لیے اس کے بٹنوں کے نام یہاں انگریزی میں، اور معنی قوسین میں دیے گئے ہیں۔

- **Disconnect** (منقطع کریں) وہ انٹرنیٹ ترتیبات واپس کر دیتا ہے جو ایپ نے بدلی تھیں۔
- کریش کے بعد ایپ دوبارہ شروع کریں۔ اگر یہ کہے کہ ترتیبات واپس نہیں آئیں تو **Details** (تفصیل) اور پھر **Restore the settings** (ترتیبات بحال کریں) دبائیں۔
- کیا آپ نے پورے کمپیوٹر کے لیے انکرپٹڈ DNS آن کیا تھا؟ **Put the previous settings back** (پرانی ترتیبات واپس رکھیں) دبائیں۔
- سب کچھ ہٹانے کے لیے [ایپ کو ہٹائیں](remove-the-app.ur.md) پر عمل کریں۔

ایپ صرف اپنی تبدیلیاں واپس کرتی ہے۔ کسی دوسرے VPN نے جو چھوڑا ہو اسے اوپر بتائے طریقے سے خود ہٹائیں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر پروجیکٹ کو لکھیں۔
