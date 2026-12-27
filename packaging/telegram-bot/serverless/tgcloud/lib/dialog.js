// Written by packaging/telegram-bot/serverless.py from worker.js. Change it there.
export const LIST_BASE = "https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/";
export const APP_STORE = "https://apps.apple.com/app/id6785326793";
export const ACTIONS = {"start": "iphone", "computer": "desktop", "telegram": "proxy", "iphone": "iphone", "android": "android", "desktop": "desktop", "country": "country", "proxy": "proxy", "help": "help"};
export const LIMIT = 12, MAX_PEOPLE = 2048;
export const DIALOG = {
  en: {"title": "Proxy Workbench: free VPN on iPhone", "step1": "Install the free sing-box app from the App Store.", "step2": "Come back here and tap “Add our VPN”. In Safari, tap “Add to sing-box” and confirm.", "step3": "Turn on the switch in sing-box and allow the VPN. The app will switch servers automatically.", "install": "Install the app", "add": "Add our VPN", "all": "All countries", "share": "Tell a friend", "qr": "Show a QR code for another phone", "scan": "On the other phone, open your VPN app and scan this code to add the profile.", "selected": "Tap “Add our VPN”. In Safari, tap “Add to sing-box”, confirm and turn on the VPN in the app.", "choose": "The number next to each country shows how many servers responded. The largest groups are first.", "tip1": "Refresh the profile in sing-box.", "tip2": "Choose another country and add the new profile.", "tip3": "Switch from Wi-Fi to mobile data or back again.", "androidIntro": "Install Workbench VPN on your Android phone. Open the app and tap Get started, then Connect.", "desktopIntro": "Open Proxy Workbench on your computer. Choose Internet and click Connect.", "proxyIntro": "If only Telegram won’t open, try a free proxy. The guide shows you where to find one and how to add it in Telegram.", "shareText": "Set up a free VPN on your iPhone in three steps with Proxy Workbench.", "star": "Proxy Workbench is free and open source. If it helped, give it a star on GitHub.", "unavailable": "List unavailable. Open the iPhone page in Safari to check again.", "noProfile": "There’s no iPhone profile available right now. Please try again later.", "noCountry": "This country has no profile right now. Choose another country or try again later.", "noChoices": "There are no separate country profiles right now. You can still add the profile for all countries.", "about": "Proxy Workbench helps you set up a free VPN on iPhone in three steps.", "description": "Set up a free VPN on your iPhone with Proxy Workbench. Tap Start for the app, a choice of countries and a profile that switches servers automatically.", "stale": "This list is older than 24 hours. Tap Update list and refresh the profile in the app.", "lang": "en", "guides": {"iphone": {"text": "📖 VPN on iPhone", "url": "https://proxyworkbench.com/start/iphone-telegram.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.html"}, "desktop": {"text": "📖 Computer", "url": "https://proxyworkbench.com/start/connect.html"}, "country": {"text": "📖 Change the country", "url": "https://proxyworkbench.com/start/choose-country.html"}, "proxy": {"text": "📖 Proxy for Telegram", "url": "https://proxyworkbench.com/start/free-telegram-proxy.html"}, "help": {"text": "📖 Not working?", "url": "https://proxyworkbench.com/start/it-does-not-work.html"}}, "caution": "Strangers run the free servers. Avoid passwords and banking.", "labels": {"iphone": "VPN on iPhone", "android": "Android", "desktop": "Computer", "country": "Choose a country", "proxy": "Proxy for Telegram", "help": "Can’t connect?"}, "guide": "User guide", "checked": "Checked", "working": "Working servers", "now": "just now", "servers": "{n} VPN servers", "page": "https://proxyworkbench.com/iphone.html"},
  ru: {"title": "Proxy Workbench: бесплатный VPN на iPhone", "step1": "Установите бесплатное приложение sing-box из App Store.", "step2": "Вернитесь сюда и нажмите «Добавить наш VPN». В Safari нажмите «Добавить в sing-box» и подтвердите.", "step3": "Включите переключатель в sing-box и разрешите добавить VPN. Дальше приложение само меняет серверы.", "install": "Установить приложение", "add": "Добавить наш VPN", "all": "Все страны", "share": "Рассказать другу", "qr": "Показать QR-код для другого телефона", "scan": "На другом телефоне откройте приложение VPN и отсканируйте этот код, чтобы добавить профиль.", "selected": "Нажмите «Добавить наш VPN». В Safari нажмите «Добавить в sing-box», подтвердите и включите VPN в приложении.", "choose": "Рядом со страной видно, сколько серверов ответило. Сначала идут страны, где их больше всего.", "tip1": "Обновите профиль в sing-box.", "tip2": "Выберите другую страну и добавьте новый профиль.", "tip3": "Переключитесь с Wi-Fi на мобильную сеть или обратно.", "androidIntro": "Установите Workbench VPN на телефон с Android. Откройте приложение и нажмите «Начать», затем «Подключить».", "desktopIntro": "Откройте Proxy Workbench на компьютере. Выберите «Интернет» и нажмите «Подключить».", "proxyIntro": "Если не открывается только Telegram, попробуйте бесплатный прокси. В инструкции показано, где его найти и как добавить в Telegram.", "shareText": "С Proxy Workbench можно подключить бесплатный VPN на iPhone за три шага.", "star": "Проект бесплатный и открытый. Если помогло, поставьте звезду на GitHub.", "unavailable": "Не удалось загрузить список. Откройте страницу для iPhone в Safari, чтобы проверить ещё раз.", "noProfile": "Сейчас нет готового профиля для iPhone. Попробуйте позже.", "noCountry": "Для этой страны сейчас нет профиля. Выберите другую страну или попробуйте позже.", "noChoices": "Отдельных профилей по странам сейчас нет. Можно добавить общий профиль для всех стран.", "about": "Proxy Workbench поможет подключить бесплатный VPN на iPhone за три шага.", "description": "Подключите бесплатный VPN на iPhone с Proxy Workbench. Нажмите «Старт», чтобы установить приложение, выбрать страну и добавить профиль, который сам меняет серверы.", "stale": "Список старше 24 часов. Нажмите «Обновить список» и обновите профиль в приложении.", "lang": "ru", "guides": {"iphone": {"text": "📖 VPN на iPhone", "url": "https://proxyworkbench.com/start/iphone-telegram.ru.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.ru.html"}, "desktop": {"text": "📖 Компьютер", "url": "https://proxyworkbench.com/start/connect.ru.html"}, "country": {"text": "📖 Сменить страну", "url": "https://proxyworkbench.com/start/choose-country.ru.html"}, "proxy": {"text": "📖 Прокси для Telegram", "url": "https://proxyworkbench.com/start/free-telegram-proxy.ru.html"}, "help": {"text": "📖 Не работает", "url": "https://proxyworkbench.com/start/it-does-not-work.ru.html"}}, "caution": "Бесплатные серверы держат незнакомые люди. Не вводите пароли и не открывайте банк.", "labels": {"iphone": "VPN на iPhone", "android": "Android", "desktop": "Компьютер", "country": "Выбрать страну", "proxy": "Прокси для Telegram", "help": "Не подключается"}, "guide": "Руководство", "checked": "Проверено", "working": "Рабочих серверов", "now": "только что", "servers": "VPN-серверов: {n}", "page": "https://proxyworkbench.com/iphone.ru.html"},
  uk: {"install": "Установити застосунок", "share": "Розповісти другу", "all": "Усі країни", "stale": "Список не оновлювався понад 24 години. Натисніть «Оновити список» і оновіть профіль у застосунку.", "lang": "uk", "guides": {"iphone": {"text": "📖 VPN на iPhone", "url": "https://proxyworkbench.com/start/iphone-telegram.uk.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.uk.html"}, "desktop": {"text": "📖 Комп’ютер", "url": "https://proxyworkbench.com/start/connect.uk.html"}, "country": {"text": "📖 Змінити країну", "url": "https://proxyworkbench.com/start/choose-country.uk.html"}, "proxy": {"text": "📖 Проксі для Telegram", "url": "https://proxyworkbench.com/start/free-telegram-proxy.uk.html"}, "help": {"text": "📖 Не працює?", "url": "https://proxyworkbench.com/start/it-does-not-work.uk.html"}}, "caution": "Безкоштовні сервери тримають незнайомці: без паролів і банку", "labels": {"iphone": "VPN на iPhone", "android": "Android", "desktop": "Комп’ютер", "country": "Виберіть країну", "proxy": "Проксі для Telegram", "help": "Не працює?"}, "guide": "Посібник користувача", "checked": "Перевірено", "working": "Робочі сервери", "now": "щойно", "servers": "{n} VPN-серверів", "page": "https://proxyworkbench.com/iphone.uk.html"},
  de: {"install": "App installieren", "share": "Freunden empfehlen", "all": "Alle Länder", "stale": "Die Liste ist älter als 24 Stunden. Tippen Sie auf „Liste aktualisieren“ und aktualisieren Sie das Profil in der App.", "lang": "de", "guides": {"iphone": {"text": "📖 VPN auf dem iPhone", "url": "https://proxyworkbench.com/start/iphone-telegram.de.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.de.html"}, "desktop": {"text": "📖 Computer", "url": "https://proxyworkbench.com/start/connect.de.html"}, "country": {"text": "📖 Land wechseln", "url": "https://proxyworkbench.com/start/choose-country.de.html"}, "proxy": {"text": "📖 Proxy für Telegram", "url": "https://proxyworkbench.com/start/free-telegram-proxy.de.html"}, "help": {"text": "📖 Klappt nicht?", "url": "https://proxyworkbench.com/start/it-does-not-work.de.html"}}, "caution": "Kostenlose Server betreiben Fremde: keine Passwörter, kein Banking", "labels": {"iphone": "VPN auf dem iPhone", "android": "Android", "desktop": "Computer", "country": "Land wählen", "proxy": "Proxy für Telegram", "help": "Klappt nicht?"}, "guide": "Benutzerhandbuch", "checked": "Geprüft", "working": "Funktionierende Server", "now": "gerade eben", "servers": "{n} VPN-Server", "page": "https://proxyworkbench.com/iphone.de.html"},
  es: {"install": "Instalar la aplicación", "share": "Recomendar a alguien", "all": "Todos los países", "stale": "Esta lista tiene más de 24 horas. Pulse «Actualizar lista» y actualice el perfil en la app.", "lang": "es", "guides": {"iphone": {"text": "📖 VPN en iPhone", "url": "https://proxyworkbench.com/start/iphone-telegram.es.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.es.html"}, "desktop": {"text": "📖 Ordenador", "url": "https://proxyworkbench.com/start/connect.es.html"}, "country": {"text": "📖 Cambiar de país", "url": "https://proxyworkbench.com/start/choose-country.es.html"}, "proxy": {"text": "📖 Proxy para Telegram", "url": "https://proxyworkbench.com/start/free-telegram-proxy.es.html"}, "help": {"text": "📖 ¿No funciona?", "url": "https://proxyworkbench.com/start/it-does-not-work.es.html"}}, "caution": "Servidores gratis de desconocidos: ni contraseñas ni banco", "labels": {"iphone": "VPN en iPhone", "android": "Android", "desktop": "Ordenador", "country": "Elija un país", "proxy": "Proxy para Telegram", "help": "¿No funciona?"}, "guide": "Guía del usuario", "checked": "Comprobado", "working": "Servidores activos", "now": "ahora mismo", "servers": "{n} servidores VPN", "page": "https://proxyworkbench.com/iphone.es.html"},
  fr: {"install": "Installer l’application", "share": "En parler à un proche", "all": "Tous les pays", "stale": "Cette liste date de plus de 24 heures. Touchez « Actualiser la liste » et mettez le profil à jour dans l’app.", "lang": "fr", "guides": {"iphone": {"text": "📖 VPN sur iPhone", "url": "https://proxyworkbench.com/start/iphone-telegram.fr.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.fr.html"}, "desktop": {"text": "📖 Ordinateur", "url": "https://proxyworkbench.com/start/connect.fr.html"}, "country": {"text": "📖 Changer de pays", "url": "https://proxyworkbench.com/start/choose-country.fr.html"}, "proxy": {"text": "📖 Proxy pour Telegram", "url": "https://proxyworkbench.com/start/free-telegram-proxy.fr.html"}, "help": {"text": "📖 Ça ne marche pas ?", "url": "https://proxyworkbench.com/start/it-does-not-work.fr.html"}}, "caution": "Serveurs gratuits gérés par des inconnus : pas de mots de passe ni de banque", "labels": {"iphone": "VPN sur iPhone", "android": "Android", "desktop": "Ordinateur", "country": "Choisissez un pays", "proxy": "Proxy pour Telegram", "help": "Ça ne marche pas ?"}, "guide": "Guide d’utilisation", "checked": "Vérifié", "working": "Serveurs actifs", "now": "à l’instant", "servers": "{n} serveurs VPN", "page": "https://proxyworkbench.com/iphone.fr.html"},
  pt: {"install": "Instalar a aplicação", "share": "Contar a um amigo", "all": "Todos os países", "stale": "A lista tem mais de 24 horas. Toque em “Atualizar lista” e atualize o perfil no app.", "lang": "pt", "guides": {"iphone": {"text": "📖 VPN no iPhone", "url": "https://proxyworkbench.com/start/iphone-telegram.pt.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.pt.html"}, "desktop": {"text": "📖 Computador", "url": "https://proxyworkbench.com/start/connect.pt.html"}, "country": {"text": "📖 Trocar de país", "url": "https://proxyworkbench.com/start/choose-country.pt.html"}, "proxy": {"text": "📖 Proxy para o Telegram", "url": "https://proxyworkbench.com/start/free-telegram-proxy.pt.html"}, "help": {"text": "📖 Não está funcionando?", "url": "https://proxyworkbench.com/start/it-does-not-work.pt.html"}}, "caution": "Os servidores grátis são de desconhecidos: sem senhas nem banco", "labels": {"iphone": "VPN no iPhone", "android": "Android", "desktop": "Computador", "country": "Escolha um país", "proxy": "Proxy para o Telegram", "help": "Não está funcionando?"}, "guide": "Guia do usuário", "checked": "Verificado", "working": "Servidores funcionando", "now": "agora mesmo", "servers": "{n} servidores VPN", "page": "https://proxyworkbench.com/iphone.pt.html"},
  it: {"install": "Installa l’app", "share": "Parlane a un amico", "all": "Tutti i paesi", "stale": "L’elenco risale a più di 24 ore fa. Tocca «Aggiorna elenco» e aggiorna il profilo nell’app.", "lang": "it", "guides": {"iphone": {"text": "📖 VPN su iPhone", "url": "https://proxyworkbench.com/start/iphone-telegram.it.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.it.html"}, "desktop": {"text": "📖 Computer", "url": "https://proxyworkbench.com/start/connect.it.html"}, "country": {"text": "📖 Cambia paese", "url": "https://proxyworkbench.com/start/choose-country.it.html"}, "proxy": {"text": "📖 Proxy per Telegram", "url": "https://proxyworkbench.com/start/free-telegram-proxy.it.html"}, "help": {"text": "📖 Non funziona?", "url": "https://proxyworkbench.com/start/it-does-not-work.it.html"}}, "caution": "I server gratuiti sono di sconosciuti: niente password né banca", "labels": {"iphone": "VPN su iPhone", "android": "Android", "desktop": "Computer", "country": "Scegli un paese", "proxy": "Proxy per Telegram", "help": "Non funziona?"}, "guide": "Guida utente", "checked": "Controllato", "working": "Server funzionanti", "now": "proprio ora", "servers": "{n} server VPN", "page": "https://proxyworkbench.com/iphone.it.html"},
  pl: {"install": "Zainstaluj aplikację", "share": "Powiedz znajomemu", "all": "Wszystkie kraje", "stale": "Lista ma ponad 24 godziny. Stuknij „Odśwież listę” i zaktualizuj profil w aplikacji.", "lang": "pl", "guides": {"iphone": {"text": "📖 VPN na iPhone’a", "url": "https://proxyworkbench.com/start/iphone-telegram.pl.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.pl.html"}, "desktop": {"text": "📖 Komputer", "url": "https://proxyworkbench.com/start/connect.pl.html"}, "country": {"text": "📖 Zmień kraj", "url": "https://proxyworkbench.com/start/choose-country.pl.html"}, "proxy": {"text": "📖 Proxy do Telegrama", "url": "https://proxyworkbench.com/start/free-telegram-proxy.pl.html"}, "help": {"text": "📖 Nie działa?", "url": "https://proxyworkbench.com/start/it-does-not-work.pl.html"}}, "caution": "Darmowe serwery należą do nieznajomych: bez haseł i banku", "labels": {"iphone": "VPN na iPhone’a", "android": "Android", "desktop": "Komputer", "country": "Wybierz kraj", "proxy": "Proxy do Telegrama", "help": "Nie działa?"}, "guide": "Podręcznik użytkownika", "checked": "Sprawdzono", "working": "Działające serwery", "now": "przed chwilą", "servers": "Serwery VPN: {n}", "page": "https://proxyworkbench.com/iphone.pl.html"},
  tr: {"install": "Uygulamayı yükle", "share": "Bir arkadaşına anlat", "all": "Tüm ülkeler", "stale": "Liste 24 saatten eski. “Listeyi güncelle” düğmesine dokunun ve uygulamada profili yenileyin.", "lang": "tr", "guides": {"iphone": {"text": "📖 iPhone’da VPN", "url": "https://proxyworkbench.com/start/iphone-telegram.tr.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.tr.html"}, "desktop": {"text": "📖 Bilgisayar", "url": "https://proxyworkbench.com/start/connect.tr.html"}, "country": {"text": "📖 Ülkeyi değiştir", "url": "https://proxyworkbench.com/start/choose-country.tr.html"}, "proxy": {"text": "📖 Telegram için proxy", "url": "https://proxyworkbench.com/start/free-telegram-proxy.tr.html"}, "help": {"text": "📖 Çalışmıyor mu?", "url": "https://proxyworkbench.com/start/it-does-not-work.tr.html"}}, "caution": "Ücretsiz sunucular yabancılara ait: parola ve banka yok", "labels": {"iphone": "iPhone’da VPN", "android": "Android", "desktop": "Bilgisayar", "country": "Ülke seçin", "proxy": "Telegram için proxy", "help": "Çalışmıyor mu?"}, "guide": "Kullanım kılavuzu", "checked": "Kontrol zamanı", "working": "Çalışan sunucular", "now": "az önce", "servers": "{n} VPN sunucusu", "page": "https://proxyworkbench.com/iphone.tr.html"},
  zh: {"install": "安装应用", "share": "告诉朋友", "all": "所有国家/地区", "stale": "列表已超过 24 小时未更新。请轻点“更新列表”，然后在应用中更新配置。", "lang": "zh", "guides": {"iphone": {"text": "📖 iPhone 上的 VPN", "url": "https://proxyworkbench.com/start/iphone-telegram.zh-CN.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.zh-CN.html"}, "desktop": {"text": "📖 电脑", "url": "https://proxyworkbench.com/start/connect.zh-CN.html"}, "country": {"text": "📖 更换国家", "url": "https://proxyworkbench.com/start/choose-country.zh-CN.html"}, "proxy": {"text": "📖 Telegram 代理", "url": "https://proxyworkbench.com/start/free-telegram-proxy.zh-CN.html"}, "help": {"text": "📖 还是不行？", "url": "https://proxyworkbench.com/start/it-does-not-work.zh-CN.html"}}, "caution": "免费服务器由陌生人运营：请勿输入密码或登录网银", "labels": {"iphone": "iPhone 上的 VPN", "android": "Android", "desktop": "电脑", "country": "选择国家", "proxy": "Telegram 代理", "help": "还是不行？"}, "guide": "用户手册", "checked": "已检查", "working": "可用服务器", "now": "刚刚", "servers": "{n} 台 VPN 服务器", "page": "https://proxyworkbench.com/iphone.zh-CN.html"},
  ja: {"install": "アプリをインストール", "share": "友だちに紹介", "all": "すべての国", "stale": "この一覧は更新から24時間を過ぎています。「一覧を更新」をタップし、アプリでもプロファイルを更新してください。", "lang": "ja", "guides": {"iphone": {"text": "📖 iPhone VPN", "url": "https://proxyworkbench.com/start/iphone-telegram.ja.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.ja.html"}, "desktop": {"text": "📖 パソコン", "url": "https://proxyworkbench.com/start/connect.ja.html"}, "country": {"text": "📖 国を変更", "url": "https://proxyworkbench.com/start/choose-country.ja.html"}, "proxy": {"text": "📖 Telegram のプロキシ", "url": "https://proxyworkbench.com/start/free-telegram-proxy.ja.html"}, "help": {"text": "📖 うまくいきませんか？", "url": "https://proxyworkbench.com/start/it-does-not-work.ja.html"}}, "caution": "無料サーバーは他人の運営です。パスワードや銀行は使わないでください", "labels": {"iphone": "iPhone VPN", "android": "Android", "desktop": "パソコン", "country": "国を選択", "proxy": "Telegram のプロキシ", "help": "うまくいきませんか？"}, "guide": "ユーザーガイド", "checked": "確認日時", "working": "稼働中のサーバー", "now": "たった今", "servers": "VPNサーバー {n} 台", "page": "https://proxyworkbench.com/iphone.ja.html"},
  fa: {"install": "نصب برنامه", "share": "معرفی به دوست", "all": "همهٔ کشورها", "stale": "بیش از 24 ساعت از تهیهٔ فهرست گذشته است. روی «به‌روزرسانی فهرست» بزنید و پروفایل را در برنامه به‌روز کنید.", "lang": "fa", "guides": {"iphone": {"text": "📖 VPN در iPhone", "url": "https://proxyworkbench.com/start/iphone-telegram.fa.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.fa.html"}, "desktop": {"text": "📖 رایانه", "url": "https://proxyworkbench.com/start/connect.fa.html"}, "country": {"text": "📖 تغییر کشور", "url": "https://proxyworkbench.com/start/choose-country.fa.html"}, "proxy": {"text": "📖 پروکسی برای Telegram", "url": "https://proxyworkbench.com/start/free-telegram-proxy.fa.html"}, "help": {"text": "📖 کار نمی‌کند؟", "url": "https://proxyworkbench.com/start/it-does-not-work.fa.html"}}, "caution": "سرورهای رایگان مال غریبه‌هاست: بدون گذرواژه و بانک", "labels": {"iphone": "VPN در iPhone", "android": "Android", "desktop": "رایانه", "country": "یک کشور انتخاب کنید", "proxy": "پروکسی برای Telegram", "help": "کار نمی‌کند؟"}, "guide": "راهنمای کاربر", "checked": "بررسی‌شده", "working": "سرورهای فعال", "now": "همین حالا", "servers": "{n} سرور VPN", "page": "https://proxyworkbench.com/iphone.fa.html"},
  ar: {"install": "تثبيت التطبيق", "share": "أخبر صديقًا", "all": "كل البلدان", "stale": "مضى أكثر من 24 ساعة على هذه القائمة. اضغط على «تحديث القائمة» ثم حدّث ملف الإعداد في التطبيق.", "lang": "ar", "guides": {"iphone": {"text": "📖 VPN على iPhone", "url": "https://proxyworkbench.com/start/iphone-telegram.ar.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.ar.html"}, "desktop": {"text": "📖 الكمبيوتر", "url": "https://proxyworkbench.com/start/connect.ar.html"}, "country": {"text": "📖 تغيير البلد", "url": "https://proxyworkbench.com/start/choose-country.ar.html"}, "proxy": {"text": "📖 بروكسي لـ Telegram", "url": "https://proxyworkbench.com/start/free-telegram-proxy.ar.html"}, "help": {"text": "📖 ألا يعمل؟", "url": "https://proxyworkbench.com/start/it-does-not-work.ar.html"}}, "caution": "يدير الخوادم المجانية غرباء: بلا كلمات مرور أو مصرف", "labels": {"iphone": "VPN على iPhone", "android": "Android", "desktop": "الكمبيوتر", "country": "اختر بلدًا", "proxy": "بروكسي لـ Telegram", "help": "ألا يعمل؟"}, "guide": "دليل المستخدم", "checked": "تم الفحص", "working": "الخوادم العاملة", "now": "الآن", "servers": "خوادم VPN: {n}", "page": "https://proxyworkbench.com/iphone.ar.html"},
  hi: {"install": "ऐप इंस्टॉल करें", "share": "दोस्त को बताएँ", "all": "सभी देश", "stale": "यह सूची 24 घंटे से ज़्यादा पुरानी है। “सूची अपडेट करें” पर टैप करें और ऐप में प्रोफ़ाइल रीफ़्रेश करें।", "lang": "hi", "guides": {"iphone": {"text": "📖 iPhone पर VPN", "url": "https://proxyworkbench.com/start/iphone-telegram.hi.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.hi.html"}, "desktop": {"text": "📖 कंप्यूटर", "url": "https://proxyworkbench.com/start/connect.hi.html"}, "country": {"text": "📖 देश बदलें", "url": "https://proxyworkbench.com/start/choose-country.hi.html"}, "proxy": {"text": "📖 Telegram के लिए प्रॉक्सी", "url": "https://proxyworkbench.com/start/free-telegram-proxy.hi.html"}, "help": {"text": "📖 काम नहीं कर रहा?", "url": "https://proxyworkbench.com/start/it-does-not-work.hi.html"}}, "caution": "मुफ़्त सर्वर अनजान लोग चलाते हैं: पासवर्ड और बैंक से बचें", "labels": {"iphone": "iPhone पर VPN", "android": "Android", "desktop": "कंप्यूटर", "country": "देश चुनें", "proxy": "Telegram के लिए प्रॉक्सी", "help": "काम नहीं कर रहा?"}, "guide": "उपयोगकर्ता गाइड", "checked": "जाँचे गए", "working": "काम करने वाले सर्वर", "now": "अभी-अभी", "servers": "{n} VPN सर्वर", "page": "https://proxyworkbench.com/iphone.hi.html"},
  id: {"install": "Instal aplikasi", "share": "Beri tahu teman", "all": "Semua negara", "stale": "Daftar ini sudah lebih dari 24 jam. Ketuk Perbarui daftar, lalu perbarui profil di aplikasi.", "lang": "id", "guides": {"iphone": {"text": "📖 VPN di iPhone", "url": "https://proxyworkbench.com/start/iphone-telegram.id.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.id.html"}, "desktop": {"text": "📖 Komputer", "url": "https://proxyworkbench.com/start/connect.id.html"}, "country": {"text": "📖 Ganti negara", "url": "https://proxyworkbench.com/start/choose-country.id.html"}, "proxy": {"text": "📖 Proxy untuk Telegram", "url": "https://proxyworkbench.com/start/free-telegram-proxy.id.html"}, "help": {"text": "📖 Tidak berhasil?", "url": "https://proxyworkbench.com/start/it-does-not-work.id.html"}}, "caution": "Server gratis dikelola orang asing: tanpa kata sandi dan bank", "labels": {"iphone": "VPN di iPhone", "android": "Android", "desktop": "Komputer", "country": "Pilih negara", "proxy": "Proxy untuk Telegram", "help": "Tidak berhasil?"}, "guide": "Panduan pengguna", "checked": "Diperiksa", "working": "Server yang berfungsi", "now": "baru saja", "servers": "{n} server VPN", "page": "https://proxyworkbench.com/iphone.id.html"},
  vi: {"install": "Cài đặt ứng dụng", "share": "Giới thiệu cho bạn bè", "all": "Tất cả quốc gia", "stale": "Danh sách này đã hơn 24 giờ chưa được cập nhật. Chạm vào Cập nhật danh sách rồi làm mới cấu hình trong ứng dụng.", "lang": "vi", "guides": {"iphone": {"text": "📖 VPN trên iPhone", "url": "https://proxyworkbench.com/start/iphone-telegram.vi.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.vi.html"}, "desktop": {"text": "📖 Máy tính", "url": "https://proxyworkbench.com/start/connect.vi.html"}, "country": {"text": "📖 Đổi quốc gia", "url": "https://proxyworkbench.com/start/choose-country.vi.html"}, "proxy": {"text": "📖 Proxy cho Telegram", "url": "https://proxyworkbench.com/start/free-telegram-proxy.vi.html"}, "help": {"text": "📖 Không hoạt động?", "url": "https://proxyworkbench.com/start/it-does-not-work.vi.html"}}, "caution": "Máy chủ miễn phí của người lạ: tránh mật khẩu, ngân hàng", "labels": {"iphone": "VPN trên iPhone", "android": "Android", "desktop": "Máy tính", "country": "Chọn quốc gia", "proxy": "Proxy cho Telegram", "help": "Không hoạt động?"}, "guide": "Hướng dẫn sử dụng", "checked": "Đã kiểm tra", "working": "Máy chủ đang hoạt động", "now": "vừa xong", "servers": "{n} máy chủ VPN", "page": "https://proxyworkbench.com/iphone.vi.html"},
  ko: {"install": "앱 설치", "share": "친구에게 알리기", "all": "모든 국가", "stale": "목록을 업데이트한 지 24시간이 넘었어요. ‘목록 업데이트’를 누르고 앱에서도 프로필을 업데이트하세요.", "lang": "ko", "guides": {"iphone": {"text": "📖 iPhone VPN", "url": "https://proxyworkbench.com/start/iphone-telegram.ko.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.ko.html"}, "desktop": {"text": "📖 컴퓨터", "url": "https://proxyworkbench.com/start/connect.ko.html"}, "country": {"text": "📖 국가 변경", "url": "https://proxyworkbench.com/start/choose-country.ko.html"}, "proxy": {"text": "📖 Telegram 프록시", "url": "https://proxyworkbench.com/start/free-telegram-proxy.ko.html"}, "help": {"text": "📖 연결이 안 되나요?", "url": "https://proxyworkbench.com/start/it-does-not-work.ko.html"}}, "caution": "무료 서버는 남이 운영해요. 비밀번호와 은행은 피하세요", "labels": {"iphone": "iPhone VPN", "android": "Android", "desktop": "컴퓨터", "country": "국가 선택", "proxy": "Telegram 프록시", "help": "연결이 안 되나요?"}, "guide": "사용 안내서", "checked": "확인 시각", "working": "작동 중인 서버", "now": "방금 전", "servers": "VPN 서버 {n}개", "page": "https://proxyworkbench.com/iphone.ko.html"},
  ur: {"install": "ایپ انسٹال کریں", "share": "دوست کو بتائیں", "all": "تمام ممالک", "stale": "فہرست 24 گھنٹے سے زیادہ پرانی ہے۔ «فہرست اپ ڈیٹ کریں» پر ٹیپ کریں اور ایپ میں پروفائل بھی اپ ڈیٹ کریں۔", "lang": "ur", "guides": {"iphone": {"text": "📖 iPhone پر VPN", "url": "https://proxyworkbench.com/start/iphone-telegram.ur.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.ur.html"}, "desktop": {"text": "📖 کمپیوٹر", "url": "https://proxyworkbench.com/start/connect.ur.html"}, "country": {"text": "📖 ملک بدلیں", "url": "https://proxyworkbench.com/start/choose-country.ur.html"}, "proxy": {"text": "📖 Telegram کے لیے پراکسی", "url": "https://proxyworkbench.com/start/free-telegram-proxy.ur.html"}, "help": {"text": "📖 کام نہیں کر رہا؟", "url": "https://proxyworkbench.com/start/it-does-not-work.ur.html"}}, "caution": "مفت سرور اجنبی چلاتے ہیں: پاس ورڈ اور بینک نہیں", "labels": {"iphone": "iPhone پر VPN", "android": "Android", "desktop": "کمپیوٹر", "country": "ملک منتخب کریں", "proxy": "Telegram کے لیے پراکسی", "help": "کام نہیں کر رہا؟"}, "guide": "صارف رہنما", "checked": "جانچ کا وقت", "working": "چلتے ہوئے سرور", "now": "ابھی ابھی", "servers": "{n} VPN سرور", "page": "https://proxyworkbench.com/iphone.ur.html"},
  bn: {"install": "অ্যাপ ইনস্টল করুন", "share": "বন্ধুকে জানান", "all": "সব দেশ", "stale": "এই তালিকা 24 ঘণ্টার বেশি পুরোনো। “তালিকা আপডেট করুন” চাপুন এবং অ্যাপে প্রোফাইল রিফ্রেশ করুন।", "lang": "bn", "guides": {"iphone": {"text": "📖 iPhone-এ VPN", "url": "https://proxyworkbench.com/start/iphone-telegram.bn.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.bn.html"}, "desktop": {"text": "📖 কম্পিউটার", "url": "https://proxyworkbench.com/start/connect.bn.html"}, "country": {"text": "📖 দেশ বদলান", "url": "https://proxyworkbench.com/start/choose-country.bn.html"}, "proxy": {"text": "📖 Telegram-এর জন্য প্রক্সি", "url": "https://proxyworkbench.com/start/free-telegram-proxy.bn.html"}, "help": {"text": "📖 কাজ করছে না?", "url": "https://proxyworkbench.com/start/it-does-not-work.bn.html"}}, "caution": "বিনামূল্যের সার্ভার অপরিচিতদের: পাসওয়ার্ড বা ব্যাংক নয়", "labels": {"iphone": "iPhone-এ VPN", "android": "Android", "desktop": "কম্পিউটার", "country": "দেশ বেছে নিন", "proxy": "Telegram-এর জন্য প্রক্সি", "help": "কাজ করছে না?"}, "guide": "ব্যবহার নির্দেশিকা", "checked": "যাচাই হয়েছে", "working": "চালু সার্ভার", "now": "এইমাত্র", "servers": "{n}টি VPN সার্ভার", "page": "https://proxyworkbench.com/iphone.bn.html"},
  uz: {"install": "Ilovani o‘rnatish", "share": "Do‘stga aytish", "all": "Barcha mamlakatlar", "stale": "Ro‘yxat yangilanganiga 24 soatdan oshdi. “Ro‘yxatni yangilash”ni bosing, keyin ilovadagi profilni ham yangilang.", "lang": "uz", "guides": {"iphone": {"text": "📖 iPhone’da VPN", "url": "https://proxyworkbench.com/start/iphone-telegram.uz.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.uz.html"}, "desktop": {"text": "📖 Kompyuter", "url": "https://proxyworkbench.com/start/connect.uz.html"}, "country": {"text": "📖 Mamlakatni almashtirish", "url": "https://proxyworkbench.com/start/choose-country.uz.html"}, "proxy": {"text": "📖 Telegram uchun proksi", "url": "https://proxyworkbench.com/start/free-telegram-proxy.uz.html"}, "help": {"text": "📖 Ishlamayaptimi?", "url": "https://proxyworkbench.com/start/it-does-not-work.uz.html"}}, "caution": "Bepul serverlar begonalarniki: parol kiritmang, bank ochmang", "labels": {"iphone": "iPhone’da VPN", "android": "Android", "desktop": "Kompyuter", "country": "Mamlakatni tanlang", "proxy": "Telegram uchun proksi", "help": "Ishlamayaptimi?"}, "guide": "Foydalanuvchi qo‘llanmasi", "checked": "Tekshirildi", "working": "Ishlayotgan serverlar", "now": "hozirgina", "servers": "{n} ta VPN serveri", "page": "https://proxyworkbench.com/iphone.uz.html"},
  kk: {"install": "Қолданбаны орнату", "share": "Досыңызға айту", "all": "Барлық елдер", "stale": "Тізімнің жаңартылғанына 24 сағаттан асты. «Тізімді жаңарту» түймесін басып, қолданбадағы профильді де жаңартыңыз.", "lang": "kk", "guides": {"iphone": {"text": "📖 iPhone-дағы VPN", "url": "https://proxyworkbench.com/start/iphone-telegram.kk.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.kk.html"}, "desktop": {"text": "📖 Компьютер", "url": "https://proxyworkbench.com/start/connect.kk.html"}, "country": {"text": "📖 Елді ауыстыру", "url": "https://proxyworkbench.com/start/choose-country.kk.html"}, "proxy": {"text": "📖 Telegram үшін прокси", "url": "https://proxyworkbench.com/start/free-telegram-proxy.kk.html"}, "help": {"text": "📖 Істемей тұр ма?", "url": "https://proxyworkbench.com/start/it-does-not-work.kk.html"}}, "caution": "Тегін серверлер бейтаныс адамдардікі: құпиясөзсіз, банксіз", "labels": {"iphone": "iPhone-дағы VPN", "android": "Android", "desktop": "Компьютер", "country": "Елді таңдаңыз", "proxy": "Telegram үшін прокси", "help": "Істемей тұр ма?"}, "guide": "Пайдаланушы нұсқаулығы", "checked": "Тексерілді", "working": "Жұмыс істейтін серверлер", "now": "жаңа ғана", "servers": "VPN серверлері: {n}", "page": "https://proxyworkbench.com/iphone.kk.html"},
  az: {"install": "Tətbiqin quraşdırılması", "share": "Dosta danış", "all": "Bütün ölkələr", "stale": "Siyahı 24 saatdan çoxdur yenilənməyib. “Siyahını yenilə” düyməsinə toxunun, sonra tətbiqdə profili də yeniləyin.", "lang": "az", "guides": {"iphone": {"text": "📖 iPhone-da VPN", "url": "https://proxyworkbench.com/start/iphone-telegram.az.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.az.html"}, "desktop": {"text": "📖 Kompüter", "url": "https://proxyworkbench.com/start/connect.az.html"}, "country": {"text": "📖 Ölkəni dəyiş", "url": "https://proxyworkbench.com/start/choose-country.az.html"}, "proxy": {"text": "📖 Telegram üçün proxy", "url": "https://proxyworkbench.com/start/free-telegram-proxy.az.html"}, "help": {"text": "📖 Alınmır?", "url": "https://proxyworkbench.com/start/it-does-not-work.az.html"}}, "caution": "Pulsuz serverlər başqalarınındır: parol yazmayın, bank açmayın", "labels": {"iphone": "iPhone-da VPN", "android": "Android", "desktop": "Kompüter", "country": "Ölkə seçin", "proxy": "Telegram üçün proxy", "help": "Alınmır?"}, "guide": "İstifadəçi təlimatı", "checked": "Yoxlanıb", "working": "İşləyən serverlər", "now": "indicə", "servers": "{n} VPN serveri", "page": "https://proxyworkbench.com/iphone.az.html"},
  my: {"install": "အက်ပ်ထည့်သွင်းရန်", "share": "သူငယ်ချင်းကို ပြောပြရန်", "all": "နိုင်ငံအားလုံး", "stale": "စာရင်းကို အပ်ဒိတ်လုပ်ထားသည်မှာ 24 နာရီကျော်ပါပြီ။ “စာရင်းကို အပ်ဒိတ်လုပ်ရန်” ကိုနှိပ်ပြီး အက်ပ်ထဲရှိ ပရိုဖိုင်ကိုလည်း အပ်ဒိတ်လုပ်ပါ။", "lang": "my", "guides": {"iphone": {"text": "📖 iPhone တွင် VPN", "url": "https://proxyworkbench.com/start/iphone-telegram.my.html"}, "android": {"text": "📖 Android", "url": "https://proxyworkbench.com/start/phone-android.my.html"}, "desktop": {"text": "📖 ကွန်ပျူတာ", "url": "https://proxyworkbench.com/start/connect.my.html"}, "country": {"text": "📖 နိုင်ငံပြောင်းရန်", "url": "https://proxyworkbench.com/start/choose-country.my.html"}, "proxy": {"text": "📖 Telegram အတွက် ပရောက်စီ", "url": "https://proxyworkbench.com/start/free-telegram-proxy.my.html"}, "help": {"text": "📖 အဆင်မပြေဘူးလား။", "url": "https://proxyworkbench.com/start/it-does-not-work.my.html"}}, "caution": "အခမဲ့ဆာဗာများကို သူစိမ်းများ လည်ပတ်သည်- စကားဝှက်၊ ဘဏ် မသုံးပါနှင့်", "labels": {"iphone": "iPhone တွင် VPN", "android": "Android", "desktop": "ကွန်ပျူတာ", "country": "နိုင်ငံတစ်ခု ရွေးပါ", "proxy": "Telegram အတွက် ပရောက်စီ", "help": "အဆင်မပြေဘူးလား။"}, "guide": "အသုံးပြုသူလမ်းညွှန်", "checked": "စစ်ဆေးပြီး", "working": "အလုပ်လုပ်သော ဆာဗာများ", "now": "ယခုလေးတင်", "servers": "VPN ဆာဗာ {n} ခု", "page": "https://proxyworkbench.com/iphone.my.html"}
};

