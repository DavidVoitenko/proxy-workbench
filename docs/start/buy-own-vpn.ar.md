---
layout: guide
lang: ar
title: "VPN آمن خاص بك: ماذا تشتري ومن أين"
description: "أي خادم تختار، وكم يكلّف، وكيف تدفع، وماذا تضغط بعد ذلك. أسعار البائعين مع التاريخ والروابط."
entrance: expert
order: 29
---

# VPN آمن خاص بك: ماذا تشتري ومن أين

[English](buy-own-vpn.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **تحتاج إلى إصدار أحدث من 3.3.3.** يظهر رقم الإصدار أسفل صفحة التطبيق. إذا لم توجد في [قائمة الإصدارات](https://github.com/DavidVoitenko/proxy-workbench/releases) نسخة أحدث، فهذه الأزرار غير موجودة في التطبيق بعد.
<!-- {% endcomment %} -->

تستأجر خادمًا صغيرًا، ويحوّله Proxy Workbench إلى VPN لك وحدك. تبلغ تكلفة الإيجار نحو 2 إلى 7 دولارات أو يورو شهريًا، أما التطبيق نفسه فمجاني. لا تحتاج إلى استخدام الطرفية على كمبيوترك. قد تحتاج فقط إلى لصق أمر أو أمرين جاهزين في وحدة تحكم الخادم على موقع الاستضافة.

البرنامج على الكمبيوتر غير متاح باللغة العربية بعد، ويعرض الإنجليزية. لذلك ترد أسماء أزراره هنا بالإنجليزية، ومعناها بين قوسين.

**الزر الذي تحتاج إليه: A safe VPN of your own** (VPN آمن خاص بك). يوجد في صفحة **Tools** (الأدوات) وفي **Internet** (الإنترنت) **← All ways and settings** (كل الطرق والإعدادات).

## هل تحتاج إليه

| | خوادم مجانية | خادمك الخاص | VPN مدفوع جاهز |
| --- | --- | --- | --- |
| السعر | 0 | نحو 2 إلى 7 دولارات أو يورو شهريًا | حسب البائع |
| الإعداد | زر واحد | طلب لدى شركة استضافة وثلاث خطوات في التطبيق | عادةً تطبيقهم وحساب |
| من يرى المواقع التي تفتحها | صاحب الخادم، شخص غريب | يمكن لشركة الاستضافة رؤية العناوين التي يتصل بها الخادم | الشركة؛ وتعرف ما تسجّله من كلامها فقط |
| من يستخدم العنوان غيرك | أي شخص | أنت فقط ومن أعطيته مفتاحًا | مشتركو الشركة الآخرون |
| عدد البلدان | كثير، لكن ليس دائمًا | بلد واحد لكل خادم | عادةً كثير |
| ما الذي قد يحدث | يختفي الخادم في أي يوم | قد يُحظر العنوان وتحتاج إلى عنوان جديد | تتعرف المواقع على العنوان المشترك وترفضه |

لست متأكدًا بعد؟ ابدأ بالزر المجاني **Connect** (اتصال). الخوادم المجانية ليست مناسبة لكلمات المرور أو المصرف أو العمل: لهذه الأمور تحتاج إلى خادمك الخاص أو شركة تثق بها.

خادمك الخاص لا يجعلك مخفيًا تمامًا. فشركة الاستضافة تعرف من يدفع، والموقع الذي تسجّل الدخول إليه يعرف هويتك. كما أن العنوان يبقى نفسه ولك وحدك، لذا تستطيع المواقع التعرّف عليك من خلاله.

## ماذا تشتري

يُسمّى VPS أو «خادمًا افتراضيًا». عند الطلب اختر:

- **الذاكرة:** 1 غيغابايت كافية، و512 ميغابايت تكفي أيضًا. لا حاجة لدفع المزيد.
- **النظام:** Ubuntu أو Debian نظيف. لا تختر صورة فيها برامج جاهزة (WordPress أو LEMP أو Plesk): لأن خادم الويب فيها يشغل المنفذ الذي يحتاجه VPN. في Amazon Lightsail يكون الخيار ضمن تبويب **OS Only**.
- **العنوان:** عنوان IPv4 خاص به. قد تأتي أرخص الخطط مع IPv6 فقط، وهي لا تناسبك.
- **البيانات (Traffic):** تكفي 500 غيغابايت شهريًا عادةً لشخص واحد. يستهلك الفيديو عالي الدقة بضع غيغابايتات في الساعة. يحسب بعض البائعين الوارد والصادر معًا: وعندها يبقى لك نصف تيرابايت من خطة 1 تيرابايت. تحقق مما يحدث عند تجاوز الحد: بعضهم يبطئ السرعة وبعضهم يفرض رسومًا. في Amazon Lightsail يكلّف كل غيغابايت إضافي بدءًا من $0.09، وقد تكلّف 100 غيغابايت أكثر من الخادم نفسه.
- **المدة:** بالساعة أو لشهر واحد. لا تدفع سنة كاملة دفعة واحدة.
- **مفتاح SSH:** الصق السطر من التطبيق. ينشئه زر **Create a key for the server** (إنشاء مفتاح للخادم).

لا تحتاج إلى لوحات تحكم أو نسخ احتياطية أو تراخيص أو عنوان ثانٍ.

## أي بلد تختار

- **كلما كان أقرب كان أسرع.** غالبًا يكون بلد مجاور أفضل من قارة أخرى.
- **يجب أن تفتح فيه المواقع التي تحتاج إليها.** خدمات الذكاء الاصطناعي والفيديو لا تعمل في كل البلدان.
- **هل تريد إخفاء بلدك؟** اختر خادمًا في بلد آخر.
- **القوانين تختلف.** تحقق مما هو مسموح به حيث تعيش وحيث يوجد الخادم. أنت مسؤول عما يتم عبر خادمك.

تتعرف بعض المواقع، وأحيانًا المصارف أيضًا، على عناوين مراكز البيانات وترفضها حتى لو كان الخادم لك وحدك. لذلك استأجر الخادم لساعة أو شهر أولًا وجرّب المواقع التي تحتاج إليها.

## كيف تدفع وماذا يطلبون

- يقبل معظم البائعين البطاقات وPayPal. وليس كلهم يقبلون العملات الرقمية.
- قد تُرفض بطاقة مصرفك في الخارج. تحقق قبل إدخال بياناتك: يذكر موقع البائع طرق الدفع.
- تُرفض البطاقات الافتراضية ومسبقة الدفع أحيانًا.
- قد يُطلب من العميل الجديد تأكيد رقم الهاتف أو إظهار وثيقة هوية. أدخل بياناتك الحقيقية: قد يُلغى أي طلب ببيانات وهمية أو تخص غيرك.
- أوقف VPN والبروكسي أثناء الطلب. بعض البائعين يشترطون ذلك.

## كيف تجرّب بتكلفة قليلة

1. اختر الدفع بالساعة. يكلّف خادم لأمسية واحدة بضعة سنتات.
2. اضبطه وافتح المواقع التي تحتاج إليها.
3. لم يناسبك؟ **احذف** الخادم من موقع شركة الاستضافة. الخادم المطفأ فقط يظل يكلّفك مالًا.

لا يوجد دفع بالساعة؟ اقرأ شروط استرداد الأموال واشترك لشهر واحد فقط.

## بائعو الخوادم

**لا نحصل على أي مال مقابل هذا ولا نوصي بأحد بعينه.** الروابط عادية ولا تعود علينا بأي فائدة. البائعون مرتّبون أبجديًا.

يضم الجدول بائعين معروفين استوفوا جميع الشروط التالية يوم الفحص:

- السعر ظاهر على صفحتهم الرسمية ويمكن رؤيته دون حساب؛
- توجد خطة بسعر لا يتجاوز 7 دولارات أو 7 يورو شهريًا قبل الضريبة، مع ذاكرة 512 ميغابايت على الأقل، ونظام Ubuntu أو Debian، وعنوان IPv4 خاص بها؛
- هذا هو سعر الشهر الواحد دون التزام سنوي؛
- يذكر موقعهم طرق الدفع المتاحة.

عدم وجود بائع في الجدول لا يعني أنه سيئ. نحن قرأنا المواقع فقط ولم نشترِ شيئًا من هؤلاء البائعين.

<!-- sellers: day -->

قرأنا الأسعار والقواعد على مواقع البائعين في 23 ديسمبر 2026. ربما تغيّرت منذ ذلك الحين: راجع صفحة البائع قبل أن تدفع.

<!-- /sellers: day -->

<!-- sellers: servers -->

| البائع | أصغر خطة مناسبة | المواقع | طرق الدفع | ماذا يطلبون | كيف تجرّب |
| --- | --- | --- | --- | --- | --- |
| [Akamai Cloud (Linode)](https://www.akamai.com/cloud/pricing/cpu)، الولايات المتحدة [2](https://techdocs.akamai.com/cloud-computing/docs/understanding-how-billing-works) [3](https://techdocs.akamai.com/cloud-computing/docs/manage-payment-methods) [4](https://techdocs.akamai.com/cloud-computing/docs/getting-started) [5](https://techdocs.akamai.com/cloud-computing/docs/how-to-choose-a-data-center) [6](https://techdocs.akamai.com/cloud-computing/docs/create-a-compute-instance) | Nanode 1 GB: ذاكرة 1 GB، بيانات 1 TB. **$5** شهريًا، $0.0075 بالساعة | الولايات المتحدة، كندا، 7 دول أوروبية، الهند، إندونيسيا، اليابان، سنغافورة، أستراليا، البرازيل | البطاقات، PayPal، Google Pay | رقم هاتف: يصل رمز عبر SMS | بالساعة. يُعاد الرصيد المتبقي عند الطلب: كاملًا إذا أغلقت الحساب خلال أول 7 أيام، وبعد ذلك يُخصم $5 |
| [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/)، الولايات المتحدة [2](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-frequently-asked-questions-faq-billing-and-account-management.html) [3](https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-creating.html) [4](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-regions-and-availability-zones-in-amazon-lightsail.html) [5](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-ssh-using-terminal.html) [6](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-firewall-and-port-mappings-in-amazon-lightsail.html) | Linux, 512 MB: ذاكرة 512 MB، بيانات 1 TB واردًا وصادرًا معًا. **$5** شهريًا، $0.0067 بالساعة. خطة $3.50 بلا IPv4 ولا تناسب | الولايات المتحدة، كندا، 6 دول أوروبية، 8 مواقع في آسيا وأستراليا، البرازيل | معظم بطاقات الائتمان | رقم هاتف مع رمز، عنوان، طريقة دفع | بالساعة. تمنح AWS العملاء الجدد رصيدًا يصل إلى $200 |
| [Contabo](https://contabo.com/en/vps/cloud-vps-10/)، ألمانيا [2](https://contabo.com/blog/kb/103000269311-which-currencies-are-accepted-by-contabo/) [3](https://contabo.com/blog/kb/103000280031-can-i-cancel-or-revoke-my-new-contabo-product/) [4](https://help.contabo.com/en/support/solutions/articles/103000271271-how-do-i-connect-to-my-contabo-server-for-the-first-time-) | Cloud VPS Core 4: ذاكرة 8 GB، بيانات بلا حد ثابت وفق «الاستخدام العادل». **€6.40** شهريًا. يُضاف €2 مرة واحدة عند الدفع لشهر واحد؛ وتعتمد الضريبة على بلدك | أوروبا، أمريكا، آسيا، أستراليا | البطاقات، PayPal. باليورو أيضًا تحويل بنكي وSkrill. لا توجد عملات رقمية | لم يُذكر في الصفحات التي قرأناها | يحق للأفراد التراجع خلال أول 14 يومًا |
| [DigitalOcean](https://www.digitalocean.com/pricing/droplets)، الولايات المتحدة [2](https://docs.digitalocean.com/platform/billing/manage-payment-methods/) [3](https://docs.digitalocean.com/support/can-i-have-a-refund/) [4](https://docs.digitalocean.com/platform/regional-availability/) [5](https://docs.digitalocean.com/products/droplets/how-to/connect-with-ssh/) | Basic Droplet 512 MiB: ذاكرة 512 MB، بيانات 500 GB. **$4** شهريًا، $0.00595 بالساعة | الولايات المتحدة، كندا، هولندا، ألمانيا، المملكة المتحدة، الهند، سنغافورة، أستراليا | البطاقات، PayPal، Google Pay، Apple Pay، Alipay؛ العملات المستقرة ليست للجميع. لا يقبل البطاقات الافتراضية أو مسبقة الدفع | طريقة دفع. مع PayPal: دفعة تحقق بقيمة $5 | بالثانية. لا يوجد استرداد |
| [Hetzner](https://www.hetzner.com/cloud/regular-performance/)، ألمانيا [2](https://www.hetzner.com/cloud/) [3](https://docs.hetzner.com/accounts-panel/accounts/payment-faq/) [4](https://docs.hetzner.com/general/security-and-identify/fraud-prevention-faq/) [5](https://docs.hetzner.com/cloud/billing/faq/) [6](https://docs.hetzner.com/cloud/servers/getting-started/connecting-to-the-server/) [7](https://docs.hetzner.com/cloud/servers/faq/) | CPX02: ذاكرة 1 GB، بيانات 20 TB، وفي سنغافورة 500 GB. **€5.49** شهريًا، €0.0088 بالساعة. مع IPv4، دون ضريبة القيمة المضافة، في فنلندا. في ألمانيا €6.49، وفي سنغافورة €7.99. كانت خطط Cost-Optimized موسومة بعبارة «غير متاحة» في ذلك اليوم | ألمانيا، فنلندا، سنغافورة؛ الولايات المتحدة أغلى | البطاقات، PayPal، خصم SEPA، تحويل بنكي. لا يوجد Apple Pay ولا عملات رقمية | قد يطلب جواز سفر أو بطاقة هوية، أو دفعة مسبقة ببطاقتك الخاصة. يطلب التسجيل دون VPN | بالساعة |
| [IONOS](https://www.ionos.com/servers/vps-usa)، ألمانيا [2](https://www.ionos.com/servers/vps) | VPS S+: ذاكرة 2 GB، بيانات بلا حد. **$6** شهريًا. في الموقع الأمريكي؛ وقد تُضاف ضريبة | الولايات المتحدة، المملكة المتحدة، ألمانيا، إسبانيا | Visa، Mastercard، American Express، Discover، PayPal (الموقع الأمريكي) | لم يُذكر في الصفحات التي قرأناها | استرداد الأموال خلال 30 يومًا. يمكنك الإلغاء في أي وقت |
| [Kamatera](https://www.kamatera.com/pricing/)، الولايات المتحدة وإسرائيل [2](https://www.kamatera.com/faq/answer/which-payment-methods-do-you-accept/) [3](https://www.kamatera.com/faq/answer/do-you-accept-paypal/) [4](https://www.kamatera.com/faq/answer/how-many-ip-addresses-can-i-add-to-my-server/) [5](https://www.kamatera.com/tos/) | Basic 1 GB: ذاكرة 1 GB، بيانات 5 TB. **$4** شهريًا | الولايات المتحدة، كندا، 7 دول أوروبية، إسرائيل، هونغ كونغ، اليابان، سنغافورة، أستراليا | بطاقات باسم صاحب الحساب. PayPal بعد أول دفعة بالبطاقة | بطاقة بتحقق بنكي (3-D Secure). بدونه يُطلب تأمين بقيمة $10 | 30 يومًا مجانًا لخادم واحد وحتى 1 TB بيانات؛ تتطلب بطاقة. احذف الخادم قبل انتهاء المدة وإلا يبدأ الدفع تلقائيًا. الشهر الجاري غير قابل للاسترداد |
| [LunaNode](https://www.lunanode.com/pricing)، كندا [2](https://www.lunanode.com/locations) [3](https://www.lunanode.com/terms) [4](https://dynamic.lunanode.com/info) [5](https://wiki.lunanode.com/index.php/Frequently_asked_questions) | m.1s: ذاكرة 1 GB، بيانات 1 TB. **$3.50** شهريًا، $0.00486 بالساعة | كندا (تورونتو) | البطاقات، PayPal، Bitcoin | يطلب التسجيل دون VPN أو بروكسي. يُسمح بـ VPN خاص بك، ولا يُسمح بالعام | بالساعة، يُدفع مسبقًا. يُعاد المتبقي عند الطلب |
| [OVHcloud](https://www.ovhcloud.com/en-ie/vps/)، فرنسا [2](https://us.ovhcloud.com/vps/) [3](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/manage-payment-methods) [4](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/ovh-orders) [5](https://docs.ovhcloud.com/en/guides/bare-metal-cloud/virtual-private-servers/starting-with-a-vps) [6](https://api.ovh.com/1.0/order/catalog/public/vps?ovhSubsidiary=IE) | VPS-1: ذاكرة 4 GB، بيانات بلا حد، وفي آسيا 500 GB. **€4.49** شهريًا. عند الدفع شهريًا دون ضريبة القيمة المضافة لأيرلندا. سعر €3.81 في الصفحة لمن يلتزم بـ 12 شهرًا (الرابط 6 هو قائمة الأسعار العامة). في ذلك اليوم كانت الخطة غير متوفرة | أوروبا، الولايات المتحدة، الهند، سنغافورة، أستراليا | البطاقات، PayPal | قد يفحص الطلب يدويًا ويطلب وثائق | يحق للأفراد التراجع خلال أول 14 يومًا؛ وتُخصم الأيام المستخدمة |
| [Vultr](https://www.vultr.com/pricing/)، الولايات المتحدة [2](https://api.vultr.com/v2/plans?type=vc2) [3](https://docs.vultr.com/support/platform/billing/what-payment-methods-do-you-accept) [4](https://docs.vultr.com/support/platform/billing/what-is-vultrs-refund-policy) [5](https://docs.vultr.com/platform/create-an-account) [6](https://docs.vultr.com/how-to-access-your-vultr-vps) | Cloud Compute 1 GB: ذاكرة 1 GB، بيانات 1 TB. **$5** شهريًا، $0.007 بالساعة. خطة 512 MB مع IPv4 سعرها $3.50، قرب نيويورك فقط. خطة $2.50 بلا IPv4. الأرقام من قائمة الخطط العامة (الرابط 2): لم تفتح صفحة الأسعار لدينا | 31 مدينة في ست قارات | البطاقات، PayPal، Alipay، UnionPay، العملات الرقمية عبر BitPay | بريد إلكتروني وطريقة دفع | بالساعة. لا يوجد استرداد |
| [Webdock](https://webdock.io/en/pricing)، الدنمارك [2](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/working-default-admin-sudo-user) [3](https://webdock.io/en/docs/webdock-control-panel/getting-started/managing-shell-users) [4](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/how-to-get-shell-access) | VPS Essential: ذاكرة 2 GB، بيانات صادرة 1 TB. **€2.15** شهريًا | الدنمارك | البطاقات، PayPal | لم يُذكر في الصفحات التي قرأناها | أقل مدة شهر واحد. لا يوجد استرداد |

<!-- /sellers: servers -->

تشير الأرقام بجانب الاسم إلى الصفحات الأخرى التي قرأنا فيها هذه المعلومات.

**اسم المستخدم.** يطلبه التطبيق. وتقول مواقع البائعين:

<!-- sellers: logins -->

- Amazon Lightsail: `ubuntu` أو `admin` (Debian)
- Contabo: `root`
- DigitalOcean: `root`
- Hetzner: `root`. تطلب وحدة التحكم في الموقع كلمة مرور: يعطيك **Rescue → Reset Root Password** كلمة جديدة
- LunaNode: `ubuntu` أو `debian`
- OVHcloud: `ubuntu` أو `debian`
- Vultr: `root`
- Webdock: على خادم فارغ تنشئ المستخدم بنفسك في اللوحة (**Shell Users**): أعطه المفتاح وشغّل **Passwordless Sudo**. اسم `admin` موجود فقط على الصور التي فيها خادم ويب، وتلك لا تناسب

<!-- /sellers: logins -->

أما البقية فابحث في رسالة الخادم الإلكترونية. غالبًا يكون `root`.

## علامات البائع السيئ

- السعر أقل بكثير من كل البائعين في الجدول، أو يَعِد بخدمة «مدى الحياة بدفعة واحدة».
- لا يوجد في الموقع اسم شركة ولا عنوان ولا سياسة استرداد.
- يطلبون الدفع بالعملات الرقمية فقط أو تحويلًا إلى شخص خاص.
- يَعِدون بـ «إخفاء كامل للهوية» أو «كل شيء مسموح» أو «لا يُحظر أبدًا».
- يبيعون مفتاحًا جاهزًا أو «خادم VPN مضبوطًا مسبقًا» بدل خادم فارغ: يبقى البائع محتفظًا بصلاحية الوصول.
- يطلبون كلمة مرور بريدك الإلكتروني أو ملف مفتاحك الخاص. تحتاج شركة الاستضافة الحقيقية فقط إلى السطر الذي يبدأ بـ `ssh-ed25519`.

## بعد الشراء: ثلاث خطوات

1. **الشراء.** في التطبيق افتح **All ways and settings** (كل الطرق والإعدادات) **← A safe VPN of your own** (VPN آمن خاص بك) واضغط **Create a key for the server** (إنشاء مفتاح للخادم). انسخ السطر إلى حقل «SSH key» أثناء الطلب. هل الخادم موجود بالفعل أو لا يوجد مثل هذا الحقل؟ انسخ الأمر والصقه في وحدة تحكم الخادم على موقع الاستضافة.
2. **لصق العنوان.** يبدو مثل `203.0.113.5` ويوجد في لوحة الاستضافة أو في الرسالة الإلكترونية. تحقق من اسم المستخدم.
3. **الإعداد.** يعرض التطبيق ما سيتغير على الخادم وبصمة الخادم. قارن البصمة بتلك الموجودة في موقع الاستضافة. غير ظاهرة؟ بجانبها أمر يعرضها في وحدة تحكم الخادم. هل هي متطابقة؟ اضغط **Set up the server** (إعداد الخادم)، ثم **Connect** (اتصال).

الهاتف: بعد الإعداد اضغط **Show the code to a phone** (اعرض الرمز للهاتف) ووجّه الكاميرا نحوه. للمزيد: [Android](phone-android.ar.md)، [iPhone](phone-iphone.ar.md).

## إذا لم يعمل

- **«The server did not let the app in.»** (لم يسمح الخادم للتطبيق بالدخول.) تحقق من اسم المستخدم والمفتاح. اضغط **Create a key for the server** (إنشاء مفتاح للخادم) مجددًا: إنه المفتاح نفسه. الصق الأمر في وحدة تحكم الخادم. يجب أن يكون الاسم في التطبيق هو نفسه الذي دخلت به إلى وحدة التحكم.
- **وحدة التحكم تطلب كلمة مرور.** توجد في لوحة الاستضافة أو في رسالة الخادم، ويمكنك غالبًا إعادة تعيينها هناك. وحدة التحكم لا تقبل اللصق؟ اكتب الأمر يدويًا.
- **«The server is set up, but it does not answer from here.»** (تم إعداد الخادم، لكنه لا يستجيب من هنا.) لدى موقع الاستضافة جدار حماية خاص. افتح هناك المنافذ التي ذكرها التطبيق. يفتح Amazon Lightsail في البداية المنفذين 22 و80 فقط لنظامي Ubuntu وDebian.
- **«This server does not fit»** (هذا الخادم لا يناسب) أو **«Another program on the server already holds a port.»** (برنامج آخر على الخادم يشغل منفذًا بالفعل.) أعد تثبيت Ubuntu أو Debian نظيف من لوحة الاستضافة. سيُمسح كل ما كان على الخادم.
- **موقع تحتاج إليه يرفض الاتصال.** جرّب بلدًا آخر أو بائعًا آخر. لخدمات الذكاء الاصطناعي هناك [فحص خاص بها](ai-services.ar.md).
- **لم تعد تحتاج إليه.** احذف الخادم من موقع الاستضافة، وإلا فستستمر في الدفع.

أسئلة أخرى: [إعداد خادمك الخاص](own-server.ar.md).

## للحفاظ على أمانه

- **حدّث النظام مرة كل شهر.** لا يفعل التطبيق ذلك. في وحدة تحكم الخادم اكتب `sudo -i`، ثم `apt update && apt upgrade`، وأعد تشغيل الخادم من لوحة الاستضافة.
- **احمِ حسابك لدى شركة الاستضافة.** من يدخل إليه يملك الخادم. استخدم كلمة مرور لا تستعملها في أي مكان آخر وفعّل التحقق بخطوتين.
- **لا تعطِ أحدًا ملف المفتاح أو كلمة مرور الخادم.** يكفي رمز أو رابط من التطبيق لصديقك. ستكون أنت المسؤول عما يفعله صديقك عبر خادمك.

## إذا كنت تحتاج إلى بروكسي وليس VPN

يغيّر البروكسي عنوان برنامج واحد أو ملف متصفح واحد. ولا يشفّر كل ما يفعله الكمبيوتر. يرى البائع المواقع التي تفتحها عبره. اشترِ بروكسيات باسم مستخدم وكلمة مرور: بدونهما يمكن لأي شخص يعرف العنوان استخدامه.

| النوع | ما هو | لماذا يُستخدم | سعر عادل |
| --- | --- | --- | --- |
| مركز بيانات | عنوان خادم | سريع ورخيص: فحص الأسعار والسكربتات والمواقع دون حماية مشددة | نحو $0.5–2.5 شهريًا لعنوان خاص بك؛ ومئة عنوان مشترك نحو $3 |
| منزلي (سكني) | عنوان اتصال منزلي | المواقع التي ترفض مراكز البيانات | نحو $1–8 لكل غيغابايت |
| محمول | عنوان شبكة هاتف محمول | أكثر المواقع تشددًا؛ لغيرها يكون غالبًا إسرافًا | بدءًا من $2 لكل غيغابايت أو نحو $10 يوميًا لعنوان واحد |

البروكسيات المشتركة أرخص، لكن قد يكون الموقع قد حظرها بسبب مستخدمين آخرين. وتُحسب البروكسيات المنزلية بالغيغابايت: يصبح الفيديو عبرها مكلفًا. اسأل البائع عن مصدر العناوين المنزلية وهل وافق أصحابها.

### بائعو البروكسيات

المعيار هو نفسه: سعر ظاهر في صفحتهم دون حساب، وطلب أول صغير دون مكالمة أو عقد، وطرق دفع موضحة على الموقع. لا نضع هنا البائعين الذين يذكر موقعهم أنهم يبيعون للشركات فقط. **لا نحصل على أي مال مقابل هذا ولا نوصي بأحد بعينه.**

<!-- sellers: proxies -->

| البائع | مركز بيانات | منزلي | محمول | طرق الدفع | ماذا يطلبون | كيف تجرّب |
| --- | --- | --- | --- | --- | --- | --- |
| [DataImpulse](https://dataimpulse.com/) [2](https://dataimpulse.com/residential-proxies/) [3](https://docs.dataimpulse.com/billing/payment-methods) | $0.50 لكل GB | $1 لكل GB | $2 لكل GB | البطاقات، Google Pay، Apple Pay، Alipay؛ العملات الرقمية بعد التحقق من الهوية | وثيقة هوية عند الدفع بالعملات الرقمية | الطلب الأول $5، وكل طلب تالٍ من $50. يَعِد البائع بالاسترداد خلال 7 أيام للطلب الأول؛ ولا تُعاد العملات الرقمية |
| [Decodo](https://decodo.com/proxies/residential-proxies/pricing) [2](https://decodo.com/proxies/datacenter-proxies/pricing) [3](https://decodo.com/proxies/mobile/pricing) | 100 عنوان مشترك بـ $3.50 شهريًا | $4 لكل GB | $8 لكل GB؛ وبخصم $4 في ذلك اليوم | البطاقات، PayPal، Google Pay، Apple Pay، Alipay، العملات الرقمية (ليست لكل الأنواع) | لم يُذكر في الصفحات التي قرأناها | 3 أيام و100 MB مجانًا، لكن تبدأ الخطة بعدها تلقائيًا. استرداد خلال 14 يومًا إذا لم يُستهلك أكثر من 20% |
| [IPRoyal](https://iproyal.com/pricing/residential-proxies/) [2](https://iproyal.com/pricing/datacenter-proxies/) [3](https://iproyal.com/pricing/mobile-proxies/) [4](https://help.iproyal.com/en/articles/7222680-what-payment-methods-do-you-offer) [5](https://help.iproyal.com/en/articles/7215815-what-is-your-refund-policy-for-residential-proxies) | 5 عناوين خاصة بـ $9 لـ 30 يومًا | $7.35 لكل GB | $10.11 يوميًا أو $130 لـ 30 يومًا لعنوان واحد | البطاقات، PayPal، Google Pay، Apple Pay، Alipay، العملات الرقمية | مع PayPal: إثبات الهوية | للمنزلية: استرداد خلال 24 ساعة إذا لم تعمل ولم يُستهلك أكثر من 100 MB. لا تُعاد العملات الرقمية |
| [Oxylabs](https://oxylabs.io/pricing/residential-proxy-pool) [2](https://oxylabs.io/pricing/datacenter-proxies) [3](https://oxylabs.io/products/residential-proxy-pool) [4](https://developers.oxylabs.io/help-center/billing-and-payments/what-forms-of-payment-do-you-accept) [5](https://oxylabs.io/products/mobile-proxies/pricing) [6](https://oxylabs.io/kyc-and-safety) | $1 لعنوان شهريًا | $5 لكل GB | $7.50 لكل GB | البطاقات، PayPal، Google Pay، Apple Pay. لا توجد عملات رقمية | يملأ الجميع نموذجًا: اسم الشركة، بيانات التواصل، الغرض. يكتب البائع أنه يرفض ربع الطلبات على الأقل | أصغر خطة $15 شهريًا، دون استرداد. تجربة مجانية عند الطلب فقط |
| [Proxy-Seller](https://proxy-seller.com/) [2](https://proxy-seller.com/price/) [3](https://proxy-seller.com/return/) | من $0.49 لعنوان؛ يحدد الطلب المدة | $3.50 لكل GB | من $10 لعنوان؛ يحدد الطلب المدة | البطاقات، PayPal، العملات الرقمية | لم يُذكر في الصفحات التي قرأناها | استرداد أو بروكسي آخر خلال 24 ساعة إذا لم يعمل |
| [Rayobyte](https://rayobyte.com/pricing/) [2](https://portal.rayobyte.com/en/support/solutions/articles/64000256657-what-payment-methods-do-you-accept-) [3](https://portal.rayobyte.com/en/support/solutions/articles/64000256660-does-rayobyte-process-refunds-) | $2.50 لعنوان في الولايات المتحدة شهريًا، بدءًا من 5 عناوين | $3.50 لكل GB | من $250 شهريًا | البطاقات، PayPal. لا توجد عملات رقمية | لم يُذكر في الصفحات التي قرأناها | تجربة مجانية دون بطاقة. لمراكز البيانات: استرداد خلال يومين |
| [Webshare](https://www.webshare.io/pricing) | 100 عنوان مشترك بـ $2.99 شهريًا | $3.50 لكل GB | غير مذكور | البطاقات؛ وGoogle Pay وApple Pay على الهاتف | لم يُذكر في الصفحات التي قرأناها | 10 عناوين مشتركة و1 GB شهريًا مجانًا دون بطاقة. استرداد خلال يومين مع استهلاك قليل |

<!-- /sellers: proxies -->

لم نخمّن: تعني عبارة «غير مذكور» أن الصفحات التي قرأناها لا تحتوي على ذلك السعر. وقد تُضاف ضريبة.

### تحقق قبل طلب كبير

1. اشترِ أصغر كمية: عنوان واحد أو غيغابايت واحد أو يوم واحد.
2. على الكمبيوتر اضغط **I have my own proxy** (لديّ بروكسي خاص بي)، وعلى Android افتح **المزيد ← خادمي أو بروكسي**. الصق سطر البائع واضغط **Check and connect** (تحقق واتصل) على الكمبيوتر أو **تحقق واتصل** على Android.
3. في صفحة [السرعة والنظافة](../vpn/speed-and-cleanliness.md) راجع البلد والسرعة والقوائم التي تذكر العنوان.
4. افتح الموقع الذي تحتاج إليه. هل يعمل ليوم أو يومين؟ إذن يمكنك شراء المزيد.

لم يعمل؟ راسل البائع فورًا: غالبًا لديك يوم أو يومان فقط لطلب الاسترداد.

هل هناك شيء لا يعمل؟ اسأل مساعدًا بالذكاء الاصطناعي أو اكتب إلى المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
