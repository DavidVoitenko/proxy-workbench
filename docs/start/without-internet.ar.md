---
layout: guide
lang: ar
title: "انقل التطبيق بلا إنترنت"
description: "أعطِ التطبيق وخوادمك لشخص قريب منك: عبر Wi-Fi، أو برموز، أو على ذاكرة USB."
entrance: open
order: 15
---

# انقل التطبيق بلا إنترنت

[English](without-internet.md)

لا يستطيع الشخص الآخر فتح صفحة التنزيل. أعطِه التطبيق والخوادم العاملة بنفسك.

> **هل يعطيك أحد التطبيق؟** خذه فقط من شخص تعرفه. البرنامج من شخص غريب قد يفعل أي شيء على جهازك.

**الزر الذي تحتاج إليه: Share the app (مشاركة التطبيق)**

## أنتما في غرفة واحدة: عبر Wi-Fi

البرنامج على الكمبيوتر غير متاح باللغة العربية بعد، ويعرض الإنجليزية. لذلك ترد أسماء أزراره هنا بالإنجليزية، ومعناها بين قوسين.

1. افتح Proxy Workbench واختر **Internet** (الإنترنت) على اليسار. هل التطبيق غير مثبت بعد؟ [نزّله](https://proxyworkbench.com/download.ar.html) و[افتحه بأمان](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. اضغط **All ways and settings** (كل الطرق والإعدادات)، ثم **Share the app** (مشاركة التطبيق). افتح **GitHub does not open?** (هل يتعذر فتح GitHub؟) واضغط **Give it without internet** (إعطاؤه بلا إنترنت).
3. في **Add the app for** (إضافة التطبيق لـ)، اختر نظام الجهاز الآخر.
4. اضغط **Share over Wi-Fi** (مشاركة عبر Wi-Fi). سترى رمز QR ورقمًا.
5. يتصل الشخص الآخر بشبكة Wi-Fi نفسها، ويوجه الكاميرا نحو رمز QR ويفتح الصفحة. قد يحذّر المتصفح بشأن الشهادة، وهذا متوقع لأن الصفحة على كمبيوترك. ثم يكتب الرقم.
6. ينزّل التطبيق من تلك الصفحة ويفتحه.

<img src="../assets/screenshots/open/handoff-page.webp" alt="رمز ورقم للجهاز الآخر" width="440">

من هاتف Android يكون الأمر أقصر: اضغط **المزيد**، ثم **مشاركة التطبيق**، و**هل يتعذر فتح GitHub؟**، و**مشاركة عبر Wi-Fi**. لا تحتاج شبكة Wi-Fi إلى إنترنت، وتكفي نقطة اتصال الهاتف.

## تنقله على ذاكرة USB

1. نزّل التطبيق للكمبيوتر الآخر من [صفحة التنزيل](https://proxyworkbench.com/download.ar.html). [قارن مجموع التحقق الخاص به](../program/download-warnings.md#step-2-compare-the-checksum) وانسخ الملف إلى الذاكرة.
2. افتح Proxy Workbench، واختر **Internet** (الإنترنت)، ثم **All ways and settings** (كل الطرق والإعدادات) و**Share the app** (مشاركة التطبيق). افتح **GitHub does not open?** (هل يتعذر فتح GitHub؟)، واضغط **Give it without internet** (إعطاؤه بلا إنترنت) واختر الخوادم في **Which servers to give** (أي خوادم تريد إعطاءها).
3. اضغط **Make a file** (إنشاء ملف). سترى ملفًا ينتهي اسمه بـ `.pwopen`، وكلمة مرور.
4. انسخ ذلك الملف إلى الذاكرة. اكتب كلمة المرور على ورقة واحفظها منفصلة.
5. على الكمبيوتر الآخر، انسخ الملفين من الذاكرة و[افتح التطبيق بأمان](../program/download-warnings.md#step-3-open-the-file).
6. في التطبيق هناك، افتح المكان نفسه: **Share the app → GitHub does not open? → Give it without internet** (مشاركة التطبيق ← هل يتعذر فتح GitHub؟ ← إعطاؤه بلا إنترنت). اضغط **I was given a file** (حصلت على ملف)، واختر الملف الذي ينتهي بـ `.pwopen`، واكتب كلمة المرور.
7. اضغط **Check the file** (تحقق من الملف)، ثم **Add the servers and save the files** (أضف الخوادم واحفظ الملفات). الآن اضغط **Connect** (اتصال).

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: The file is saved and the app shows its password -->

**أمر عليك معرفته.** كل من يحصل على خوادمك يستخدمها مثلك تمامًا. أعطِها فقط للأشخاص الذين تثق بهم.

## إذا لم يعمل

- **لا تجد الملف المحفوظ.** اضغط **Copy** (نسخ) بجانب مساره. على Mac، اضغط Cmd+Shift+G في Finder والصق. وعلى Windows، الصق في شريط عنوان مجلد، واحذف اسم الملف في النهاية واضغط Enter.
- **يقول الكمبيوتر الآخر إن جزءًا من التطبيق مفقود.** على الأرجح حذفه مضاد الفيروسات: [ما العمل](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). أو اضغط **Take it from a file** (خذه من ملف) واختر ملف `.pwopen`، إذا كنت قد وضعت تطبيق هذا النظام داخله.
- **كلمة المرور غير مطابقة.** قارنها بالورقة مجموعة بمجموعة. لا تحتوي أبدًا على الأحرف I أو L أو O أو U.
- **يحذّر المتصفح بشأن شهادة الصفحة.** هذا متوقع لأن الصفحة على كمبيوترك. قارن الرقم.
- **لدى الشخص الآخر iPhone.** راجع [توصيل iPhone](phone-iphone.ar.md).

هل هناك شيء لا يعمل؟ اسأل مساعدًا بالذكاء الاصطناعي أو راسل المشروع على [Telegram](https://t.me/david1799) أو [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