export function makeQR(dataStr) {
  if (!dataStr) return '';
  const bytes = new TextEncoder().encode(dataStr);
  // Reed-Solomon level M tables. Each item is [block count, total codewords,
  // data codewords] for one block shape. The mobile URL is deliberately kept
  // within versions 1..10; returning an empty QR is safer than a truncated
  // code that a phone cannot decode.
  const RS = [
    [[1, 26, 16]], [[1, 44, 28]], [[1, 70, 44]], [[2, 50, 32]],
    [[2, 67, 43]], [[4, 43, 27]], [[4, 49, 31]],
    [[2, 60, 38], [2, 61, 39]], [[3, 58, 36], [2, 59, 37]],
    [[4, 69, 43], [1, 70, 44]]
  ];
  const ALIGN = [[], [6, 18], [6, 22], [6, 26], [6, 30], [6, 34],
                 [6, 22, 38], [6, 24, 42], [6, 26, 46], [6, 28, 50]];
  const countBits = version => version < 10 ? 8 : 16;
  const dataCodewords = version => RS[version - 1].reduce((sum, block) => sum + block[0] * block[2], 0);
  let version = 0;
  for (let candidate = 1; candidate <= RS.length; candidate++) {
    if (4 + countBits(candidate) + bytes.length * 8 <= dataCodewords(candidate) * 8) {
      version = candidate;
      break;
    }
  }
  if (!version) return '';
  const size = version * 4 + 17;

  const bits = [];
  const addBits = (value, count) => {
    for (let i = count - 1; i >= 0; i--) bits.push((value >>> i) & 1);
  };
  addBits(4, 4);                         // byte mode
  addBits(bytes.length, countBits(version));
  bytes.forEach(byte => addBits(byte, 8));
  const capacityBits = dataCodewords(version) * 8;
  for (let i = 0; i < 4 && bits.length < capacityBits; i++) bits.push(0);
  while (bits.length % 8) bits.push(0);
  let pad = 0xec;
  while (bits.length < capacityBits) {
    addBits(pad, 8);
    pad = pad === 0xec ? 0x11 : 0xec;
  }
  const data = [];
  for (let i = 0; i < bits.length; i += 8) {
    let byte = 0;
    for (let j = 0; j < 8; j++) byte = (byte << 1) | bits[i + j];
    data.push(byte);
  }

  const exp = new Uint8Array(512);
  const log = new Uint8Array(256);
  let x = 1;
  for (let i = 0; i < 255; i++) {
    exp[i] = x;
    exp[i + 255] = x;
    log[x] = i;
    x = (x << 1) ^ (x >= 128 ? 0x11d : 0);
  }
  const gfMul = (a, b) => (a === 0 || b === 0) ? 0 : exp[log[a] + log[b]];
  const blocks = [];
  let offset = 0;
  for (const [count, total, dataCount] of RS[version - 1]) {
    for (let i = 0; i < count; i++) {
      const block = data.slice(offset, offset + dataCount);
      offset += dataCount;
      const errorLength = total - dataCount;
      let generator = [1];
      for (let root = 0; root < errorLength; root++) {
        const next = Array(generator.length + 1).fill(0);
        for (let j = 0; j < generator.length; j++) {
          next[j] ^= gfMul(generator[j], exp[root]);
          next[j + 1] ^= generator[j];
        }
        generator = next;
      }
      generator.reverse();
      const work = [...block, ...Array(errorLength).fill(0)];
      for (let i = 0; i < block.length; i++) {
        const factor = work[i];
        if (factor) {
          for (let j = 0; j < generator.length; j++) {
            work[i + j] ^= gfMul(generator[j], factor);
          }
        }
      }
      blocks.push({data: block, error: work.slice(block.length)});
    }
  }
  const codewords = [];
  const maxData = Math.max(...blocks.map(block => block.data.length));
  const maxError = Math.max(...blocks.map(block => block.error.length));
  for (let i = 0; i < maxData; i++) {
    for (const block of blocks) if (i < block.data.length) codewords.push(block.data[i]);
  }
  for (let i = 0; i < maxError; i++) {
    for (const block of blocks) if (i < block.error.length) codewords.push(block.error[i]);
  }

  const grid = Array.from({length: size}, () => Array(size).fill(null));
  const isFunction = Array.from({length: size}, () => Array(size).fill(false));
  const setFunction = (row, column, value) => {
    grid[row][column] = Boolean(value);
    isFunction[row][column] = true;
  };
  const setFinder = (row, column) => {
    for (let dr = -1; dr <= 7; dr++) {
      for (let dc = -1; dc <= 7; dc++) {
        const r = row + dr, c = column + dc;
        if (r < 0 || r >= size || c < 0 || c >= size) continue;
        const inBox = dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6;
        const black = inBox && (dr === 0 || dr === 6 || dc === 0 || dc === 6 ||
                               (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4));
        setFunction(r, c, black);
      }
    }
  };
  setFinder(0, 0);
  setFinder(0, size - 7);
  setFinder(size - 7, 0);
  for (const row of ALIGN[version - 1]) {
    for (const column of ALIGN[version - 1]) {
      if (isFunction[row][column]) continue;
      for (let dr = -2; dr <= 2; dr++) {
        for (let dc = -2; dc <= 2; dc++) {
          setFunction(row + dr, column + dc, Math.max(Math.abs(dr), Math.abs(dc)) !== 1);
        }
      }
    }
  }
  for (let i = 8; i < size - 8; i++) {
    if (!isFunction[6][i]) setFunction(6, i, i % 2 === 0);
    if (!isFunction[i][6]) setFunction(i, 6, i % 2 === 0);
  }

  const bch = (value, polynomial, shift) => {
    const degree = number => {
      let result = 0;
      while (number) { result += 1; number >>>= 1; }
      return result;
    };
    let remainder = value << shift;
    while (degree(remainder) - degree(polynomial) >= 0) {
      remainder ^= polynomial << (degree(remainder) - degree(polynomial));
    }
    return (value << shift) | remainder;
  };
  // Error-correction level M (00), mask pattern 0.
  const format = bch(0, 0x537, 10) ^ 0x5412;
  for (let i = 0; i < 15; i++) {
    const bit = ((format >>> i) & 1) !== 0;
    if (i < 6) setFunction(i, 8, bit);
    else if (i < 8) setFunction(i + 1, 8, bit);
    else setFunction(size - 15 + i, 8, bit);
    if (i < 8) setFunction(8, size - i - 1, bit);
    else if (i < 9) setFunction(8, 15 - i, bit);
    else setFunction(8, 15 - i - 1, bit);
  }
  setFunction(size - 8, 8, true);
  if (version >= 7) {
    const versionBits = bch(version, 0x1f25, 12);
    for (let i = 0; i < 18; i++) {
      const bit = ((versionBits >>> i) & 1) !== 0;
      setFunction(Math.floor(i / 3), i % 3 + size - 11, bit);
      setFunction(i % 3 + size - 11, Math.floor(i / 3), bit);
    }
  }

  let bitIndex = 0;
  let upward = true;
  for (let right = size - 1; right > 0; right -= 2) {
    if (right === 6) right -= 1;
    for (let vertical = 0; vertical < size; vertical++) {
      const row = upward ? size - 1 - vertical : vertical;
      for (let column = right; column >= right - 1; column--) {
        if (isFunction[row][column]) continue;
        let dark = bitIndex < codewords.length * 8 &&
          ((codewords[bitIndex >> 3] >>> (7 - (bitIndex & 7))) & 1) !== 0;
        if ((row + column) % 2 === 0) dark = !dark; // mask 000
        grid[row][column] = dark;
        isFunction[row][column] = true;
        bitIndex++;
      }
    }
    upward = !upward;
  }

  return grid;
}
