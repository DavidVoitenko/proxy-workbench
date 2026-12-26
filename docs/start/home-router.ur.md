---
layout: guide
lang: ur
title: "اپنے VPN سرور کے لیے راؤٹر کی فائل تیار کریں"
description: "راؤٹر کے چھ خاندانوں کے لیے WireGuard پروفائل یا OpenClash کے لیے VLESS پروفائل بنائیں۔ فائل آف لائن جانچیں اور واپسی کا راستہ محفوظ رکھیں۔"
entrance: open
order: 34.1
---

# اپنے VPN سرور کے لیے راؤٹر کی فائل تیار کریں

[English](home-router.md)

آپ کو [آپ کا اپنا سرور](own-server.ur.md) اور راؤٹر کے لیے ایک الگ کلائنٹ پروفائل چاہیے۔ ایک ہی WireGuard کلائنٹ کو ایک ہی وقت میں فون پر بھی استعمال نہ کریں۔ مفت عوامی فہرستوں کو راؤٹر سے دور رکھیں۔ یہ کمانڈ ایک مقامی فائل لیتی ہے اور اس بات کی تصدیق نہیں کر سکتی کہ سرور کس کا ہے۔

## فائل تیار کریں

1. **پہلے اپنے کمپیوٹر پر بیک اپ محفوظ کریں۔** موجودہ DNS، روٹس، آلات کے اصول اور VPN ترتیبات لکھ لیں۔ جانچ کے دوران راؤٹر سے تار کے ذریعے جڑے رہیں۔ ایک نیا پروفائل نام استعمال کریں۔
2. Linux یا macOS پر جہاں Proxy Workbench انسٹال ہے، اپنی ذاتی پروفائل کو ایک نجی مقامی فولڈر میں `input.conf` کے نام سے محفوظ کریں۔ حد 16 KiB ہے۔ ایک عام فائل استعمال کریں اور کلید کو کمانڈ لائن سے باہر رکھیں۔
3. نیچے پہلے کالم سے ایک نام چنیں۔ مثلاً Keenetic کے لیے چلائیں:

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. امپورٹ کرنے سے پہلے `router-kit/steps.txt` کھولیں۔ پروگرام پروفائل کو آف لائن جانچتا ہے، امپورٹ فائل `0600` اجازتوں کے ساتھ لکھتا ہے اور راؤٹر میں کوئی تبدیلی نہیں کرتا۔ ہر بار نیا فولڈر چنیں۔ فولڈر اور بیک اپ کو نجی رکھیں۔

WireGuard کو ایک معیاری کلائنٹ فائل چاہیے جس میں ایک انٹرفیس، ایک پیئر، ایک IPv4 پتہ اور `AllowedIPs = 0.0.0.0/0` ہو۔ اگر آپ IPv6 پتہ شامل کرتے ہیں تو اس کے ساتھ `::/0` بھی دیں۔ صرف IPv4 والی پروفائل میں بھی IPv6 ٹریفک کو ٹنل سے باہر جانے سے روکنے کے لیے `::/0` درج ہو سکتا ہے۔ اسکرپٹس، سرچ ڈومینز، AmneziaWG اور آپس میں ٹکرانے والے روٹس مسترد کر دیے جاتے ہیں۔ پروگرام ایک صاف `home.conf` لکھتا ہے اور اسے دوبارہ پڑھ کر جانچتا ہے۔ امپورٹ کرنے سے پہلے اپنے ماڈل میں IPv6، DNS اور اضافی خانوں کی حمایت جانچ لیں۔

