---
layout: guide
lang: ur
title: "اپنا محفوظ VPN: کیا اور کہاں سے خریدیں"
description: "کون سا سرور لیں، کتنی قیمت ہے، ادائیگی کیسے کریں اور اس کے بعد کیا دبائیں۔ بیچنے والوں کی قیمتیں تاریخ اور لنکس کے ساتھ۔"
entrance: expert
order: 29
---

# اپنا محفوظ VPN: کیا اور کہاں سے خریدیں

[English](buy-own-vpn.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **آپ کو 3.3.3 سے نیا ورژن چاہیے۔** نمبر ایپ کے صفحے کے آخر میں ہوتا ہے۔ اگر [ریلیز کی فہرست](https://github.com/DavidVoitenko/proxy-workbench/releases) میں کچھ نیا نہیں ہے، تو یہ بٹن ابھی ایپ میں موجود نہیں ہیں۔
<!-- {% endcomment %} -->

آپ ایک چھوٹا سرور کرائے پر لیتے ہیں، اور Proxy Workbench اسے صرف آپ کے لیے VPN بنا دیتا ہے۔ کرایہ مہینے کے تقریباً 2 سے 7 ڈالر یا یورو ہے، ایپ خود مفت ہے۔ کمپیوٹر پر ٹرمینل کی ضرورت نہیں۔ ہوسٹنگ سائٹ پر سرور کے کنسول میں آپ کو ایک یا دو بنی بنائی کمانڈز چسپاں کرنی پڑ سکتی ہیں۔

**آپ کو یہ بٹن چاہیے: A safe VPN of your own (آپ کا اپنا محفوظ VPN)**۔ یہ صفحہ **Tools** (ٹولز) اور **Internet → All ways and settings** (انٹرنیٹ → تمام طریقے اور ترتیبات) میں ہے۔

کمپیوٹر کا پروگرام ابھی اردو میں دستیاب نہیں ہے اور انگریزی دکھاتا ہے۔ اس لیے اس کے بٹنوں کے نام یہاں انگریزی میں، اور معنی قوسین میں دیے گئے ہیں۔

## کیا آپ کو اس کی ضرورت ہے

| | مفت سرور | آپ کا اپنا سرور | تیار پیڈ VPN |
| --- | --- | --- | --- |
| قیمت | 0 | تقریباً $2–7 یا €2–7 ماہانہ | بیچنے والے کو دیکھیں |
| سیٹ اپ | ایک بٹن | ہوسٹنگ کمپنی میں آرڈر اور ایپ میں تین مراحل | عموماً ان کی ایپ اور اکاؤنٹ |
| کون دیکھتا ہے کہ آپ کون سی ویب سائٹس کھولتے ہیں | سرور کا مالک، ایک اجنبی | ہوسٹنگ کمپنی دیکھ سکتی ہے کہ سرور کن پتوں سے جڑتا ہے | کمپنی؛ وہ کیا ریکارڈ کرتی ہے یہ اس کے اپنے الفاظ سے پتا چلتا ہے |
| پتہ اور کون استعمال کرتا ہے | کوئی بھی | صرف آپ اور وہ لوگ جنہیں آپ نے کلید دی ہو | دوسرے گاہک |
| کتنے ملک | بہت سے، مگر ہمیشہ نہیں | ہر سرور کے لیے ایک | عموماً بہت سے |
| کیا ہو سکتا ہے | سرور کسی بھی دن غائب ہو جاتا ہے | پتہ بلاک ہو جاتا ہے، اور نیا لینا پڑتا ہے | ویب سائٹس مشترکہ پتہ پہچان کر رد کر دیتی ہیں |

ابھی یقین نہیں ہے؟ مفت بٹن **Connect** (کنیکٹ کریں) سے شروع کریں۔ مفت سرور پاس ورڈ، بینک یا کام کے لیے نہیں ہیں: ان کے لیے آپ کو اپنا سرور یا کوئی قابلِ بھروسا کمپنی چاہیے۔

آپ کا اپنا سرور آپ کو غائب نہیں کر دیتا۔ ہوسٹنگ کمپنی جانتی ہے کہ کون ادائیگی کر رہا ہے۔ جس ویب سائٹ پر آپ لاگ اِن کرتے ہیں وہ جانتی ہے کہ آپ کون ہیں۔ پتہ ہمیشہ ایک ہی اور صرف آپ کا ہوتا ہے، اس لیے ویب سائٹس آپ کو اس سے پہچان سکتی ہیں۔

## کیا خریدیں

اسے VPS یا “ورچوئل سرور” کہتے ہیں۔ آرڈر میں یہ منتخب کریں:

- **میموری:** 1 GB کافی ہے، 512 MB سے بھی کام چل جاتا ہے۔ زیادہ کے لیے ادائیگی کرنے کی وجہ نہیں۔
- **سسٹم:** سادہ Ubuntu یا Debian۔ پہلے سے لگے پروگراموں والا امیج (WordPress، LEMP، Plesk) نہ لیں: اس کا ویب سرور وہ پورٹ روک لیتا ہے جو VPN کو چاہیے۔ Amazon Lightsail پر یہ ٹیب **OS Only** ہے۔
- **پتہ:** اپنا الگ IPv4۔ سب سے سستے پلان میں کبھی صرف IPv6 ہوتا ہے: وہ کام نہیں آتے۔
- **ٹریفک:** ایک شخص کے لیے مہینے کے 500 GB عموماً کافی ہیں۔ اعلیٰ معیار کی ویڈیو ایک گھنٹے میں چند گیگا بائٹ لیتی ہے۔ کچھ بیچنے والے سرور کی آمد اور روانگی دونوں ملا کر گنتے ہیں: تب 1 TB میں سے آپ کے لیے آدھا بچتا ہے۔ معلوم کریں کہ حد کے بعد کیا ہوتا ہے: ایک رفتار کم کر دیتا ہے، دوسرا پیسے لیتا ہے۔ Amazon Lightsail پر ایک اضافی گیگا بائٹ $0.09 سے شروع ہوتا ہے، اور 100 GB سرور سے زیادہ مہنگے پڑتے ہیں۔
- **مدت:** گھنٹے کے حساب سے یا ایک مہینہ۔ ایک ساتھ پورے سال کی ادائیگی نہ کریں۔
- **SSH کلید:** ایپ سے سطر چسپاں کریں۔ بٹن **Create a key for the server** (سرور کے لیے کلید بنائیں) اسے بناتا ہے۔

آپ کو کنٹرول پینل، بیک اپ، لائسنس یا دوسرے پتے کی ضرورت نہیں۔

## کون سا ملک

- **جتنا قریب، اتنا تیز۔** پڑوسی ملک عموماً دوسرے براعظم سے بہتر ہوتا ہے۔
- **مطلوبہ ویب سائٹس وہاں کھلنی چاہئیں۔** اے آئی اور ویڈیو سروسز ہر ملک میں نہیں چلتیں۔
- **اپنا ملک چھپانا چاہتے ہیں؟** کسی دوسرے ملک میں سرور لیں۔
- **قوانین مختلف ہوتے ہیں۔** جانچیں کہ جہاں آپ رہتے ہیں اور جہاں سرور ہے، وہاں کیا جائز ہے۔ آپ کے سرور سے ہونے والے کام کے ذمہ دار آپ ہیں۔

کچھ ویب سائٹس، کبھی بینک بھی، ڈیٹا سینٹر کے پتے پہچان کر رد کر دیتی ہیں، بھلے سرور صرف آپ کا ہو۔ اس لیے پہلے ایک گھنٹے یا ایک مہینے کا سرور لیں اور اپنی ضرورت کی ویب سائٹس کھول کر دیکھیں۔

## ادائیگی کیسے کریں اور وہ کیا مانگتے ہیں

- زیادہ تر بیچنے والے کارڈ اور PayPal لیتے ہیں۔ سب کرپٹو کرنسی نہیں لیتے۔
- آپ کے بینک کا کارڈ بیرونِ ملک رد ہو سکتا ہے۔ تفصیلات لکھنے سے پہلے معلوم کریں: بیچنے والے کی سائٹ ادائیگی کے طریقے بتاتی ہے۔
- ورچوئل اور پری پیڈ کارڈ کبھی رد کر دیے جاتے ہیں۔
- نئے گاہک کو فون نمبر کی تصدیق یا دستاویز دکھانی پڑ سکتی ہے۔ اپنی اصل تفصیلات دیں: کسی اور کی یا گھڑی ہوئی تفصیلات والا آرڈر منسوخ ہو سکتا ہے۔
- آرڈر کرتے وقت VPN اور پراکسی بند کر دیں۔ کچھ بیچنے والے یہی کہتے ہیں۔

## سستے میں کیسے آزمائیں

1. گھنٹے کے حساب سے ادائیگی منتخب کریں۔ ایک شام کے لیے سرور چند سینٹ کا پڑتا ہے۔
2. اسے سیٹ اپ کریں اور مطلوبہ ویب سائٹس کھولیں۔
3. مناسب نہیں لگا؟ ہوسٹنگ کمپنی کی سائٹ پر سرور **Delete** (حذف) کریں۔ صرف بند کیا گیا سرور پھر بھی پیسے کاٹتا ہے۔

گھنٹے کے حساب سے ادائیگی نہیں ہے؟ پڑھیں کہ کیا وہ پیسے واپس کرتے ہیں، اور ایک مہینہ لیں۔

## سرور بیچنے والے

**ہمیں اس کے پیسے نہیں ملتے اور ہم کسی خاص کی سفارش نہیں کرتے۔** لنکس سادہ ہیں اور ان سے ہمیں کچھ نہیں ملتا۔ بیچنے والے انگریزی حروفِ تہجی کی ترتیب سے ہیں۔

اس جدول میں وہ معروف بیچنے والے ہیں جو جانچ کے دن ان سب شرائط پر پورا اترتے تھے:

- قیمت ان کے اپنے صفحے پر اکاؤنٹ کے بغیر دکھتی ہے؛
- ٹیکس سے پہلے زیادہ سے زیادہ $7 یا €7 ماہانہ کا ایک پلان ہے، جس میں 512 MB یا اس سے زیادہ میموری، Ubuntu یا Debian اور اپنا IPv4 ہو؛
- یہ سالانہ وعدے کے بغیر ایک مہینے کی قیمت ہے؛
- ان کی سائٹ ادائیگی کے طریقے بتاتی ہے۔

جدول میں نہ ہونے کا مطلب برا ہونا نہیں۔ ہم نے سائٹس پڑھیں اور ان بیچنے والوں سے کچھ نہیں خریدا۔

<!-- sellers: day -->

ہم نے 23 دسمبر 2026 کو بیچنے والوں کی سائٹس پر قیمتیں اور اصول پڑھے۔ تب سے وہ بدل سکتے ہیں: ادائیگی سے پہلے بیچنے والے کا صفحہ دیکھیں۔

<!-- /sellers: day -->

<!-- sellers: servers -->

| بیچنے والا | سب سے چھوٹا موزوں پلان | کہاں | ادائیگی کیسے | کیا مانگتے ہیں | کیسے آزمائیں |
| --- | --- | --- | --- | --- | --- |
| [Akamai Cloud (Linode)](https://www.akamai.com/cloud/pricing/cpu)، USA [2](https://techdocs.akamai.com/cloud-computing/docs/understanding-how-billing-works) [3](https://techdocs.akamai.com/cloud-computing/docs/manage-payment-methods) [4](https://techdocs.akamai.com/cloud-computing/docs/getting-started) [5](https://techdocs.akamai.com/cloud-computing/docs/how-to-choose-a-data-center) [6](https://techdocs.akamai.com/cloud-computing/docs/create-a-compute-instance) | Nanode 1 GB: 1 GB میموری، ٹریفک 1 TB۔ **$5** ماہانہ، $0.0075 فی گھنٹہ | USA، کینیڈا، یورپ کے 7 ملک، بھارت، انڈونیشیا، جاپان، سنگاپور، آسٹریلیا، برازیل | کارڈ، PayPal، Google Pay | فون نمبر: SMS پر کوڈ آتا ہے | گھنٹے کے حساب سے۔ اکاؤنٹ کی بچی ہوئی رقم درخواست پر واپس ہوتی ہے: پہلے 7 دن میں اکاؤنٹ بند کریں تو سب، بعد میں $5 کاٹ کر |
| [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/)، USA [2](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-frequently-asked-questions-faq-billing-and-account-management.html) [3](https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-creating.html) [4](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-regions-and-availability-zones-in-amazon-lightsail.html) [5](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-ssh-using-terminal.html) [6](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-firewall-and-port-mappings-in-amazon-lightsail.html) | Linux، 512 MB: 512 MB میموری، ٹریفک 1 TB، آمد و رفت ملا کر۔ **$5** ماہانہ، $0.0067 فی گھنٹہ۔ $3.50 والے پلان میں IPv4 نہیں اور وہ موزوں نہیں | USA، کینیڈا، یورپ کے 6 ملک، ایشیا اور آسٹریلیا میں 8 جگہیں، برازیل | زیادہ تر کریڈٹ کارڈ | کوڈ والا فون نمبر، پتہ، ادائیگی کا طریقہ | گھنٹے کے حساب سے۔ AWS نئے گاہکوں کو $200 تک کریڈٹ کا وعدہ کرتا ہے |
| [Contabo](https://contabo.com/en/vps/cloud-vps-10/)، جرمنی [2](https://contabo.com/blog/kb/103000269311-which-currencies-are-accepted-by-contabo/) [3](https://contabo.com/blog/kb/103000280031-can-i-cancel-or-revoke-my-new-contabo-product/) [4](https://help.contabo.com/en/support/solutions/articles/103000271271-how-do-i-connect-to-my-contabo-server-for-the-first-time-) | Cloud VPS Core 4: 8 GB میموری، ٹریفک کی مقررہ حد نہیں، “fair use”۔ **€6.40** ماہانہ۔ ایک مہینے کی ادائیگی پر ایک بار €2 اضافی؛ ٹیکس آپ کے ملک پر منحصر ہے | یورپ، امریکہ، ایشیا، آسٹریلیا | کارڈ، PayPal۔ یورو میں بینک ٹرانسفر اور Skrill بھی۔ کرپٹو کرنسی نہیں | ہمارے پڑھے ہوئے صفحات پر نہیں ملا | ذاتی صارف پہلے 14 دن میں دستبردار ہو سکتا ہے |
| [DigitalOcean](https://www.digitalocean.com/pricing/droplets)، USA [2](https://docs.digitalocean.com/platform/billing/manage-payment-methods/) [3](https://docs.digitalocean.com/support/can-i-have-a-refund/) [4](https://docs.digitalocean.com/platform/regional-availability/) [5](https://docs.digitalocean.com/products/droplets/how-to/connect-with-ssh/) | Basic Droplet 512 MiB: 512 MB میموری، ٹریفک 500 GB۔ **$4** ماہانہ، $0.00595 فی گھنٹہ | USA، کینیڈا، نیدرلینڈز، جرمنی، UK، بھارت، سنگاپور، آسٹریلیا | کارڈ، PayPal، Google Pay، Apple Pay، Alipay؛ اسٹیبل کوائنز سب کے لیے نہیں۔ ورچوئل یا پری پیڈ کارڈ نہیں | ادائیگی کا طریقہ۔ PayPal: $5 کی تصدیقی ادائیگی | سیکنڈ کے حساب سے۔ ریفنڈ نہیں |
| [Hetzner](https://www.hetzner.com/cloud/regular-performance/)، جرمنی [2](https://www.hetzner.com/cloud/) [3](https://docs.hetzner.com/accounts-panel/accounts/payment-faq/) [4](https://docs.hetzner.com/general/security-and-identify/fraud-prevention-faq/) [5](https://docs.hetzner.com/cloud/billing/faq/) [6](https://docs.hetzner.com/cloud/servers/getting-started/connecting-to-the-server/) [7](https://docs.hetzner.com/cloud/servers/faq/) | CPX02: 1 GB میموری، ٹریفک 20 TB، سنگاپور میں 500 GB۔ **€5.49** ماہانہ، €0.0088 فی گھنٹہ۔ IPv4 کے ساتھ، VAT کے بغیر، فن لینڈ میں۔ جرمنی میں €6.49، سنگاپور میں €7.99۔ اس دن Cost-Optimized لائن کے پلان “not available” دکھائے گئے تھے | جرمنی، فن لینڈ، سنگاپور؛ USA زیادہ مہنگا ہے | کارڈ، PayPal، SEPA debit، بینک ٹرانسفر۔ Apple Pay نہیں، کرپٹو کرنسی نہیں | پاسپورٹ یا شناختی کارڈ، یا اپنے کارڈ سے پیشگی ادائیگی مانگ سکتا ہے۔ VPN کے بغیر سائن اپ کرنے کا کہتا ہے | گھنٹے کے حساب سے |
| [IONOS](https://www.ionos.com/servers/vps-usa)، جرمنی [2](https://www.ionos.com/servers/vps) | VPS S+: 2 GB میموری، لامحدود ٹریفک۔ **$6** ماہانہ۔ USA کی سائٹ پر؛ ٹیکس شامل ہو سکتا ہے | USA، UK، جرمنی، اسپین | Visa، Mastercard، American Express، Discover، PayPal (USA کی سائٹ) | ہمارے پڑھے ہوئے صفحات پر نہیں ملا | 30 دن میں پیسے واپس۔ کبھی بھی منسوخ کر سکتے ہیں |
| [Kamatera](https://www.kamatera.com/pricing/)، USA اور اسرائیل [2](https://www.kamatera.com/faq/answer/which-payment-methods-do-you-accept/) [3](https://www.kamatera.com/faq/answer/do-you-accept-paypal/) [4](https://www.kamatera.com/faq/answer/how-many-ip-addresses-can-i-add-to-my-server/) [5](https://www.kamatera.com/tos/) | Basic 1 GB: 1 GB میموری، ٹریفک 5 TB۔ **$4** ماہانہ | USA، کینیڈا، یورپ کے 7 ملک، اسرائیل، ہانگ کانگ، جاپان، سنگاپور، آسٹریلیا | مالک کے نام والے کارڈ۔ کارڈ سے پہلی ادائیگی کے بعد PayPal | بینک کی جانچ والا کارڈ (3-D Secure)۔ اس کے بغیر $10 ڈپازٹ | ایک سرور کے لیے 30 دن مفت، 1 TB تک ٹریفک؛ کارڈ درکار ہے۔ اس سے پہلے سرور حذف کر دیں، ورنہ خود ادائیگی شروع ہو جاتی ہے۔ موجودہ مہینہ واپس نہیں ہوتا |
| [LunaNode](https://www.lunanode.com/pricing)، کینیڈا [2](https://www.lunanode.com/locations) [3](https://www.lunanode.com/terms) [4](https://dynamic.lunanode.com/info) [5](https://wiki.lunanode.com/index.php/Frequently_asked_questions) | m.1s: 1 GB میموری، ٹریفک 1 TB۔ **$3.50** ماہانہ، $0.00486 فی گھنٹہ | کینیڈا (ٹورنٹو) | کارڈ، PayPal، Bitcoin | VPN یا پراکسی کے بغیر سائن اپ کرنے کا کہتا ہے۔ اپنے لیے VPN کی اجازت ہے، عوامی کی نہیں | گھنٹے کے حساب سے، پیشگی ادائیگی۔ بچی رقم درخواست پر واپس ملتی ہے |
| [OVHcloud](https://www.ovhcloud.com/en-ie/vps/)، فرانس [2](https://us.ovhcloud.com/vps/) [3](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/manage-payment-methods) [4](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/ovh-orders) [5](https://docs.ovhcloud.com/en/guides/bare-metal-cloud/virtual-private-servers/starting-with-a-vps) [6](https://api.ovh.com/1.0/order/catalog/public/vps?ovhSubsidiary=IE) | VPS-1: 4 GB میموری، لامحدود ٹریفک، ایشیا میں 500 GB۔ **€4.49** ماہانہ۔ مہینہ وار ادائیگی پر، VAT کے بغیر، آئرلینڈ کے لیے۔ صفحے پر €3.81 کی قیمت 12 مہینوں کے وعدے پر ہے (لنک 6 عوامی قیمت کی فہرست ہے)۔ اس دن یہ پلان اسٹاک میں نہیں تھا | یورپ، USA، بھارت، سنگاپور، آسٹریلیا | کارڈ، PayPal | آرڈر کو دستی طور پر جانچ کر دستاویزات مانگ سکتا ہے | ذاتی صارف پہلے 14 دن میں دستبردار ہو سکتا ہے؛ استعمال شدہ دن کٹ جاتے ہیں |
| [Vultr](https://www.vultr.com/pricing/)، USA [2](https://api.vultr.com/v2/plans?type=vc2) [3](https://docs.vultr.com/support/platform/billing/what-payment-methods-do-you-accept) [4](https://docs.vultr.com/support/platform/billing/what-is-vultrs-refund-policy) [5](https://docs.vultr.com/platform/create-an-account) [6](https://docs.vultr.com/how-to-access-your-vultr-vps) | Cloud Compute 1 GB: 1 GB میموری، ٹریفک 1 TB۔ **$5** ماہانہ، $0.007 فی گھنٹہ۔ IPv4 کے ساتھ 512 MB کی قیمت $3.50 ہے، صرف نیویارک کے قریب۔ $2.50 والے پلان میں IPv4 نہیں۔ اعداد پلان کی عوامی فہرست (لنک 2) سے لیے گئے ہیں: قیمتوں والا صفحہ ہمارے لیے نہیں کھلا | چھ براعظموں میں 31 شہر | کارڈ، PayPal، Alipay، UnionPay، BitPay کے ذریعے کرپٹو کرنسی | ای میل پتہ اور ادائیگی کا طریقہ | گھنٹے کے حساب سے۔ ریفنڈ نہیں |
| [Webdock](https://webdock.io/en/pricing)، ڈنمارک [2](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/working-default-admin-sudo-user) [3](https://webdock.io/en/docs/webdock-control-panel/getting-started/managing-shell-users) [4](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/how-to-get-shell-access) | VPS Essential: 2 GB میموری، باہر جانے والا ٹریفک 1 TB۔ **€2.15** ماہانہ | ڈنمارک | کارڈ، PayPal | ہمارے پڑھے ہوئے صفحات پر نہیں ملا | ایک مہینہ سب سے چھوٹی مدت ہے۔ ریفنڈ نہیں |

<!-- /sellers: servers -->

نام کے ساتھ والے نمبر ان دوسرے صفحات کی طرف جاتے ہیں جہاں ہم نے یہ پڑھا۔

**صارف کا نام۔** ایپ یہ پوچھتی ہے۔ بیچنے والوں کی سائٹس کہتی ہیں:

<!-- sellers: logins -->

- Amazon Lightsail: `ubuntu` یا `admin` (Debian)
- Contabo: `root`
- DigitalOcean: `root`
- Hetzner: `root`۔ سائٹ کا کنسول پاس ورڈ مانگتا ہے: **Rescue → Reset Root Password** سے نیا ملتا ہے
- LunaNode: `ubuntu` یا `debian`
- OVHcloud: `ubuntu` یا `debian`
- Vultr: `root`
- Webdock: خالی سرور پر پینل (**Shell Users**) میں صارف خود بناتے ہیں: اسے کلید دیں اور **Passwordless Sudo** آن کریں۔ `admin` صرف ویب سرور والے امیجز پر ہوتا ہے، اور وہ موزوں نہیں

<!-- /sellers: logins -->

باقی سب کے لیے سرور کے بارے میں ملنے والی ای میل دیکھیں۔ عموماً یہ `root` ہوتا ہے۔

## برے بیچنے والے کی نشانیاں

- قیمت جدول کی باقی تمام قیمتوں سے کہیں کم ہے، یا “ایک بار کی ادائیگی میں عمر بھر” ہے۔
- سائٹ پر کمپنی کا نام، پتہ اور رقم واپسی کے اصول نہیں ہیں۔
- وہ صرف کرپٹو کرنسی یا کسی ذاتی شخص کو ٹرانسفر مانگتے ہیں۔
- وہ “مکمل گم نامی”، “سب کچھ جائز ہے” یا “کبھی بلاک نہیں ہوتا” کا وعدہ کرتے ہیں۔
- وہ خالی سرور کے بجائے تیار کلید یا “سیٹ اپ کیا ہوا VPN سرور” بیچتے ہیں: بیچنے والے کے پاس رسائی رہتی ہے۔
- وہ آپ کے ای میل کا پاس ورڈ یا آپ کی کلید کی فائل مانگتے ہیں۔ اصل ہوسٹنگ کمپنی کو صرف وہ سطر چاہیے جو `ssh-ed25519` سے شروع ہوتی ہے۔

## خریدنے کے بعد: تین مراحل

1. **خریدیں۔** ایپ میں **All ways and settings → A safe VPN of your own** (تمام طریقے اور ترتیبات → آپ کا اپنا محفوظ VPN) کھولیں اور **Create a key for the server** (سرور کے لیے کلید بنائیں) دبائیں۔ سطر کو آرڈر کے “SSH key” خانے میں کاپی کریں۔ سرور پہلے سے موجود ہے یا ایسا خانہ نہیں ہے؟ کمانڈ کاپی کر کے ہوسٹنگ سائٹ پر سرور کے کنسول میں چسپاں کریں۔
2. **پتہ چسپاں کریں۔** یہ `203.0.113.5` جیسا دکھتا ہے اور ہوسٹنگ پینل یا ای میل میں ہوتا ہے۔ صارف کا نام جانچیں۔
3. **سیٹ اپ کریں۔** ایپ دکھاتی ہے کہ سرور پر کیا بدلے گا اور سرور کا فنگرپرنٹ دکھاتی ہے۔ فنگرپرنٹ کو ہوسٹنگ سائٹ والے فنگرپرنٹ سے ملائیں۔ وہاں نہیں ہے؟ اس کے ساتھ ایک کمانڈ ہے جو اسے سرور کے کنسول میں دکھاتی ہے۔ ایک جیسا ہے؟ **Set up the server** (سرور سیٹ اپ کریں) دبائیں، پھر **Connect** (کنیکٹ کریں)۔

فون: سیٹ اپ کے بعد **Show the code to a phone** (فون کو کوڈ دکھائیں) دبائیں اور کیمرہ اس کی طرف کریں۔ مزید: [Android](phone-android.ur.md)، [iPhone](phone-iphone.ur.md)۔

## کام نہ کرے تو

- **“The server did not let the app in.” (“سرور نے ایپ کو اندر نہیں آنے دیا۔”)** صارف کا نام اور کلید جانچیں۔ دوبارہ **Create a key for the server** (سرور کے لیے کلید بنائیں) دبائیں: یہ وہی کلید ہے۔ کمانڈ کو سرور کے کنسول میں چسپاں کریں۔ ایپ میں نام وہی ہونا چاہیے جس سے آپ کنسول میں لاگ اِن ہوئے۔
- **کنسول پاس ورڈ مانگتا ہے۔** یہ ہوسٹنگ پینل یا سرور کی ای میل میں ہوتا ہے، اور اکثر آپ اسے وہیں ری سیٹ کر سکتے ہیں۔ کنسول متن چسپاں نہیں کرتا؟ کمانڈ ہاتھ سے لکھیں۔
- **“The server is set up, but it does not answer from here.” (“سرور سیٹ اپ ہو گیا، مگر یہاں سے جواب نہیں دیتا۔”)** ہوسٹنگ سائٹ کا اپنا فائر وال ہے۔ وہاں ایپ کے بتائے ہوئے پورٹس کھولیں۔ Amazon Lightsail شروع میں Ubuntu اور Debian کے لیے صرف 22 اور 80 کھولتا ہے۔
- **“This server does not fit” (“یہ سرور موزوں نہیں”)** یا **“Another program on the server already holds a port.” (“سرور پر کوئی دوسرا پروگرام پہلے سے ایک پورٹ روکے ہوئے ہے۔”)** ہوسٹنگ پینل میں اس پر دوبارہ سادہ Ubuntu یا Debian انسٹال کریں۔ سرور پر موجود ہر چیز مٹ جائے گی۔
- **آپ کی ضرورت کی کوئی ویب سائٹ رد کر دیتی ہے۔** کوئی دوسرا ملک یا دوسرا بیچنے والا آزمائیں۔ اے آئی سروسز کے لیے [اپنی الگ جانچ](ai-services.ur.md) ہے۔
- **اب آپ کو اس کی ضرورت نہیں۔** ہوسٹنگ سائٹ پر سرور حذف کریں، ورنہ پیسے کٹتے رہیں گے۔

دوسرے سوالات: [اپنا سرور سیٹ اپ کریں](own-server.ur.md)۔

## اسے محفوظ رکھنے کے لیے

- **مہینے میں ایک بار سسٹم اپ ڈیٹ کریں۔** ایپ یہ نہیں کرتی۔ سرور کے کنسول میں `sudo -i`، پھر `apt update && apt upgrade` لکھیں، اور ہوسٹنگ پینل میں سرور دوبارہ شروع کریں۔
- **ہوسٹنگ کمپنی کا اپنا اکاؤنٹ محفوظ رکھیں۔** جو اس میں داخل ہو گیا، سرور اسی کا ہے۔ ایسا پاس ورڈ رکھیں جو کہیں اور استعمال نہ ہو اور دو مرحلوں والا لاگ اِن آن کریں۔
- **کسی کو کلید کی فائل یا سرور کا پاس ورڈ نہ دیں۔** کسی دوست کے لیے ایپ کا کوڈ یا لنک کافی ہے۔ آپ کے سرور سے دوست جو کرے گا، اس کا جواب آپ سے مانگا جائے گا۔

## اگر آپ کو VPN نہیں بلکہ پراکسی چاہیے

پراکسی ایک پروگرام یا ایک براؤزر پروفائل کا پتہ بدلتا ہے۔ یہ کمپیوٹر کی ہر چیز کو انکرپٹ نہیں کرتا۔ بیچنے والا دیکھتا ہے کہ آپ اس سے کون سی ویب سائٹس کھولتے ہیں۔ لاگ اِن اور پاس ورڈ والے پراکسی خریدیں: ان کے بغیر کوئی بھی شخص پتہ جان کر اسے استعمال کر سکتا ہے۔

| قسم | یہ کیا ہے | کس کام کے لیے | مناسب قیمت |
| --- | --- | --- | --- |
| ڈیٹا سینٹر | سرور کا پتہ | تیز اور سستا: قیمتوں کی جانچ، اسکرپٹس، سخت تحفظ کے بغیر ویب سائٹس | اپنے الگ پتے کے لیے تقریباً $0.5–2.5 ماہانہ؛ سو مشترکہ تقریباً $3 |
| گھریلو (residential) | گھریلو کنکشن کا پتہ | وہ ویب سائٹس جو ڈیٹا سینٹرز کو رد کرتی ہیں | تقریباً $1–8 فی گیگا بائٹ |
| موبائل | موبائل نیٹ ورک کا پتہ | سب سے سخت ویب سائٹس؛ باقی کے لیے عموماً ضیاع | $2 فی گیگا بائٹ سے یا ایک پتے کے لیے تقریباً $10 روزانہ |

مشترکہ پراکسی سستے ہوتے ہیں، مگر ممکن ہے کسی ویب سائٹ نے دوسرے لوگوں کی وجہ سے انہیں بند کر دیا ہو۔ گھریلو پراکسی گیگا بائٹ کے حساب سے گنے جاتے ہیں: ان سے ویڈیو مہنگی پڑتی ہے۔ بیچنے والے سے پوچھیں کہ گھریلو پتے کہاں سے آتے ہیں اور کیا ان کے مالکوں نے اجازت دی ہے۔

### پراکسی بیچنے والے

انتخاب وہی ہے: ان کے اپنے صفحے پر اکاؤنٹ کے بغیر قیمت، کال یا معاہدے کے بغیر چھوٹا پہلا آرڈر، سائٹ پر ادائیگی کے طریقے۔ وہ بیچنے والے جن کی سائٹ کہتی ہے کہ وہ صرف کمپنیوں کو بیچتے ہیں، یہاں نہیں ہیں۔ **ہمیں اس کے پیسے نہیں ملتے اور ہم کسی خاص کی سفارش نہیں کرتے۔**

<!-- sellers: proxies -->

| بیچنے والا | ڈیٹا سینٹر | گھریلو | موبائل | ادائیگی کیسے | کیا مانگتے ہیں | کیسے آزمائیں |
| --- | --- | --- | --- | --- | --- | --- |
| [DataImpulse](https://dataimpulse.com/) [2](https://dataimpulse.com/residential-proxies/) [3](https://docs.dataimpulse.com/billing/payment-methods) | $0.50 فی GB | $1 فی GB | $2 فی GB | کارڈ، Google Pay، Apple Pay، Alipay؛ شناخت کی جانچ کے بعد کرپٹو کرنسی | کرپٹو کرنسی سے ادائیگی پر دستاویز | پہلا آرڈر $5، اگلا ہر آرڈر $50 سے۔ بیچنے والا پہلے آرڈر پر 7 دن میں ریفنڈ کا وعدہ کرتا ہے؛ کرپٹو کرنسی واپس نہیں ہوتی |
| [Decodo](https://decodo.com/proxies/residential-proxies/pricing) [2](https://decodo.com/proxies/datacenter-proxies/pricing) [3](https://decodo.com/proxies/mobile/pricing) | 100 مشترکہ $3.50 ماہانہ | $4 فی GB | $8 فی GB؛ اس دن رعایت کے ساتھ $4 | کارڈ، PayPal، Google Pay، Apple Pay، Alipay، کرپٹو کرنسی (ہر قسم کے لیے نہیں) | ہمارے پڑھے ہوئے صفحات پر نہیں ملا | 3 دن اور 100 MB مفت، مگر پھر پلان خود شروع ہو جاتا ہے۔ اگر 20% یا کم استعمال ہو تو 14 دن میں ریفنڈ |
| [IPRoyal](https://iproyal.com/pricing/residential-proxies/) [2](https://iproyal.com/pricing/datacenter-proxies/) [3](https://iproyal.com/pricing/mobile-proxies/) [4](https://help.iproyal.com/en/articles/7222680-what-payment-methods-do-you-offer) [5](https://help.iproyal.com/en/articles/7215815-what-is-your-refund-policy-for-residential-proxies) | 30 دن کے لیے 5 اپنے پتے: $9 | $7.35 فی GB | ایک پتے کے لیے $10.11 روزانہ یا 30 دن کے $130 | کارڈ، PayPal، Google Pay، Apple Pay، Alipay، کرپٹو کرنسی | PayPal پر: شناخت کا ثبوت | گھریلو: اگر کام نہ کریں اور 100 MB یا کم استعمال ہو تو 24 گھنٹے میں ریفنڈ۔ کرپٹو کرنسی واپس نہیں ہوتی |
| [Oxylabs](https://oxylabs.io/pricing/residential-proxy-pool) [2](https://oxylabs.io/pricing/datacenter-proxies) [3](https://oxylabs.io/products/residential-proxy-pool) [4](https://developers.oxylabs.io/help-center/billing-and-payments/what-forms-of-payment-do-you-accept) [5](https://oxylabs.io/products/mobile-proxies/pricing) [6](https://oxylabs.io/kyc-and-safety) | ایک پتے کا $1 ماہانہ | $5 فی GB | $7.50 فی GB | کارڈ، PayPal، Google Pay، Apple Pay۔ کرپٹو کرنسی نہیں | سب کو فارم بھرنا ہوتا ہے: کمپنی کا نام، رابطے، کس لیے۔ بیچنے والا لکھتا ہے کہ وہ کم از کم ایک چوتھائی رد کر دیتا ہے | سب سے چھوٹا پلان $15 ماہانہ، ریفنڈ نہیں۔ مفت ٹرائل صرف درخواست پر |
| [Proxy-Seller](https://proxy-seller.com/) [2](https://proxy-seller.com/price/) [3](https://proxy-seller.com/return/) | ایک پتے کا $0.49 سے؛ آرڈر بتاتا ہے کتنی مدت کے لیے | $3.50 فی GB | ایک پتے کا $10 سے؛ آرڈر بتاتا ہے کتنی مدت کے لیے | کارڈ، PayPal، کرپٹو کرنسی | ہمارے پڑھے ہوئے صفحات پر نہیں ملا | کام نہ کرے تو 24 گھنٹے میں ریفنڈ یا دوسرا پراکسی |
| [Rayobyte](https://rayobyte.com/pricing/) [2](https://portal.rayobyte.com/en/support/solutions/articles/64000256657-what-payment-methods-do-you-accept-) [3](https://portal.rayobyte.com/en/support/solutions/articles/64000256660-does-rayobyte-process-refunds-) | USA میں ایک پتے کا $2.50 ماہانہ، 5 پتوں سے | $3.50 فی GB | $250 ماہانہ سے | کارڈ، PayPal۔ کرپٹو کرنسی نہیں | ہمارے پڑھے ہوئے صفحات پر نہیں ملا | کارڈ کے بغیر مفت ٹرائل۔ ڈیٹا سینٹر: 2 دن میں ریفنڈ |
| [Webshare](https://www.webshare.io/pricing) | 100 مشترکہ $2.99 ماہانہ | $3.50 فی GB | نہیں ملا | کارڈ؛ فون پر Google Pay اور Apple Pay | ہمارے پڑھے ہوئے صفحات پر نہیں ملا | کارڈ کے بغیر 10 مشترکہ اور 1 GB ماہانہ مفت۔ کم ٹریفک پر 2 دن میں ریفنڈ |

<!-- /sellers: proxies -->

ہم نے اندازہ نہیں لگایا: “نہیں ملا” کا مطلب ہے کہ ہمارے پڑھے ہوئے صفحات پر ایسی کوئی قیمت نہیں ہے۔ ٹیکس شامل ہو سکتا ہے۔

### بڑے آرڈر سے پہلے جانچیں

1. سب سے چھوٹی چیز خریدیں: ایک پتہ، ایک گیگا بائٹ یا ایک دن۔
2. کمپیوٹر پر **I have my own proxy** (میرے پاس اپنا پراکسی ہے) دبائیں، Android پر **مزید → میرا اپنا سرور یا پراکسی** کھولیں۔ بیچنے والے کی سطر چسپاں کریں اور **Check and connect** / **جانچیں اور کنیکٹ کریں** دبائیں۔
3. [رفتار اور صفائی](../vpn/speed-and-cleanliness.md) والے صفحے پر ملک، رفتار اور وہ فہرستیں دیکھیں جو پتے کا نام لیتی ہیں۔
4. مطلوبہ ویب سائٹ کھولیں۔ ایک دو دن چلتا ہے؟ پھر زیادہ خریدیں۔

کام نہ کرے؟ فوراً بیچنے والے کو لکھیں: اکثر ریفنڈ کے لیے صرف ایک یا دو دن ملتے ہیں۔

کچھ کام نہیں کر رہا؟ کسی مصنوعی ذہانت سے پوچھیں یا پروجیکٹ کو [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر لکھیں۔