VLESS صرف `openwrt` پر [OpenClash](https://github.com/vernesong/OpenClash) اور موزوں Mihomo کور کے ساتھ استعمال ہوتا ہے۔ ان پٹ فائل میں TLS سرٹیفکیٹ کی جانچ یا Reality والا ایک VLESS لنک محفوظ کریں۔ کمانڈ `home.yaml` بناتی ہے۔ OpenClash میں **Config Manage → Upload** استعمال کریں۔ اسے چالو کرنے سے پہلے اس کے روٹنگ اور DNS سیٹ اپ جانچ لیں۔ یہ OpenWrt کے لیے ایک الگ پیکج ہے۔ اس کمانڈ میں جدول کا کوئی اور نام VLESS قبول نہیں کرتا۔

## WireGuard کہاں امپورٹ کریں

اپنے ماڈل کے لیے بنانے والے کی رہنمائی استعمال کریں۔ اگر بتایا گیا کلائنٹ یا امپورٹ کا اختیار موجود نہ ہو تو یہیں رک جائیں۔

| نام | امپورٹ اور روٹنگ |
| --- | --- |
| `openwrt` | [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js) کے ساتھ [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client)۔ Network → Interfaces میں `pwhome` نام سے WireGuard VPN انٹرفیس شامل کریں۔ Load configuration استعمال کریں۔ فائر وال زون، فارورڈنگ اور Route Allowed IPs جانچیں۔ ڈیفالٹ روٹ پورے گھر پر اثر ڈال سکتا ہے۔ |
| `keenetic` | WireGuard کے ساتھ [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html)۔ Other connections → WireGuard میں Import from a file منتخب کریں۔ [ٹنل کے ذریعے انٹرنیٹ رسائی](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) اور کنکشن کی ترجیحات جانچیں۔ |
| `mikrotik` | `wg-import config-file` کے ساتھ [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/)۔ Files میں `home.conf` اپ لوڈ کریں، پھر `steps.txt` میں موجود امپورٹ کمانڈ استعمال کریں۔ امپورٹ کے بعد اپ لوڈ کی گئی فائل ہٹا دیں۔ انٹرفیس کا پتہ، روٹس، فائر وال اور source NAT جانچیں۔ صرف امپورٹ کرنے سے TV کا ٹریفک خود بخود روٹ نہیں ہوتا۔ |
| `asus-merlin` | WireGuard Client کے ساتھ [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog)۔ VPN → VPN Client میں WireGuard چنیں، فائل امپورٹ کریں اور VPN Director میں آلے کا اصول سیٹ کریں۔ |
| `gl-inet` | [GL.iNet فرم ویئر 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/)۔ VPN → WireGuard Client میں دستی طور پر ایک پروفائل شامل کریں اور فائل اپ لوڈ کریں۔ VPN Dashboard میں پروفائل اور آلات منتخب کریں۔ |
| `fritzbox` | [WireGuard فراہم کنندہ امپورٹ کے ساتھ FRITZ!OS](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/)۔ Internet → Permit Access → VPN (WireGuard) میں نیٹ ورک کنکشن شامل کریں۔ دور والی طرف کے لیے موجودہ کنفیگریشن منتخب کریں اور فائل امپورٹ کریں۔ جانچیں کہ کون سے آلات اسے استعمال کریں گے۔ |

## جانچیں اور واپس پہلے جیسا کریں

چالو کرنے سے پہلے DNS، IPv6 اور ٹنل منقطع ہونے پر ٹریفک روکنے کا اختیار جانچ لیں، ورنہ راؤٹر ٹریفک براہ راست بھیج سکتا ہے۔ ممکن ہو تو ایک آلے سے شروع کریں۔ [اس کا پتہ جانچیں](check-connection.ur.md) اور تصدیق کریں کہ VPN سرور بند کرنے پر نیا صفحہ لوڈ ہونا بند ہو جاتا ہے۔

واپس پہلے جیسا کرنے کے لیے آلے کا اپنا نیا اصول ہٹائیں، نئی پروفائل بند اور حذف کریں، پھر اصل روٹس، فائر وال اور DNS بحال کریں۔ OpenWrt پر `ifdown pwhome` صرف اسی نام سے بنایا گیا انٹرفیس روکتا ہے۔ OpenClash کے لیے اسے بند کر کے اس کی پچھلی فائل اور موڈ بحال کریں۔ MikroTik پر بند کرنے سے پہلے انٹرفیس کا نام جانچ لیں۔ پورا بیک اپ بحال کرنے سے بعد کی تبدیلیاں بھی ختم ہو جاتی ہیں اور راؤٹر دوبارہ شروع ہوتا ہے۔ پہلے `steps.txt` میں دیے گئے الگ مراحل پڑھیں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا پروجیکٹ کو [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر لکھیں۔
