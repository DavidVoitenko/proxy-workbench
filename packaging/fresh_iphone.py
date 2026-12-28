"""Build auto-switching iPhone profiles (iphone.json, iphone.yaml, per-country) inside a `servers` folder.

    python packaging/fresh_iphone.py --dir DIR

Reads `reliable.txt`, `fresh.txt` and `servers/<CC>.txt` in DIR with no network calls
and writes compact, size-bounded sing-box and Clash/Mihomo profiles.
The optional Groups links are servers/iphone.<lang>.{json,yaml} in the snapshot.
The old URLs stay independent of rule downloads and extra country probes.
"""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
import zlib

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import fresh_quality  # noqa: E402
from proxy_workbench.base.licences import UNICODE  # noqa: E402
from proxy_workbench.unblock.connection.pins import dial_hosts  # noqa: E402
from proxy_workbench.unblock.nodes import links, model, public_nodes  # noqa: E402
from proxy_workbench.unblock.sharing import iphone_profiles  # noqa: E402


# Country and double protection follow Android proxies_country and the site double.label.
_FIELDS = 'country fastest same direct ai video music games ads show hide banks vpn double off on'.split()
_WORDS = {
    'en': ('Country', 'Fastest', 'Same as all', 'Direct · site sees your IP', 'ChatGPT and other AI', 'Movies and video', 'Music', 'Games',
            'Ads and tracking', 'Show', 'Block', 'Banks and shops', 'Via VPN', 'Double protection', 'Off', 'On'),
    'ru': ('Страна', 'Самая быстрая', 'Как всё', 'Напрямую · сайт увидит ваш адрес', 'ChatGPT и другие ИИ', 'Фильмы и видео', 'Музыка', 'Игры',
            'Реклама и слежка', 'Показывать', 'Убирать', 'Банки и магазины', 'Через VPN', 'Двойная защита', 'Выключена', 'Включена'),
    'ar': ('البلد', 'الأسرع', 'مثل الجميع', 'مباشر · يرى الموقع عنوان IP', 'ChatGPT وذكاء اصطناعي آخر', 'أفلام وفيديو', 'موسيقى', 'ألعاب',
            'الإعلانات والتتبع', 'إظهار', 'حجب', 'بنوك ومتاجر', 'عبر VPN', 'حماية مزدوجة', 'إيقاف', 'تشغيل'),
    'az': ('Ölkə', 'Ən sürətli', 'Hamısı kimi', 'Birbaşa · sayt IP ünvanınızı görür', 'ChatGPT və digər süni intellekt', 'Film və video', 'Musiqi', 'Oyunlar',
            'Reklam və izləmə', 'Göstər', 'Blokla', 'Banklar və mağazalar', 'VPN ilə', 'İkiqat qoruma', 'Sönülü', 'Açıq'),
    'bn': ('দেশ', 'সবচেয়ে দ্রুত', 'সবার মতো', 'সরাসরি · সাইট আপনার IP দেখবে', 'ChatGPT ও অন্যান্য AI', 'সিনেমা ও ভিডিও', 'গান', 'গেম',
            'বিজ্ঞাপন ও ট্র্যাকিং', 'দেখান', 'আটকান', 'ব্যাংক ও দোকান', 'VPN দিয়ে', 'দ্বৈত সুরক্ষা', 'বন্ধ', 'চালু'),
    'de': ('Land', 'Am schnellsten', 'Wie alle', 'Direkt · Website sieht deine IP', 'ChatGPT und andere KI', 'Filme und Videos', 'Musik', 'Spiele',
            'Werbung und Tracking', 'Anzeigen', 'Blockieren', 'Banken und Shops', 'Über VPN', 'Doppelter Schutz', 'Aus', 'Ein'),
    'es': ('País', 'El más rápido', 'Como todos', 'Directo · el sitio ve tu IP', 'ChatGPT y otras IA', 'Películas y vídeos', 'Música', 'Juegos',
            'Anuncios y rastreo', 'Mostrar', 'Bloquear', 'Bancos y tiendas', 'Por VPN', 'Doble protección', 'Desactivada', 'Activada'),
    'fa': ('کشور', 'سریع\u200cترین', 'مثل همه', 'مستقیم · سایت IP شما را می\u200cبیند', 'ChatGPT و دیگر هوش\u200cهای مصنوعی', 'فیلم و ویدیو', 'موسیقی', 'بازی\u200cها',
            'تبلیغات و ردیابی', 'نمایش', 'مسدود کردن', 'بانک\u200cها و فروشگاه\u200cها', 'از طریق VPN', 'محافظت دوگانه', 'خاموش', 'روشن'),
    'fr': ('Pays', 'Le plus rapide', 'Comme les autres', 'Direct · le site voit votre IP', 'ChatGPT et autres IA', 'Films et vidéos', 'Musique', 'Jeux',
            'Publicité et suivi', 'Afficher', 'Bloquer', 'Banques et boutiques', 'Via VPN', 'Double protection', 'Désactivée', 'Activée'),
    'hi': ('देश', 'सबसे तेज़', 'बाकी की तरह', 'सीधे · साइट को आपका IP दिखेगा', 'ChatGPT और अन्य AI', 'फ़िल्में और वीडियो', 'संगीत', 'गेम',
            'विज्ञापन और ट्रैकिंग', 'दिखाएँ', 'रोकें', 'बैंक और दुकानें', 'VPN से', 'दोहरी सुरक्षा', 'बंद', 'चालू'),
    'id': ('Negara', 'Tercepat', 'Seperti lainnya', 'Langsung · situs melihat IP Anda', 'ChatGPT dan AI lainnya', 'Film dan video', 'Musik', 'Gim',
            'Iklan dan pelacakan', 'Tampilkan', 'Blokir', 'Bank dan toko', 'Lewat VPN', 'Perlindungan ganda', 'Mati', 'Aktif'),
    'it': ('Paese', 'Più veloce', 'Come gli altri', 'Diretto · il sito vede il tuo IP', 'ChatGPT e altre IA', 'Film e video', 'Musica', 'Giochi',
            'Pubblicità e tracciamento', 'Mostra', 'Blocca', 'Banche e negozi', 'Tramite VPN', 'Doppia protezione', 'Disattivata', 'Attivata'),
    'ja': ('国', '最速', '全体と同じ', '直接接続 · サイトに自分のIPが見えます', 'ChatGPT などの AI', '映画と動画', '音楽', 'ゲーム',
            '広告と追跡', '表示', 'ブロック', '銀行とショップ', 'VPN 経由', '二重保護', 'オフ', 'オン'),
    'kk': ('Ел', 'Ең жылдам', 'Барлығы сияқты', 'Тікелей · сайт IP мекенжайыңызды көреді', 'ChatGPT және басқа ЖИ', 'Фильмдер мен бейнелер', 'Музыка', 'Ойындар',
            'Жарнама және бақылау', 'Көрсету', 'Бұғаттау', 'Банктер мен дүкендер', 'VPN арқылы', 'Қос қорғаныс', 'Өшірулі', 'Қосулы'),
    'ko': ('국가', '가장 빠른 곳', '전체와 동일', '직접 연결 · 사이트에 내 IP 표시', 'ChatGPT 및 기타 AI', '영화 및 동영상', '음악', '게임',
            '광고 및 추적', '표시', '차단', '은행 및 쇼핑', 'VPN 사용', '이중 보호', '꺼짐', '켜짐'),
    'my': ('နိုင်ငံ', 'အမြန်ဆုံး', 'အားလုံးကဲ့သို့', 'တိုက်ရိုက် · ဆိုက်က သင့် IP ကိုမြင်မည်', 'ChatGPT နှင့် အခြား AI', 'ရုပ်ရှင်နှင့် ဗီဒီယို', 'ဂီတ', 'ဂိမ်းများ',
            'ကြော်ငြာနှင့် ခြေရာခံခြင်း', 'ပြပါ', 'ပိတ်ပင်ပါ', 'ဘဏ်နှင့် ဆိုင်များ', 'VPN မှတစ်ဆင့်', 'နှစ်ဆကာကွယ်မှု', 'ပိတ်', 'ဖွင့်'),
    'pl': ('Kraj', 'Najszybszy', 'Jak pozostałe', 'Bezpośrednio · strona widzi Twój IP', 'ChatGPT i inne AI', 'Filmy i wideo', 'Muzyka', 'Gry',
            'Reklamy i śledzenie', 'Pokazuj', 'Blokuj', 'Banki i sklepy', 'Przez VPN', 'Podwójna ochrona', 'Wyłączona', 'Włączona'),
    'pt': ('País', 'Mais rápido', 'Como os outros', 'Direto · o site vê seu IP', 'ChatGPT e outras IA', 'Filmes e vídeos', 'Música', 'Jogos',
            'Anúncios e rastreamento', 'Mostrar', 'Bloquear', 'Bancos e lojas', 'Por VPN', 'Dupla proteção', 'Desativada', 'Ativada'),
    'tr': ('Ülke', 'En hızlı', 'Diğerleri gibi', 'Doğrudan · site IP adresinizi görür', 'ChatGPT ve diğer yapay zekâlar', 'Filmler ve videolar', 'Müzik', 'Oyunlar',
            'Reklam ve izleme', 'Göster', 'Engelle', 'Bankalar ve mağazalar', 'VPN ile', 'Çift koruma', 'Kapalı', 'Açık'),
    'uk': ('Країна', 'Найшвидша', 'Як усі', 'Напряму · сайт побачить вашу IP-адресу', 'ChatGPT та інші ШІ', 'Фільми й відео', 'Музика', 'Ігри',
            'Реклама й стеження', 'Показувати', 'Блокувати', 'Банки й магазини', 'Через VPN', 'Подвійний захист', 'Вимкнено', 'Увімкнено'),
    'ur': ('ملک', 'سب سے تیز', 'سب کی طرح', 'براہ راست · سائٹ آپ کا IP دیکھے گی', 'ChatGPT اور دیگر AI', 'فلمیں اور ویڈیو', 'موسیقی', 'گیمز',
            'اشتہارات اور نگرانی', 'دکھائیں', 'روکیں', 'بینک اور دکانیں', 'VPN کے ذریعے', 'دوہری حفاظت', 'بند', 'چالو'),
    'uz': ('Mamlakat', 'Eng tez', 'Hamma kabi', 'Bevosita · sayt IP manzilingizni koʻradi', 'ChatGPT va boshqa sunʼiy intellekt', 'Filmlar va video', 'Musiqa', 'Oʻyinlar',
            'Reklama va kuzatuv', 'Koʻrsatish', 'Bloklash', 'Banklar va doʻkonlar', 'VPN orqali', 'Ikki karra himoya', 'Oʻchiq', 'Yoqilgan'),
    'vi': ('Quốc gia', 'Nhanh nhất', 'Như các trang khác', 'Trực tiếp · trang web thấy IP của bạn', 'ChatGPT và AI khác', 'Phim và video', 'Nhạc', 'Trò chơi',
            'Quảng cáo và theo dõi', 'Hiện', 'Chặn', 'Ngân hàng và cửa hàng', 'Qua VPN', 'Bảo vệ hai lớp', 'Tắt', 'Bật'),
    'zh-CN': ('国家/地区', '最快', '跟随全局', '直连 · 网站能看到你的 IP', 'ChatGPT 和其他 AI', '电影和视频', '音乐', '游戏',
               '广告和跟踪', '显示', '拦截', '银行和商店', '通过 VPN', '双重保护', '关闭', '开启'),
}
LABELS = {lang: dict(zip(_FIELDS, labels, strict=True)) for lang, labels in _WORDS.items()}


# Unicode CLDR 49.0 (Unicode-3.0, see base/licences.py and iphone.LICENSE).
# Offline snapshot of Intl.DisplayNames(type="region") for fresh_servers.COUNTRY_NAMES.
_REGION_LANGS = 'en ru ar az bn de es fa fr hi id it ja kk ko my pl pt tr uk ur uz vi zh-CN'.split()
_REGIONS = {
    'AD': 'Andorra|Андорра|أندورا|Andorra|আন্ডোরা|Andorra|Andorra|آندورا|Andorre|एंडोरा|Andorra|Andorra|アンドラ|Андорра|안도라|အန်ဒိုရာ|Andora|Andorra|Andorra|Андорра|انڈورا|Andorra|Andorra|安道尔',
    'AE': 'United Arab Emirates|ОАЭ|الإمارات العربية المتحدة|Birləşmiş Ərəb Əmirlikləri|সংযুক্ত আরব আমিরাত|Vereinigte Arabische Emirate|Emiratos Árabes Unidos|امارات متحدهٔ عربی|Émirats arabes unis|संयुक्त अरब अमीरात|Uni Emirat Arab|Emirati Arabi Uniti|アラブ首長国連邦|Біріккен Араб Әмірліктері|아랍에미리트|ယူအေအီး|Zjednoczone Emiraty Arabskie|Emirados Árabes Unidos|Birleşik Arap Emirlikleri|Обʼєднані Арабські Емірати|متحدہ عرب امارات|Birlashgan Arab Amirliklari|Các Tiểu Vương quốc Ả Rập Thống nhất|阿拉伯联合酋长国',
    'AF': 'Afghanistan|Афганистан|أفغانستان|Əfqanıstan|আফগানিস্তান|Afghanistan|Afganistán|افغانستان|Afghanistan|अफ़गानिस्तान|Afganistan|Afghanistan|アフガニスタン|Ауғанстан|아프가니스탄|အာဖဂန်နစ္စတန်|Afganistan|Afeganistão|Afganistan|Афганістан|افغانستان|Afgʻoniston|Afghanistan|阿富汗',
    'AG': 'Antigua & Barbuda|Антигуа и Барбуда|أنتيغوا وبربودا|Antiqua və Barbuda|অ্যান্টিগুয়া ও বারবুডা|Antigua und Barbuda|Antigua y Barbuda|آنتیگوا و باربودا|Antigua-et-Barbuda|एंटिगुआ और बरबुडा|Antigua dan Barbuda|Antigua e Barbuda|アンティグア・バーブーダ|Антигуа және Барбуда|앤티가 바부다|အန်တီဂွါနှင့် ဘာဘူဒါ|Antigua i Barbuda|Antígua e Barbuda|Antigua ve Barbuda|Антигуа і Барбуда|انٹیگوا اور باربودا|Antigua va Barbuda|Antigua và Barbuda|安提瓜和巴布达',
    'AI': 'Anguilla|Ангилья|أنغويلا|Angilya|অ্যাঙ্গুইলা|Anguilla|Anguila|آنگویلا|Anguilla|एंग्विला|Anguilla|Anguilla|アンギラ|Ангилья|앵귈라|အန်ဂီလာ|Anguilla|Anguila|Anguilla|Ангілья|انگوئیلا|Angilya|Anguilla|安圭拉',
    'AL': 'Albania|Албания|ألبانيا|Albaniya|আলবেনিয়া|Albanien|Albania|آلبانی|Albanie|अल्बानिया|Albania|Albania|アルバニア|Албания|알바니아|အယ်လ်ဘေးနီးယား|Albania|Albânia|Arnavutluk|Албанія|البانیہ|Albaniya|Albania|阿尔巴尼亚',
    'AM': 'Armenia|Армения|أرمينيا|Ermənistan|আর্মেনিয়া|Armenien|Armenia|ارمنستان|Arménie|आर्मेनिया|Armenia|Armenia|アルメニア|Армения|아르메니아|အာမေးနီးယား|Armenia|Armênia|Ermenistan|Вірменія|آرمینیا|Armaniston|Armenia|亚美尼亚',
    'AO': 'Angola|Ангола|أنغولا|Anqola|অ্যাঙ্গোলা|Angola|Angola|آنگولا|Angola|अंगोला|Angola|Angola|アンゴラ|Ангола|앙골라|အန်ဂိုလာ|Angola|Angola|Angola|Ангола|انگولا|Angola|Angola|安哥拉',
    'AQ': 'Antarctica|Антарктида|أنتاركتيكا|Antarktika|অ্যান্টার্কটিকা|Antarktis|Antártida|جنوبگان|Antarctique|अंटार्कटिका|Antarktika|Antartide|南極|Антарктида|남극 대륙|အန္တာတိက|Antarktyda|Antártida|Antarktika|Антарктика|انٹارکٹیکا|Antarktida|Nam Cực|南极洲',
    'AR': 'Argentina|Аргентина|الأرجنتين|Argentina|আর্জেন্টিনা|Argentinien|Argentina|آرژانتین|Argentine|अर्जेंटीना|Argentina|Argentina|アルゼンチン|Аргентина|아르헨티나|အာဂျင်တီးနား|Argentyna|Argentina|Arjantin|Аргентина|ارجنٹینا|Argentina|Argentina|阿根廷',
    'AS': 'American Samoa|Американское Самоа|ساموا الأمريكية|Amerika Samoası|আমেরিকান সামোয়া|Amerikanisch-Samoa|Samoa Americana|ساموآی امریکا|Samoa américaines|अमेरिकी समोआ|Samoa Amerika|Samoa Americane|米領サモア|Америкалық Самоа|아메리칸 사모아|အမေရိကန် ဆမိုးအား|Samoa Amerykańskie|Samoa Americana|Amerikan Samoası|Американське Самоа|امریکی ساموآ|Amerika Samoasi|Samoa thuộc Mỹ|美属萨摩亚',
    'AT': 'Austria|Австрия|النمسا|Avstriya|অস্ট্রিয়া|Österreich|Austria|اتریش|Autriche|ऑस्ट्रिया|Austria|Austria|オーストリア|Аустрия|오스트리아|ဩစတြီးယား|Austria|Áustria|Avusturya|Австрія|آسٹریا|Avstriya|Áo|奥地利',
    'AU': 'Australia|Австралия|أستراليا|Avstraliya|অস্ট্রেলিয়া|Australien|Australia|استرالیا|Australie|ऑस्ट्रेलिया|Australia|Australia|オーストラリア|Аустралия|오스트레일리아|ဩစတြေးလျ|Australia|Austrália|Avustralya|Австралія|آسٹریلیا|Avstraliya|Úc|澳大利亚',
    'AW': 'Aruba|Аруба|أروبا|Aruba|আরুবা|Aruba|Aruba|آروبا|Aruba|अरूबा|Aruba|Aruba|アルバ|Аруба|아루바|အာရူးဗား|Aruba|Aruba|Aruba|Аруба|اروبا|Aruba|Aruba|阿鲁巴',
    'AX': 'Åland Islands|Аландские о-ва|جزر آلاند|Aland adaları|অলান্ড দ্বীপপুঞ্জ|Ålandinseln|Islas Aland|جزایر آلاند|Îles Åland|एलैंड द्वीपसमूह|Kepulauan Aland|Isole Åland|オーランド諸島|Аланд аралдары|올란드 제도|အာလန်ကျွန်း|Wyspy Alandzkie|Ilhas Aland|Åland Adaları|Аландські Острови|آلینڈ آئلینڈز|Aland orollari|Quần đảo Åland|奥兰群岛',
    'AZ': 'Azerbaijan|Азербайджан|أذربيجان|Azərbaycan|আজারবাইজান|Aserbaidschan|Azerbaiyán|جمهوری آذربایجان|Azerbaïdjan|अज़रबैजान|Azerbaijan|Azerbaigian|アゼルバイジャン|Әзірбайжан|아제르바이잔|အဇာဘိုင်ဂျန်|Azerbejdżan|Azerbaijão|Azerbaycan|Азербайджан|آذربائیجان|Ozarbayjon|Azerbaijan|阿塞拜疆',
    'BA': 'Bosnia & Herzegovina|Босния и Герцеговина|البوسنة والهرسك|Bosniya və Herseqovina|বসনিয়া ও হার্জেগোভিনা|Bosnien und Herzegowina|Bosnia y Herzegovina|بوسنی و هرزگوین|Bosnie-Herzégovine|बोस्निया और हर्ज़ेगोविना|Bosnia dan Herzegovina|Bosnia ed Erzegovina|ボスニア・ヘルツェゴビナ|Босния және Герцеговина|보스니아 헤르체고비나|ဘော့စနီးယားနှင့် ဟာဇီဂိုဗီနား|Bośnia i Hercegowina|Bósnia e Herzegovina|Bosna-Hersek|Боснія і Герцеговина|بوسنیا اور ہرزیگووینا|Bosniya va Gertsegovina|Bosnia và Herzegovina|波斯尼亚和黑塞哥维那',
    'BB': 'Barbados|Барбадос|بربادوس|Barbados|বার্বাডোজ|Barbados|Barbados|باربادوس|Barbade|बारबाडोस|Barbados|Barbados|バルバドス|Барбадос|바베이도스|ဘာဘေးဒိုးစ်|Barbados|Barbados|Barbados|Барбадос|بارباڈوس|Barbados|Barbados|巴巴多斯',
    'BD': 'Bangladesh|Бангладеш|بنغلاديش|Banqladeş|বাংলাদেশ|Bangladesch|Bangladés|بنگلادش|Bangladesh|बांग्लादेश|Bangladesh|Bangladesh|バングラデシュ|Бангладеш|방글라데시|ဘင်္ဂလားဒေ့ရှ်|Bangladesz|Bangladesh|Bangladeş|Бангладеш|بنگلہ دیش|Bangladesh|Bangladesh|孟加拉国',
    'BE': 'Belgium|Бельгия|بلجيكا|Belçika|বেলজিয়াম|Belgien|Bélgica|بلژیک|Belgique|बेल्जियम|Belgia|Belgio|ベルギー|Бельгия|벨기에|ဘယ်လ်ဂျီယမ်|Belgia|Bélgica|Belçika|Бельгія|بیلجیم|Belgiya|Bỉ|比利时',
    'BF': 'Burkina Faso|Буркина-Фасо|بوركينا فاسو|Burkina Faso|বুরকিনা ফাসো|Burkina Faso|Burkina Faso|بورکینافاسو|Burkina Faso|बुर्किना फ़ासो|Burkina Faso|Burkina Faso|ブルキナファソ|Буркина-Фасо|부르키나파소|ဘာကီးနား ဖားဆို|Burkina Faso|Burquina Faso|Burkina Faso|Буркіна-Фасо|برکینا فاسو|Burkina-Faso|Burkina Faso|布基纳法索',
    'BG': 'Bulgaria|Болгария|بلغاريا|Bolqarıstan|বুলগেরিয়া|Bulgarien|Bulgaria|بلغارستان|Bulgarie|बुल्गारिया|Bulgaria|Bulgaria|ブルガリア|Болгария|불가리아|ဘူလ်ဂေးရီးယား|Bułgaria|Bulgária|Bulgaristan|Болгарія|بلغاریہ|Bolgariya|Bulgaria|保加利亚',
    'BH': 'Bahrain|Бахрейн|البحرين|Bəhreyn|বাহারিন|Bahrain|Baréin|بحرین|Bahreïn|बहरीन|Bahrain|Bahrein|バーレーン|Бахрейн|바레인|ဘာရိန်း|Bahrajn|Barein|Bahreyn|Бахрейн|بحرین|Bahrayn|Bahrain|巴林',
    'BI': 'Burundi|Бурунди|بوروندي|Burundi|বুরুন্ডি|Burundi|Burundi|بوروندی|Burundi|बुरुंडी|Burundi|Burundi|ブルンジ|Бурунди|부룬디|ဘူရွန်ဒီ|Burundi|Burundi|Burundi|Бурунді|برونڈی|Burundi|Burundi|布隆迪',
    'BJ': 'Benin|Бенин|بنين|Benin|বেনিন|Benin|Benín|بنین|Bénin|बेनिन|Benin|Benin|ベナン|Бенин|베냉|ဘီနင်|Benin|Benin|Benin|Бенін|بینن|Benin|Benin|贝宁',
    'BL': 'St. Barthélemy|Сен-Бартелеми|سان بارتليمي|Sent-Bartelemi|সেন্ট বার্থেলেমি|St. Barthélemy|San Bartolomé|سن بارتلمی|Saint-Barthélemy|सेंट बार्थेलेमी|Saint Barthélemy|Saint-Barthélemy|サン・バルテルミー|Сен-Бартелеми|생바르텔레미|စိန့်ဘာသယ်လ်မီ|Saint-Barthélemy|São Bartolomeu|Saint Barthelemy|Сен-Бартелемі|سینٹ برتھلیمی|Sen-Bartelemi|St. Barthélemy|圣巴泰勒米',
    'BM': 'Bermuda|Бермудские о-ва|برمودا|Bermud adaları|বারমুডা|Bermuda|Bermudas|برمودا|Bermudes|बरमूडा|Bermuda|Bermuda|バミューダ|Бермуд аралдары|버뮤다|ဘာမြူဒါ|Bermudy|Bermudas|Bermuda|Бермудські Острови|برمودا|Bermuda orollari|Bermuda|百慕大',
    'BN': 'Brunei|Бруней|بروناي|Bruney|ব্রুনেই|Brunei Darussalam|Brunéi|برونئی|Brunei|ब्रूनेई|Brunei Darussalam|Brunei|ブルネイ|Бруней|브루나이|ဘရူနိုင်း|Brunei|Brunei|Brunei|Бруней|برونائی|Bruney|Brunei|文莱',
    'BO': 'Bolivia|Боливия|بوليفيا|Boliviya|বলিভিয়া|Bolivien|Bolivia|بولیوی|Bolivie|बोलीविया|Bolivia|Bolivia|ボリビア|Боливия|볼리비아|ဘိုလီးဗီးယား|Boliwia|Bolívia|Bolivya|Болівія|بولیویا|Boliviya|Bolivia|玻利维亚',
    'BQ': 'Caribbean Netherlands|Бонэйр, Синт-Эстатиус и Саба|هولندا الكاريبية|Karib Niderlandı|ক্যারিবিয়ান নেদারল্যান্ডস|Karibische Niederlande|Caribe neerlandés|جزایر کارائیب هلند|Pays-Bas caribéens|कैरिबियन नीदरलैंड|Belanda Karibia|Caraibi Olandesi|オランダ領カリブ|Бонэйр, Синт-Эстатиус және Саба|네덜란드령 카리브|ကာရစ်ဘီယံ နယ်သာလန်|Niderlandy Karaibskie|Países Baixos Caribenhos|Karayip Hollandası|Карибські Нідерланди|کریبیائی نیدرلینڈز|Boneyr, Sint-Estatius va Saba|Ca-ri-bê Hà Lan|荷属加勒比区',
    'BR': 'Brazil|Бразилия|البرازيل|Braziliya|ব্রাজিল|Brasilien|Brasil|برزیل|Brésil|ब्राज़ील|Brasil|Brasile|ブラジル|Бразилия|브라질|ဘရာဇီး|Brazylia|Brasil|Brezilya|Бразилія|برازیل|Braziliya|Brazil|巴西',
    'BS': 'Bahamas|Багамы|جزر البهاما|Baham adaları|বাহামা দ্বীপপুঞ্জ|Bahamas|Bahamas|باهاما|Bahamas|बहामास|Bahama|Bahamas|バハマ|Багам аралдары|바하마|ဘဟားမား|Bahamy|Bahamas|Bahamalar|Багамські Острови|بہاماس|Bagama orollari|Bahamas|巴哈马',
    'BT': 'Bhutan|Бутан|بوتان|Butan|ভুটান|Bhutan|Bután|بوتان|Bhoutan|भूटान|Bhutan|Bhutan|ブータン|Бутан|부탄|ဘူတန်|Bhutan|Butão|Butan|Бутан|بھوٹان|Butan|Bhutan|不丹',
    'BV': 'Bouvet Island|о-в Буве|جزيرة بوفيه|Buve adası|বোভেট দ্বীপ|Bouvetinsel|Isla Bouvet|جزیرهٔ بووه|Île Bouvet|बोवेत द्वीप|Pulau Bouvet|Isola Bouvet|ブーベ島|Буве аралы|부베섬|ဘူဗက်ကျွန်း|Wyspa Bouveta|Ilha Bouvet|Bouvet Adası|Острів Буве|بؤویٹ آئلینڈ|Buve oroli|Đảo Bouvet|布韦岛',
    'BW': 'Botswana|Ботсвана|بوتسوانا|Botsvana|বতসোয়ানা|Botsuana|Botsuana|بوتسوانا|Botswana|बोत्स्वाना|Botswana|Botswana|ボツワナ|Ботсвана|보츠와나|ဘော့ဆွာနာ|Botswana|Botsuana|Botsvana|Ботсвана|بوتسوانا|Botsvana|Botswana|博茨瓦纳',
    'BY': 'Belarus|Беларусь|بيلاروس|Belarus|বেলারুশ|Belarus|Bielorrusia|بلاروس|Biélorussie|बेलारूस|Belarus|Bielorussia|ベラルーシ|Беларусь|벨라루스|ဘီလာရုစ်|Białoruś|Bielorrússia|Belarus|Білорусь|بیلاروس|Belarus|Belarus|白俄罗斯',
    'BZ': 'Belize|Белиз|بليز|Beliz|বেলিজ|Belize|Belice|بلیز|Belize|बेलीज़|Belize|Belize|ベリーズ|Белиз|벨리즈|ဘလိဇ်|Belize|Belize|Belize|Беліз|بیلائز|Beliz|Belize|伯利兹',
    'CA': 'Canada|Канада|كندا|Kanada|কানাডা|Kanada|Canadá|کانادا|Canada|कनाडा|Kanada|Canada|カナダ|Канада|캐나다|ကနေဒါ|Kanada|Canadá|Kanada|Канада|کینیڈا|Kanada|Canada|加拿大',
    'CC': 'Cocos (Keeling) Islands|Кокосовые о-ва|جزر كوكوس (كيلينغ)|Kokos (Kilinq) adaları|কোকোস (কিলিং) দ্বীপপুঞ্জ|Kokosinseln|Islas Cocos|جزایر کوکوس|Îles Cocos|कोकोस (कीलिंग) द्वीपसमूह|Kepulauan Cocos (Keeling)|Isole Cocos (Keeling)|ココス(キーリング)諸島|Кокос (Килинг) аралдары|코코스 제도|ကိုကိုးကျွန်း|Wyspy Kokosowe|Ilhas Cocos (Keeling)|Cocos (Keeling) Adaları|Кокосові (Кілінг) Острови|کوکوس (کیلنگ) جزائر|Kokos (Kiling) orollari|Quần đảo Cocos (Keeling)|科科斯（基林）群岛',
    'CD': 'Congo - Kinshasa|Конго - Киншаса|الكونغو - كينشاسا|Konqo - Kinşasa|কঙ্গো-কিনশাসা|Kongo-Kinshasa|República Democrática del Congo|کنگو - کینشاسا|Congo-Kinshasa|कांगो - किंशासा|Kongo - Kinshasa|Congo - Kinshasa|コンゴ民主共和国(キンシャサ)|Конго|콩고-킨샤사|ကွန်ဂို|Demokratyczna Republika Konga|Congo - Kinshasa|Kongo - Kinşasa|Конго – Кіншаса|کانگو - کنشاسا|Kongo – Kinshasa|Congo - Kinshasa|刚果（金）',
    'CF': 'Central African Republic|Центрально-Африканская Республика|جمهورية أفريقيا الوسطى|Mərkəzi Afrika Respublikası|মধ্য আফ্রিকান প্রজাতন্ত্র|Zentralafrikanische Republik|República Centroafricana|جمهوری افریقای مرکزی|République centrafricaine|मध्य अफ़्रीकी गणराज्य|Republik Afrika Tengah|Repubblica Centrafricana|中央アフリカ共和国|Орталық Африка Республикасы|중앙 아프리카 공화국|ဗဟို အာဖရိက ပြည်ထောင်စု|Republika Środkowoafrykańska|República Centro-Africana|Orta Afrika Cumhuriyeti|Центральноафриканська Республіка|وسط افریقی جمہوریہ|Markaziy Afrika Respublikasi|Cộng hòa Trung Phi|中非共和国',
    'CG': 'Congo - Brazzaville|Конго - Браззавиль|الكونغو - برازافيل|Konqo - Brazzavil|কঙ্গো - ব্রাজাভিল|Kongo-Brazzaville|Congo|کنگو - برازویل|Congo-Brazzaville|कांगो – ब्राज़ाविल|Kongo - Brazzaville|Congo-Brazzaville|コンゴ共和国(ブラザビル)|Конго-Браззавиль Республикасы|콩고-브라자빌|ကွန်ဂို-ဘရာဇာဗီးလ်|Kongo|República do Congo|Kongo - Brazavil|Конго – Браззавіль|کانگو - برازاویلے|Kongo – Brazzavil|Congo - Brazzaville|刚果（布）',
    'CH': 'Switzerland|Швейцария|سويسرا|İsveçrə|সুইজারল্যান্ড|Schweiz|Suiza|سوئیس|Suisse|स्विट्ज़रलैंड|Swiss|Svizzera|スイス|Швейцария|스위스|ဆွစ်ဇာလန်|Szwajcaria|Suíça|İsviçre|Швейцарія|سوئٹزر لینڈ|Shveytsariya|Thụy Sĩ|瑞士',
    'CI': 'Côte d’Ivoire|Кот-д’Ивуар|ساحل العاج|Kotd’ivuar|কোট ডি‘আইভোর|Côte d’Ivoire|Côte d’Ivoire|ساحل عاج|Côte d’Ivoire|कोत दिवुआर|Côte d’Ivoire|Costa d’Avorio|コートジボワール|Кот-д’Ивуар|코트디부아르|ကို့တ် ဒီဗွာ|Côte d’Ivoire|Costa do Marfim|Côte d’Ivoire|Кот-дʼІвуар|کوٹ ڈی آئیوری|Kot-d’Ivuar|Côte d’Ivoire|科特迪瓦',
    'CK': 'Cook Islands|о-ва Кука|جزر كوك|Kuk adaları|কুক দ্বীপপুঞ্জ|Cookinseln|Islas Cook|جزایر کوک|Îles Cook|कुक द्वीपसमूह|Kepulauan Cook|Isole Cook|クック諸島|Кук аралдары|쿡 제도|ကွတ် ကျွန်းစု|Wyspy Cooka|Ilhas Cook|Cook Adaları|Острови Кука|کک آئلینڈز|Kuk orollari|Quần đảo Cook|库克群岛',
    'CL': 'Chile|Чили|تشيلي|Çili|চিলি|Chile|Chile|شیلی|Chili|चिली|Cile|Cile|チリ|Чили|칠레|ချီလီ|Chile|Chile|Şili|Чилі|چلی|Chili|Chile|智利',
    'CM': 'Cameroon|Камерун|الكاميرون|Kamerun|ক্যামেরুন|Kamerun|Camerún|کامرون|Cameroun|कैमरून|Kamerun|Camerun|カメルーン|Камерун|카메룬|ကင်မရွန်း|Kamerun|Camarões|Kamerun|Камерун|کیمرون|Kamerun|Cameroon|喀麦隆',
    'CN': 'China|Китай|الصين|Çin|চীন|China|China|چین|Chine|चीन|Tiongkok|Cina|中国|Қытай|중국|တရုတ်|Chiny|China|Çin|Китай|چین|Xitoy|Trung Quốc|中国',
    'CO': 'Colombia|Колумбия|كولومبيا|Kolumbiya|কলম্বিয়া|Kolumbien|Colombia|کلمبیا|Colombie|कोलंबिया|Kolombia|Colombia|コロンビア|Колумбия|콜롬비아|ကိုလံဘီယာ|Kolumbia|Colômbia|Kolombiya|Колумбія|کولمبیا|Kolumbiya|Colombia|哥伦比亚',
    'CR': 'Costa Rica|Коста-Рика|كوستاريكا|Kosta Rika|কোস্টারিকা|Costa Rica|Costa Rica|کاستاریکا|Costa Rica|कोस्टारिका|Kosta Rika|Costa Rica|コスタリカ|Коста-Рика|코스타리카|ကို့စ်တာရီကာ|Kostaryka|Costa Rica|Kosta Rika|Коста-Рика|کوسٹا ریکا|Kosta-Rika|Costa Rica|哥斯达黎加',
    'CU': 'Cuba|Куба|كوبا|Kuba|কিউবা|Kuba|Cuba|کوبا|Cuba|क्यूबा|Kuba|Cuba|キューバ|Куба|쿠바|ကျူးဘား|Kuba|Cuba|Küba|Куба|کیوبا|Kuba|Cuba|古巴',
    'CV': 'Cape Verde|Кабо-Верде|الرأس الأخضر|Kabo-Verde|কেপ ভার্দে|Cabo Verde|Cabo Verde|کیپ\u200cورد|Cap-Vert|केप वर्ड|Tanjung Verde|Capo Verde|カーボベルデ|Кабо-Верде|카보베르데|ကိတ်ဗာဒီ|Republika Zielonego Przylądka|Cabo Verde|Cabo Verde|Кабо-Верде|کیپ ورڈی|Kabo-Verde|Cape Verde|佛得角',
    'CW': 'Curaçao|Кюрасао|كوراساو|Kurasao|কুরাসাও|Curaçao|Curazao|کوراسائو|Curaçao|कुरासाओ|Curaçao|Curaçao|キュラソー|Кюрасао|퀴라소|ကျူရေးကိုးစ်|Curaçao|Curaçao|Curaçao|Кюрасао|کیوراکاؤ|Kyurasao|Curaçao|库拉索',
    'CX': 'Christmas Island|о-в Рождества|جزيرة كريسماس|Milad adası|ক্রিসমাস দ্বীপ|Weihnachtsinsel|Isla de Navidad|جزیرهٔ کریسمس|Île Christmas|क्रिसमस द्वीप|Pulau Natal|Isola Christmas|クリスマス島|Рождество аралы|크리스마스섬|ခရစ်စမတ် ကျွန်း|Wyspa Bożego Narodzenia|Ilha Christmas|Christmas Adası|Острів Різдва|جزیرہ کرسمس|Rojdestvo oroli|Đảo Giáng Sinh|圣诞岛',
    'CY': 'Cyprus|Кипр|قبرص|Kipr|সাইপ্রাস|Zypern|Chipre|قبرس|Chypre|साइप्रस|Siprus|Cipro|キプロス|Кипр|키프로스|ဆိုက်ပရပ်စ်|Cypr|Chipre|Kıbrıs|Кіпр|قبرص|Kipr|Síp|塞浦路斯',
    'CZ': 'Czechia|Чехия|التشيك|Çexiya|চেকিয়া|Tschechien|Chequia|چک|Tchéquie|चेकिया|Ceko|Cechia|チェコ|Чехия|체코|ချက်ကီယား|Czechy|Tchéquia|Çekya|Чехія|چیکیا|Chexiya|Séc|捷克',
    'DE': 'Germany|Германия|ألمانيا|Almaniya|জার্মানি|Deutschland|Alemania|آلمان|Allemagne|जर्मनी|Jerman|Germania|ドイツ|Германия|독일|ဂျာမနီ|Niemcy|Alemanha|Almanya|Німеччина|جرمنی|Germaniya|Đức|德国',
    'DJ': 'Djibouti|Джибути|جيبوتي|Cibuti|জিবুতি|Dschibuti|Yibuti|جیبوتی|Djibouti|जिबूती|Jibuti|Gibuti|ジブチ|Джибути|지부티|ဂျီဘူတီ|Dżibuti|Djibuti|Cibuti|Джибуті|جبوتی|Jibuti|Djibouti|吉布提',
    'DK': 'Denmark|Дания|الدانمرك|Danimarka|ডেনমার্ক|Dänemark|Dinamarca|دانمارک|Danemark|डेनमार्क|Denmark|Danimarca|デンマーク|Дания|덴마크|ဒိန်းမတ်|Dania|Dinamarca|Danimarka|Данія|ڈنمارک|Daniya|Đan Mạch|丹麦',
    'DM': 'Dominica|Доминика|دومينيكا|Dominika|ডোমিনিকা|Dominica|Dominica|دومینیکا|Dominique|डोमिनिका|Dominika|Dominica|ドミニカ国|Доминика|도미니카|ဒိုမီနီကာ|Dominika|Dominica|Dominika|Домініка|ڈومنیکا|Dominika|Dominica|多米尼克',
    'DO': 'Dominican Republic|Доминиканская Республика|جمهورية الدومينيكان|Dominikan Respublikası|ডোমেনিকান প্রজাতন্ত্র|Dominikanische Republik|República Dominicana|جمهوری دومینیکن|République dominicaine|डोमिनिकन गणराज्य|Republik Dominika|Repubblica Dominicana|ドミニカ共和国|Доминикан Республикасы|도미니카 공화국|ဒိုမီနီကန်|Dominikana|República Dominicana|Dominik Cumhuriyeti|Домініканська Республіка|جمہوریہ ڈومينيکن|Dominikan Respublikasi|Cộng hòa Dominica|多米尼加共和国',
    'DZ': 'Algeria|Алжир|الجزائر|Əlcəzair|আলজেরিয়া|Algerien|Argelia|الجزایر|Algérie|अल्जीरिया|Aljazair|Algeria|アルジェリア|Алжир|알제리|အယ်လ်ဂျီးရီးယား|Algieria|Argélia|Cezayir|Алжир|الجیریا|Jazoir|Algeria|阿尔及利亚',
    'EC': 'Ecuador|Эквадор|الإكوادور|Ekvador|ইকুয়েডর|Ecuador|Ecuador|اکوادور|Équateur|इक्वाडोर|Ekuador|Ecuador|エクアドル|Эквадор|에콰도르|အီကွေဒေါ|Ekwador|Equador|Ekvador|Еквадор|ایکواڈور|Ekvador|Ecuador|厄瓜多尔',
    'EE': 'Estonia|Эстония|إستونيا|Estoniya|এস্তোনিয়া|Estland|Estonia|استونی|Estonie|एस्टोनिया|Estonia|Estonia|エストニア|Эстония|에스토니아|အက်စတိုးနီးယား|Estonia|Estônia|Estonya|Естонія|اسٹونیا|Estoniya|Estonia|爱沙尼亚',
    'EG': 'Egypt|Египет|مصر|Misir|মিশর|Ägypten|Egipto|مصر|Égypte|मिस्र|Mesir|Egitto|エジプト|Мысыр|이집트|အီဂျစ်|Egipt|Egito|Mısır|Єгипет|مصر|Misr|Ai Cập|埃及',
    'EH': 'Western Sahara|Западная Сахара|الصحراء الغربية|Qərbi Saxara|পশ্চিম সাহারা|Westsahara|Sáhara Occidental|صحرای غربی|Sahara occidental|पश्चिमी सहारा|Sahara Barat|Sahara Occidentale|西サハラ|Батыс Сахара|서사하라|အနောက် ဆာဟာရ|Sahara Zachodnia|Saara Ocidental|Batı Sahra|Західна Сахара|مغربی صحارا|G‘arbiy Sahroi Kabir|Tây Sahara|西撒哈拉',
    'ER': 'Eritrea|Эритрея|إريتريا|Eritreya|ইরিত্রিয়া|Eritrea|Eritrea|اریتره|Érythrée|इरिट्रिया|Eritrea|Eritrea|エリトリア|Эритрея|에리트리아|အီရီထရီးယား|Erytrea|Eritreia|Eritre|Еритрея|اریٹیریا|Eritreya|Eritrea|厄立特里亚',
    'ES': 'Spain|Испания|إسبانيا|İspaniya|স্পেন|Spanien|España|اسپانیا|Espagne|स्पेन|Spanyol|Spagna|スペイン|Испания|스페인|စပိန်|Hiszpania|Espanha|İspanya|Іспанія|ہسپانیہ|Ispaniya|Tây Ban Nha|西班牙',
    'ET': 'Ethiopia|Эфиопия|إثيوبيا|Efiopiya|ইথিওপিয়া|Äthiopien|Etiopía|اتیوپی|Éthiopie|इथियोपिया|Etiopia|Etiopia|エチオピア|Эфиопия|에티오피아|အီသီယိုးပီးယား|Etiopia|Etiópia|Etiyopya|Ефіопія|ایتھوپیا|Efiopiya|Ethiopia|埃塞俄比亚',
    'FI': 'Finland|Финляндия|فنلندا|Finlandiya|ফিনল্যান্ড|Finnland|Finlandia|فنلاند|Finlande|फ़िनलैंड|Finlandia|Finlandia|フィンランド|Финляндия|핀란드|ဖင်လန်|Finlandia|Finlândia|Finlandiya|Фінляндія|فن لینڈ|Finlandiya|Phần Lan|芬兰',
    'FJ': 'Fiji|Фиджи|فيجي|Fici|ফিজি|Fidschi|Fiyi|فیجی|Fidji|फ़िजी|Fiji|Figi|フィジー|Фиджи|피지|ဖီဂျီ|Fidżi|Fiji|Fiji|Фіджі|فجی|Fiji|Fiji|斐济',
    'FK': 'Falkland Islands|Фолклендские о-ва|جزر فوكلاند|Folklend adaları|ফকল্যান্ড দ্বীপপুঞ্জ|Falklandinseln|Islas Malvinas|جزایر فالکلند|Îles Malouines|फ़ॉकलैंड द्वीपसमूह|Kepulauan Falkland|Isole Falkland|フォークランド諸島|Фолкленд аралдары|포클랜드 제도|ဖော့ကလန် ကျွန်းစု|Falklandy|Ilhas Malvinas|Falkland Adaları|Фолклендські Острови|فاکلینڈ جزائر|Folklend orollari|Quần đảo Falkland|福克兰群岛',
    'FM': 'Micronesia|Федеративные Штаты Микронезии|ميكرونيزيا|Mikroneziya|মাইক্রোনেশিয়া|Mikronesien|Micronesia|میکرونزی|Micronésie|माइक्रोनेशिया|Mikronesia|Micronesia|ミクロネシア連邦|Микронезия|미크로네시아|မိုင်ခရိုနီရှား|Mikronezja|Micronésia|Mikronezya|Мікронезія|مائکرونیشیا|Mikroneziya|Micronesia|密克罗尼西亚',
    'FO': 'Faroe Islands|Фарерские о-ва|جزر فارو|Farer adaları|ফ্যারো দ্বীপপুঞ্জ|Färöer|Islas Feroe|جزایر فارو|Îles Féroé|फ़ेरो द्वीपसमूह|Kepulauan Faroe|Isole Fær Øer|フェロー諸島|Фарер аралдары|페로 제도|ဖာရိုး ကျွန်းစုများ|Wyspy Owcze|Ilhas Faroé|Faroe Adaları|Фарерські Острови|جزائر فارو|Farer orollari|Quần đảo Faroe|法罗群岛',
    'FR': 'France|Франция|فرنسا|Fransa|ফ্রান্স|Frankreich|Francia|فرانسه|France|फ़्रांस|Prancis|Francia|フランス|Франция|프랑스|ပြင်သစ်|Francja|França|Fransa|Франція|فرانس|Fransiya|Pháp|法国',
    'GA': 'Gabon|Габон|الغابون|Qabon|গ্যাবন|Gabun|Gabón|گابن|Gabon|गैबॉन|Gabon|Gabon|ガボン|Габон|가봉|ဂါဘွန်|Gabon|Gabão|Gabon|Габон|گیبون|Gabon|Gabon|加蓬',
    'GB': 'United Kingdom|Великобритания|المملكة المتحدة|Birləşmiş Krallıq|যুক্তরাজ্য|Vereinigtes Königreich|Reino Unido|بریتانیا|Royaume-Uni|यूनाइटेड किंगडम|Inggris Raya|Regno Unito|イギリス|Ұлыбритания|영국|ယူနိုက်တက်ကင်းဒမ်း|Wielka Brytania|Reino Unido|Birleşik Krallık|Велика Британія|برطانیہ|Buyuk Britaniya|Vương quốc Anh|英国',
    'GD': 'Grenada|Гренада|غرينادا|Qrenada|গ্রেনাডা|Grenada|Granada|گرنادا|Grenade|ग्रेनाडा|Grenada|Grenada|グレナダ|Гренада|그레나다|ဂရီနေဒါ|Grenada|Granada|Grenada|Гренада|گریناڈا|Grenada|Grenada|格林纳达',
    'GE': 'Georgia|Грузия|جورجيا|Gürcüstan|জর্জিয়া|Georgien|Georgia|گرجستان|Géorgie|जॉर्जिया|Georgia|Georgia|ジョージア|Грузия|조지아|ဂျော်ဂျီယာ|Gruzja|Geórgia|Gürcistan|Грузія|جارجیا|Gruziya|Georgia|格鲁吉亚',
    'GF': 'French Guiana|Французская Гвиана|غويانا الفرنسية|Fransa Qvianası|ফরাসি গায়ানা|Französisch-Guayana|Guayana Francesa|گویان فرانسه|Guyane française|फ़्रेंच गुयाना|Guyana Prancis|Guyana Francese|仏領ギアナ|Француз Гвианасы|프랑스령 기아나|ပြင်သစ် ဂီယာနာ|Gujana Francuska|Guiana Francesa|Fransız Guyanası|Французька Гвіана|فرینچ گیانا|Fransuz Gvianasi|Guiana thuộc Pháp|法属圭亚那',
    'GG': 'Guernsey|Гернси|غيرنزي|Gernsi|গার্নসি|Guernsey|Guernesey|گرنزی|Guernesey|गर्नसी|Guernsey|Guernsey|ガーンジー|Гернси|건지|ဂွန်းဇီ|Guernsey|Guernsey|Guernsey|Гернсі|گوئرنسی|Gernsi|Guernsey|根西岛',
    'GH': 'Ghana|Гана|غانا|Qana|ঘানা|Ghana|Ghana|غنا|Ghana|घाना|Ghana|Ghana|ガーナ|Гана|가나|ဂါနာ|Ghana|Gana|Gana|Гана|گھانا|Gana|Ghana|加纳',
    'GI': 'Gibraltar|Гибралтар|جبل طارق|Cəbəllütariq|জিব্রাল্টার|Gibraltar|Gibraltar|جبل\u200cالطارق|Gibraltar|जिब्राल्टर|Gibraltar|Gibilterra|ジブラルタル|Гибралтар|지브롤터|ဂျီဘရော်လ်တာ|Gibraltar|Gibraltar|Cebelitarık|Гібралтар|جبل الطارق|Gibraltar|Gibraltar|直布罗陀',
    'GL': 'Greenland|Гренландия|غرينلاند|Qrenlandiya|গ্রীনল্যান্ড|Grönland|Groenlandia|گرینلند|Groenland|ग्रीनलैंड|Greenland|Groenlandia|グリーンランド|Гренландия|그린란드|ဂရင်းလန်း|Grenlandia|Groenlândia|Grönland|Гренландія|گرین لینڈ|Grenlandiya|Greenland|格陵兰',
    'GM': 'Gambia|Гамбия|غامبيا|Qambiya|গাম্বিয়া|Gambia|Gambia|گامبیا|Gambie|गाम्बिया|Gambia|Gambia|ガンビア|Гамбия|감비아|ဂမ်ဘီရာ|Gambia|Gâmbia|Gambiya|Гамбія|گیمبیا|Gambiya|Gambia|冈比亚',
    'GN': 'Guinea|Гвинея|غينيا|Qvineya|গিনি|Guinea|Guinea|گینه|Guinée|गिनी|Guinea|Guinea|ギニア|Гвинея|기니|ဂီနီ|Gwinea|Guiné|Gine|Гвінея|گنی|Gvineya|Guinea|几内亚',
    'GP': 'Guadeloupe|Гваделупа|غوادلوب|Qvadelupa|গুয়াদেলৌপ|Guadeloupe|Guadalupe|گوادلوپ|Guadeloupe|ग्वाडेलूप|Guadeloupe|Guadalupa|グアドループ|Гваделупа|과들루프|ဂွါဒီလု|Gwadelupa|Guadalupe|Guadeloupe|Гваделупа|گواڈیلوپ|Gvadelupe|Guadeloupe|瓜德罗普',
    'GQ': 'Equatorial Guinea|Экваториальная Гвинея|غينيا الاستوائية|Ekvatorial Qvineya|নিরক্ষীয় গিনি|Äquatorialguinea|Guinea Ecuatorial|گینهٔ استوایی|Guinée équatoriale|इक्वेटोरियल गिनी|Guinea Ekuatorial|Guinea Equatoriale|赤道ギニア|Экваторлық Гвинея|적도 기니|အီကွေတာ ဂီနီ|Gwinea Równikowa|Guiné Equatorial|Ekvator Ginesi|Екваторіальна Гвінея|استوائی گیانا|Ekvatorial Gvineya|Guinea Xích Đạo|赤道几内亚',
    'GR': 'Greece|Греция|اليونان|Yunanıstan|গ্রিস|Griechenland|Grecia|یونان|Grèce|यूनान|Yunani|Grecia|ギリシャ|Грекия|그리스|ဂရိ|Grecja|Grécia|Yunanistan|Греція|یونان|Gretsiya|Hy Lạp|希腊',
    'GS': 'South Georgia & South Sandwich Islands|Южная Георгия и Южные Сандвичевы о-ва|جورجيا الجنوبية وجزر ساندويتش الجنوبية|Cənubi Corciya və Cənubi Sendviç adaları|দক্ষিণ জর্জিয়া ও দক্ষিণ স্যান্ডউইচ দ্বীপপুঞ্জ|Südgeorgien und die Südlichen Sandwichinseln|Islas Georgia del Sur y Sandwich del Sur|جورجیای جنوبی و جزایر ساندویچ جنوبی|Géorgie du Sud-et-les Îles Sandwich du Sud|दक्षिण जॉर्जिया और दक्षिण सैंडविच द्वीपसमूह|Georgia Selatan & Kep. Sandwich Selatan|Georgia del Sud e Sandwich Australi|サウスジョージア・サウスサンドウィッチ諸島|Оңтүстік Георгия және Оңтүстік Сандвич аралдары|사우스조지아 사우스샌드위치 제도|တောင် ဂျော်ဂျီယာနှင့် တောင် ဆင်းဒဝစ်ဂျ် ကျွန်းစုများ|Georgia Południowa i Sandwich Południowy|Ilhas Geórgia do Sul e Sandwich do Sul|Güney Georgia ve Güney Sandwich Adaları|Південна Джорджія та Південні Сандвічеві Острови|جنوبی جارجیا اور جنوبی سینڈوچ جزائر|Janubiy Georgiya va Janubiy Sendvich orollari|Nam Georgia & Quần đảo Nam Sandwich|南乔治亚和南桑威奇群岛',
    'GT': 'Guatemala|Гватемала|غواتيمالا|Qvatemala|গুয়াতেমালা|Guatemala|Guatemala|گواتمالا|Guatemala|ग्वाटेमाला|Guatemala|Guatemala|グアテマラ|Гватемала|과테말라|ဂွါတီမာလာ|Gwatemala|Guatemala|Guatemala|Гватемала|گواٹے مالا|Gvatemala|Guatemala|危地马拉',
    'GU': 'Guam|Гуам|غوام|Quam|গুয়াম|Guam|Guam|گوام|Guam|गुआम|Guam|Guam|グアム|Гуам|괌|ဂူအမ်|Guam|Guam|Guam|Гуам|گوام|Guam|Guam|关岛',
    'GW': 'Guinea-Bissau|Гвинея-Бисау|غينيا بيساو|Qvineya-Bisau|গিনি-বিসাউ|Guinea-Bissau|Guinea-Bisáu|گینهٔ بیسائو|Guinée-Bissau|गिनी-बिसाउ|Guinea-Bissau|Guinea-Bissau|ギニアビサウ|Гвинея-Бисау|기니비사우|ဂီနီ-ဘီစော|Gwinea Bissau|Guiné-Bissau|Gine-Bissau|Гвінея-Бісау|گنی بساؤ|Gvineya-Bisau|Guinea-Bissau|几内亚比绍',
    'GY': 'Guyana|Гайана|غيانا|Qayana|গায়ানা|Guyana|Guyana|گویان|Guyana|गुयाना|Guyana|Guyana|ガイアナ|Гайана|가이아나|ဂိုင်ယာနာ|Gujana|Guiana|Guyana|Гаяна|گیانا|Gayana|Guyana|圭亚那',
    'HK': 'Hong Kong SAR China|Гонконг (САР)|هونغ كونغ الصينية (منطقة إدارية خاصة)|Honq Konq Xüsusi İnzibati Rayonu Çin|হংকং এসএআর চীন|Sonderverwaltungsregion Hongkong|RAE de Hong Kong (China)|هنگ\u200cکنگ، منطقهٔ ویژهٔ اداری چین|R.A.S. chinoise de Hong Kong|हाँग काँग (चीन विशेष प्रशासनिक क्षेत्र)|Hong Kong DAK Tiongkok|RAS di Hong Kong|中華人民共和国香港特別行政区|Сянган АӘА|홍콩(중국 특별행정구)|ဟောင်ကောင် (တရုတ်ပြည်)|SRA Hongkong (Chiny)|Hong Kong, RAE da China|Çin Hong Kong ÖİB|Гонконг, ОАР Китаю|ہانگ کانگ SAR چین|Gonkong (Xitoy MMH)|Đặc khu Hành chính Hồng Kông, Trung Quốc|中国香港特别行政区',
    'HM': 'Heard Island & McDonald Islands|о-ва Херд и Макдональд|جزيرة هيرد وجزر ماكدونالد|Herd və Makdonald adaları|হার্ড এবং ম্যাকডোনাল্ড দ্বীপপুঞ্জ|Heard und McDonaldinseln|Islas Heard y McDonald|هرد و جزایر مک\u200cدونالد|Îles Heard-et-MacDonald|हर्ड द्वीप और मैकडोनॉल्ड द्वीपसमूह|Pulau Heard dan Kepulauan McDonald|Isole Heard e McDonald|ハード島・マクドナルド諸島|Херд аралы және Макдональд аралдары|허드 맥도널드 제도|ဟတ်ကျွန်းနှင့်မက်ဒေါနယ်ကျွန်းစု|Wyspy Heard i McDonalda|Ilhas Heard e McDonald|Heard Adası ve McDonald Adaları|Острови Герд і Макдоналд|ہیرڈ جزیرہ و میکڈولینڈ جزائر|Xerd va Makdonald orollari|Quần đảo Heard và McDonald|赫德岛和麦克唐纳群岛',
    'HN': 'Honduras|Гондурас|هندوراس|Honduras|হন্ডুরাস|Honduras|Honduras|هندوراس|Honduras|होंडूरास|Honduras|Honduras|ホンジュラス|Гондурас|온두라스|ဟွန်ဒူးရပ်စ်|Honduras|Honduras|Honduras|Гондурас|ہونڈوراس|Gonduras|Honduras|洪都拉斯',
    'HR': 'Croatia|Хорватия|كرواتيا|Xorvatiya|ক্রোয়েশিয়া|Kroatien|Croacia|کرواسی|Croatie|क्रोएशिया|Kroasia|Croazia|クロアチア|Хорватия|크로아티아|ခရိုအေးရှား|Chorwacja|Croácia|Hırvatistan|Хорватія|کروشیا|Xorvatiya|Croatia|克罗地亚',
    'HT': 'Haiti|Гаити|هايتي|Haiti|হাইতি|Haiti|Haití|هائیتی|Haïti|हैती|Haiti|Haiti|ハイチ|Гаити|아이티|ဟေတီ|Haiti|Haiti|Haiti|Гаїті|ہیٹی|Gaiti|Haiti|海地',
    'HU': 'Hungary|Венгрия|هنغاريا|Macarıstan|হাঙ্গেরি|Ungarn|Hungría|مجارستان|Hongrie|हंगरी|Hungaria|Ungheria|ハンガリー|Венгрия|헝가리|ဟန်ဂေရီ|Węgry|Hungria|Macaristan|Угорщина|ہنگری|Vengriya|Hungary|匈牙利',
    'ID': 'Indonesia|Индонезия|إندونيسيا|İndoneziya|ইন্দোনেশিয়া|Indonesien|Indonesia|اندونزی|Indonésie|इंडोनेशिया|Indonesia|Indonesia|インドネシア|Индонезия|인도네시아|အင်ဒိုနီးရှား|Indonezja|Indonésia|Endonezya|Індонезія|انڈونیشیا|Indoneziya|Indonesia|印度尼西亚',
    'IE': 'Ireland|Ирландия|أيرلندا|İrlandiya|আয়ারল্যান্ড|Irland|Irlanda|ایرلند|Irlande|आयरलैंड|Irlandia|Irlanda|アイルランド|Ирландия|아일랜드|အိုင်ယာလန်|Irlandia|Irlanda|İrlanda|Ірландія|آئرلینڈ|Irlandiya|Ireland|爱尔兰',
    'IL': 'Israel|Израиль|إسرائيل|İsrail|ইজরায়েল|Israel|Israel|اسرائیل|Israël|इज़राइल|Israel|Israele|イスラエル|Израиль|이스라엘|အစ္စရေး|Izrael|Israel|İsrail|Ізраїль|اسرائیل|Isroil|Israel|以色列',
    'IM': 'Isle of Man|о-в Мэн|جزيرة مان|Men adası|আইল অফ ম্যান|Isle of Man|Isla de Man|جزیرهٔ من|Île de Man|आइल ऑफ़ मैन|Pulau Man|Isola di Man|マン島|Мэн аралы|맨섬|မန်ကျွန်း|Wyspa Man|Ilha de Man|Man Adası|Острів Мен|آئل آف مین|Men oroli|Đảo Man|马恩岛',
    'IN': 'India|Индия|الهند|Hindistan|ভারত|Indien|India|هند|Inde|भारत|India|India|インド|Үндістан|인도|အိန္ဒိယ|Indie|Índia|Hindistan|Індія|بھارت|Hindiston|Ấn Độ|印度',
    'IO': 'British Indian Ocean Territory|Британская территория в Индийском океане|الإقليم البريطاني في المحيط الهندي|Britaniyanın Hind Okeanı Ərazisi|ব্রিটিশ ভারত মহাসাগরীয় অঞ্চল|Britisches Territorium im Indischen Ozean|Territorio Británico del Océano Índico|قلمرو بریتانیا در اقیانوس هند|Territoire britannique de l’océan Indien|ब्रिटिश हिंद महासागरीय क्षेत्र|Wilayah Inggris di Samudra Hindia|Territorio Britannico dell’Oceano Indiano|英領インド洋地域|Үнді мұхитындағы Британ аймағы|영국령 인도양 지역|ဗြိတိသျှပိုင် အိန္ဒိယသမုဒ္ဒရာကျွန်းများ|Brytyjskie Terytorium Oceanu Indyjskiego|Território Britânico do Oceano Índico|Britanya Hint Okyanusu Toprakları|Британська територія в Індійському океані|برطانوی بحر ہند کا علاقہ|Britaniyaning Hind okeanidagi hududi|Lãnh thổ Ấn Độ Dương thuộc Anh|英属印度洋领地',
    'IQ': 'Iraq|Ирак|العراق|İraq|ইরাক|Irak|Irak|عراق|Irak|इराक|Irak|Iraq|イラク|Ирак|이라크|အီရတ်|Irak|Iraque|Irak|Ірак|عراق|Iroq|Iraq|伊拉克',
    'IR': 'Iran|Иран|إيران|İran|ইরান|Iran|Irán|ایران|Iran|ईरान|Iran|Iran|イラン|Иран|이란|အီရန်|Iran|Irã|İran|Іран|ایران|Eron|Iran|伊朗',
    'IS': 'Iceland|Исландия|آيسلندا|İslandiya|আইসল্যান্ড|Island|Islandia|ایسلند|Islande|आइसलैंड|Islandia|Islanda|アイスランド|Исландия|아이슬란드|အိုက်စလန်|Islandia|Islândia|İzlanda|Ісландія|آئس لینڈ|Islandiya|Iceland|冰岛',
    'IT': 'Italy|Италия|إيطاليا|İtaliya|ইতালি|Italien|Italia|ایتالیا|Italie|इटली|Italia|Italia|イタリア|Италия|이탈리아|အီတလီ|Włochy|Itália|İtalya|Італія|اٹلی|Italiya|Italy|意大利',
    'JE': 'Jersey|Джерси|جيرسي|Cersi|জার্সি|Jersey|Jersey|جرزی|Jersey|जर्सी|Jersey|Jersey|ジャージー|Джерси|저지|ဂျာစီ|Jersey|Jersey|Jersey|Джерсі|جرسی|Jersi|Jersey|泽西岛',
    'JM': 'Jamaica|Ямайка|جامايكا|Yamayka|জামাইকা|Jamaika|Jamaica|جامائیکا|Jamaïque|जमैका|Jamaika|Giamaica|ジャマイカ|Ямайка|자메이카|ဂျမေကာ|Jamajka|Jamaica|Jamaika|Ямайка|جمائیکا|Yamayka|Jamaica|牙买加',
    'JO': 'Jordan|Иордания|الأردن|İordaniya|জর্ডন|Jordanien|Jordania|اردن|Jordanie|जॉर्डन|Yordania|Giordania|ヨルダン|Иордания|요르단|ဂျော်ဒန်|Jordania|Jordânia|Ürdün|Йорданія|اردن|Iordaniya|Jordan|约旦',
    'JP': 'Japan|Япония|اليابان|Yaponiya|জাপান|Japan|Japón|ژاپن|Japon|जापान|Jepang|Giappone|日本|Жапония|일본|ဂျပန်|Japonia|Japão|Japonya|Японія|جاپان|Yaponiya|Nhật Bản|日本',
    'KE': 'Kenya|Кения|كينيا|Keniya|কেনিয়া|Kenia|Kenia|کنیا|Kenya|केन्या|Kenya|Kenya|ケニア|Кения|케냐|ကင်ညာ|Kenia|Quênia|Kenya|Кенія|کینیا|Keniya|Kenya|肯尼亚',
    'KG': 'Kyrgyzstan|Киргизия|قيرغيزستان|Qırğızıstan|কিরগিজস্তান|Kirgisistan|Kirguistán|قرقیزستان|Kirghizstan|किर्गिज़स्तान|Kirgizstan|Kirghizistan|キルギス|Қырғызстан|키르기스스탄|ကာဂျစ္စတန်|Kirgistan|Quirguistão|Kırgızistan|Киргизстан|کرغزستان|Qirgʻiziston|Kyrgyzstan|吉尔吉斯斯坦',
    'KH': 'Cambodia|Камбоджа|كمبوديا|Kamboca|কম্বোডিয়া|Kambodscha|Camboya|کامبوج|Cambodge|कंबोडिया|Kamboja|Cambogia|カンボジア|Камбоджа|캄보디아|ကမ္ဘောဒီးယား|Kambodża|Camboja|Kamboçya|Камбоджа|کمبوڈیا|Kambodja|Campuchia|柬埔寨',
    'KI': 'Kiribati|Кирибати|كيريباتي|Kiribati|কিরিবাতি|Kiribati|Kiribati|کیریباتی|Kiribati|किरिबाती|Kiribati|Kiribati|キリバス|Кирибати|키리바시|ခီရီဘာတီ|Kiribati|Quiribati|Kiribati|Кірибаті|کریباتی|Kiribati|Kiribati|基里巴斯',
    'KM': 'Comoros|Коморы|جزر القمر|Komor adaları|কমোরোস|Komoren|Comoras|کومور|Comores|कोमोरोस|Komoro|Comore|コモロ|Комор аралдары|코모로|ကိုမိုရိုစ်|Komory|Comores|Komorlar|Комори|کوموروس|Komor orollari|Comoros|科摩罗',
    'KN': 'St. Kitts & Nevis|Сент-Китс и Невис|سانت كيتس ونيفيس|Sent-Kits və Nevis|সেন্ট কিটস ও নেভিস|St. Kitts und Nevis|San Cristóbal y Nieves|سنت کیتس و نویس|Saint-Christophe-et-Niévès|सेंट किट्स और नेविस|Saint Kitts dan Nevis|Saint Kitts e Nevis|セントクリストファー・ネーヴィス|Сент-Китс және Невис|세인트키츠 네비스|စိန့်ကစ်နှင့်နီဗီစ်|Saint Kitts i Nevis|São Cristóvão e Névis|Saint Kitts ve Nevis|Сент-Кітс і Невіс|سینٹ کٹس اور نیویس|Sent-Kits va Nevis|St. Kitts và Nevis|圣基茨和尼维斯',
    'KP': 'North Korea|КНДР|كوريا الشمالية|Şimali Koreya|উত্তর কোরিয়া|Nordkorea|Corea del Norte|کرهٔ شمالی|Corée du Nord|उत्तर कोरिया|Korea Utara|Corea del Nord|北朝鮮|Солтүстік Корея|북한|မြောက်ကိုရီးယား|Korea Północna|Coreia do Norte|Kuzey Kore|Північна Корея|شمالی کوریا|Shimoliy Koreya|Triều Tiên|朝鲜',
    'KR': 'South Korea|Республика Корея|كوريا الجنوبية|Cənubi Koreya|দক্ষিণ কোরিয়া|Südkorea|Corea del Sur|کرهٔ جنوبی|Corée du Sud|दक्षिण कोरिया|Korea Selatan|Corea del Sud|韓国|Оңтүстік Корея|대한민국|တောင်ကိုရီးယား|Korea Południowa|Coreia do Sul|Güney Kore|Південна Корея|جنوبی کوریا|Janubiy Koreya|Hàn Quốc|韩国',
    'KW': 'Kuwait|Кувейт|الكويت|Küveyt|কুয়েত|Kuwait|Kuwait|کویت|Koweït|कुवैत|Kuwait|Kuwait|クウェート|Кувейт|쿠웨이트|ကူဝိတ်|Kuwejt|Kuwait|Kuveyt|Кувейт|کویت|Quvayt|Kuwait|科威特',
    'KY': 'Cayman Islands|о-ва Кайман|جزر كايمان|Kayman adaları|কেম্যান দ্বীপপুঞ্জ|Kaimaninseln|Islas Caimán|جزایر کِیمن|Îles Caïmans|कैमेन द्वीपसमूह|Kepulauan Cayman|Isole Cayman|ケイマン諸島|Кайман аралдары|케이맨 제도|ကေမန် ကျွန်းစု|Kajmany|Ilhas Cayman|Cayman Adaları|Кайманові Острови|کیمین آئلینڈز|Kayman orollari|Quần đảo Cayman|开曼群岛',
    'KZ': 'Kazakhstan|Казахстан|كازاخستان|Qazaxıstan|কাজাখস্তান|Kasachstan|Kazajistán|قزاقستان|Kazakhstan|कज़ाखस्तान|Kazakhstan|Kazakistan|カザフスタン|Қазақстан|카자흐스탄|ကာဇက်စတန်|Kazachstan|Cazaquistão|Kazakistan|Казахстан|قزاخستان|Qozogʻiston|Kazakhstan|哈萨克斯坦',
    'LA': 'Laos|Лаос|لاوس|Laos|লাওস|Laos|Laos|لائوس|Laos|लाओस|Laos|Laos|ラオス|Лаос|라오스|လာအို|Laos|Laos|Laos|Лаос|لاؤس|Laos|Lào|老挝',
    'LB': 'Lebanon|Ливан|لبنان|Livan|লেবানন|Libanon|Líbano|لبنان|Liban|लेबनान|Lebanon|Libano|レバノン|Ливан|레바논|လက်ဘနွန်|Liban|Líbano|Lübnan|Ліван|لبنان|Livan|Li-băng|黎巴嫩',
    'LC': 'St. Lucia|Сент-Люсия|سانت لوسيا|Sent-Lusiya|সেন্ট লুসিয়া|St. Lucia|Santa Lucía|سنت لوسیا|Sainte-Lucie|सेंट लूसिया|Saint Lucia|Saint Lucia|セントルシア|Сент-Люсия|세인트루시아|စိန့်လူစီယာ|Saint Lucia|Santa Lúcia|Saint Lucia|Сент-Люсія|سینٹ لوسیا|Sent-Lyusiya|St. Lucia|圣卢西亚',
    'LI': 'Liechtenstein|Лихтенштейн|ليختنشتاين|Lixtenşteyn|লিচেনস্টেইন|Liechtenstein|Liechtenstein|لیختن\u200cاشتاین|Liechtenstein|लिचेंस्टीन|Liechtenstein|Liechtenstein|リヒテンシュタイン|Лихтенштейн|리히텐슈타인|လစ်တန်စတိန်း|Liechtenstein|Liechtenstein|Liechtenstein|Ліхтенштейн|لیشٹنسٹائن|Lixtenshteyn|Liechtenstein|列支敦士登',
    'LK': 'Sri Lanka|Шри-Ланка|سريلانكا|Şri-Lanka|শ্রীলঙ্কা|Sri Lanka|Sri Lanka|سری\u200cلانکا|Sri Lanka|श्रीलंका|Sri Lanka|Sri Lanka|スリランカ|Шри-Ланка|스리랑카|သီရိလင်္ကာ|Sri Lanka|Sri Lanka|Sri Lanka|Шрі-Ланка|سری لنکا|Shri-Lanka|Sri Lanka|斯里兰卡',
    'LR': 'Liberia|Либерия|ليبيريا|Liberiya|লাইবেরিয়া|Liberia|Liberia|لیبریا|Liberia|लाइबेरिया|Liberia|Liberia|リベリア|Либерия|라이베리아|လိုက်ဘေးရီးယား|Liberia|Libéria|Liberya|Ліберія|لائبیریا|Liberiya|Liberia|利比里亚',
    'LS': 'Lesotho|Лесото|ليسوتو|Lesoto|লেসোথো|Lesotho|Lesoto|لسوتو|Lesotho|लेसोथो|Lesotho|Lesotho|レソト|Лесото|레소토|လီဆိုသို|Lesotho|Lesoto|Lesotho|Лесото|لیسوتھو|Lesoto|Lesotho|莱索托',
    'LT': 'Lithuania|Литва|ليتوانيا|Litva|লিথুয়ানিয়া|Litauen|Lituania|لیتوانی|Lituanie|लिथुआनिया|Lituania|Lituania|リトアニア|Литва|리투아니아|လစ်သူဝေးနီးယား|Litwa|Lituânia|Litvanya|Литва|لیتھونیا|Litva|Litva|立陶宛',
    'LU': 'Luxembourg|Люксембург|لوكسمبورغ|Lüksemburq|লাক্সেমবার্গ|Luxemburg|Luxemburgo|لوکزامبورگ|Luxembourg|लग्ज़मबर्ग|Luksemburg|Lussemburgo|ルクセンブルク|Люксембург|룩셈부르크|လူဇင်ဘတ်|Luksemburg|Luxemburgo|Lüksemburg|Люксембург|لکسمبرگ|Lyuksemburg|Luxembourg|卢森堡',
    'LV': 'Latvia|Латвия|لاتفيا|Latviya|লাটভিয়া|Lettland|Letonia|لتونی|Lettonie|लातविया|Latvia|Lettonia|ラトビア|Латвия|라트비아|လတ်ဗီးယား|Łotwa|Letônia|Letonya|Латвія|لٹویا|Latviya|Latvia|拉脱维亚',
    'LY': 'Libya|Ливия|ليبيا|Liviya|লিবিয়া|Libyen|Libia|لیبی|Libye|लीबिया|Libya|Libia|リビア|Ливия|리비아|လစ်ဗျား|Libia|Líbia|Libya|Лівія|لیبیا|Liviya|Libya|利比亚',
    'MA': 'Morocco|Марокко|المغرب|Mərakeş|মরক্কো|Marokko|Marruecos|مراکش|Maroc|मोरक्को|Maroko|Marocco|モロッコ|Марокко|모로코|မော်ရိုကို|Maroko|Marrocos|Fas|Марокко|مراکش|Marokash|Ma-rốc|摩洛哥',
    'MC': 'Monaco|Монако|موناكو|Monako|মোনাকো|Monaco|Mónaco|موناکو|Monaco|मोनाको|Monako|Monaco|モナコ|Монако|모나코|မိုနာကို|Monako|Mônaco|Monako|Монако|موناکو|Monako|Monaco|摩纳哥',
    'MD': 'Moldova|Молдова|مولدوفا|Moldova|মলডোভা|Republik Moldau|Moldavia|مولداوی|Moldavie|मॉल्डोवा|Moldova|Moldavia|モルドバ|Молдова|몰도바|မောလ်ဒိုဗာ|Mołdawia|Moldávia|Moldova|Молдова|مالدووا|Moldova|Moldova|摩尔多瓦',
    'ME': 'Montenegro|Черногория|الجبل الأسود|Monteneqro|মন্টিনিগ্রো|Montenegro|Montenegro|مونته\u200cنگرو|Monténégro|मोंटेनेग्रो|Montenegro|Montenegro|モンテネグロ|Черногория|몬테네그로|မွန်တီနိဂရိုး|Czarnogóra|Montenegro|Karadağ|Чорногорія|مونٹے نیگرو|Chernogoriya|Montenegro|黑山',
    'MF': 'St. Martin|Сен-Мартен|سان مارتن|Sent Martin|সেন্ট মার্টিন|St. Martin|San Martín|سنت مارتین|Saint-Martin|सेंट मार्टिन|Saint Martin|Saint Martin|サン・マルタン|Сен-Мартен|생마르탱|စိန့်မာတင်|Saint-Martin|São Martinho|Saint Martin|Сен-Мартен|سینٹ مارٹن|Sent-Martin|St. Martin|法属圣马丁',
    'MG': 'Madagascar|Мадагаскар|مدغشقر|Madaqaskar|মাদাগাস্কার|Madagaskar|Madagascar|ماداگاسکار|Madagascar|मेडागास्कर|Madagaskar|Madagascar|マダガスカル|Мадагаскар|마다가스카르|မဒါဂတ်စကား|Madagaskar|Madagascar|Madagaskar|Мадагаскар|مڈغاسکر|Madagaskar|Madagascar|马达加斯加',
    'MH': 'Marshall Islands|Маршалловы о-ва|جزر مارشال|Marşal adaları|মার্শাল দ্বীপপুঞ্জ|Marshallinseln|Islas Marshall|جزایر مارشال|Îles Marshall|मार्शल द्वीपसमूह|Kepulauan Marshall|Isole Marshall|マーシャル諸島|Маршалл аралдары|마셜 제도|မာရှယ် ကျွန်းစု|Wyspy Marshalla|Ilhas Marshall|Marshall Adaları|Маршаллові Острови|مارشل آئلینڈز|Marshall orollari|Quần đảo Marshall|马绍尔群岛',
    'MK': 'North Macedonia|Северная Македония|مقدونيا الشمالية|Şimali Makedoniya|উত্তর ম্যাসেডোনিয়া|Nordmazedonien|Macedonia del Norte|مقدونیهٔ شمالی|Macédoine du Nord|उत्तरी मकदूनिया|Makedonia Utara|Macedonia del Nord|北マケドニア|Солтүстік Македония|북마케도니아|မြောက် မက်ဆီဒိုးနီးယား|Macedonia Północna|Macedônia do Norte|Kuzey Makedonya|Північна Македонія|شمالی مقدونیہ|Shimoliy Makedoniya|Bắc Macedonia|北马其顿',
    'ML': 'Mali|Мали|مالي|Mali|মালি|Mali|Mali|مالی|Mali|माली|Mali|Mali|マリ|Мали|말리|မာလီ|Mali|Mali|Mali|Малі|مالی|Mali|Mali|马里',
    'MM': 'Myanmar (Burma)|Мьянма (Бирма)|ميانمار (بورما)|Myanma|মায়ানমার (বার্মা)|Myanmar|Myanmar (Birmania)|میانمار (برمه)|Myanmar (Birmanie)|म्यांमार (बर्मा)|Myanmar (Burma)|Myanmar (Birmania)|ミャンマー (ビルマ)|Мьянма (Бирма)|미얀마|မြန်မာ|Mjanma (Birma)|Mianmar (Birmânia)|Myanmar (Burma)|Мʼянма (Бірма)|میانمار (برما)|Myanma (Birma)|Myanmar (Miến Điện)|缅甸',
    'MN': 'Mongolia|Монголия|منغوليا|Monqolustan|মঙ্গোলিয়া|Mongolei|Mongolia|مغولستان|Mongolie|मंगोलिया|Mongolia|Mongolia|モンゴル|Моңғолия|몽골|မွန်ဂိုးလီးယား|Mongolia|Mongólia|Moğolistan|Монголія|منگولیا|Mongoliya|Mông Cổ|蒙古',
    'MO': 'Macao SAR China|Макао (САР)|منطقة ماكاو الإدارية الخاصة|Makao XİR Çin|ম্যাকাও এসএআর চীন|Sonderverwaltungsregion Macau|RAE de Macao (China)|ماکائو، منطقهٔ ویژهٔ اداری چین|R.A.S. chinoise de Macao|मकाऊ (विशेष प्रशासनिक क्षेत्र चीन)|Makau DAK Tiongkok|RAS di Macao|中華人民共和国マカオ特別行政区|Макао АӘА|마카오(중국 특별행정구)|မကာအို (တရုတ်ပြည်)|SRA Makau (Chiny)|Macau, RAE da China|Çin Makao ÖİB|Макао, ОАР Китаю|مکاؤ SAR چین|Makao (Xitoy MMH)|Đặc khu Hành chính Macao, Trung Quốc|中国澳门特别行政区',
    'MP': 'Northern Mariana Islands|Северные Марианские о-ва|جزر ماريانا الشمالية|Şimali Marian adaları|উত্তরাঞ্চলীয় মারিয়ানা দ্বীপপুঞ্জ|Nördliche Marianen|Islas Marianas del Norte|جزایر ماریانای شمالی|Îles Mariannes du Nord|उत्तरी मारियाना द्वीपसमूह|Kepulauan Mariana Utara|Isole Marianne Settentrionali|北マリアナ諸島|Солтүстік Мариана аралдары|북마리아나제도|မြောက်ပိုင်းမာရီအာနာကျွန်းစု|Mariany Północne|Ilhas Marianas do Norte|Kuzey Mariana Adaları|Північні Маріанські Острови|شمالی ماریانا آئلینڈز|Shimoliy Mariana orollari|Quần đảo Bắc Mariana|北马里亚纳群岛',
    'MQ': 'Martinique|Мартиника|جزر المارتينيك|Martinik|মার্টিনিক|Martinique|Martinica|مارتینیک|Martinique|मार्टीनिक|Martinik|Martinica|マルティニーク|Мартиника|마르티니크|မာတီနိခ်|Martynika|Martinica|Martinik|Мартиніка|مارٹینک|Martinika|Martinique|马提尼克',
    'MR': 'Mauritania|Мавритания|موريتانيا|Mavritaniya|মরিতানিয়া|Mauretanien|Mauritania|موریتانی|Mauritanie|मॉरिटानिया|Mauritania|Mauritania|モーリタニア|Мавритания|모리타니|မော်ရီတေးနီးယား|Mauretania|Mauritânia|Moritanya|Мавританія|موریطانیہ|Mavritaniya|Mauritania|毛里塔尼亚',
    'MS': 'Montserrat|Монтсеррат|مونتسرات|Monserat|মন্টসেরাট|Montserrat|Montserrat|مونت\u200cسرات|Montserrat|मोंटसेरात|Montserrat|Montserrat|モントセラト|Монтсеррат|몬트세라트|မောင့်စဲရက်|Montserrat|Montserrat|Montserrat|Монтсеррат|مونٹسیراٹ|Montserrat|Montserrat|蒙特塞拉特',
    'MT': 'Malta|Мальта|مالطا|Malta|মাল্টা|Malta|Malta|مالت|Malte|माल्टा|Malta|Malta|マルタ|Мальта|몰타|မောလ်တာ|Malta|Malta|Malta|Мальта|مالٹا|Malta|Malta|马耳他',
    'MU': 'Mauritius|Маврикий|موريشيوس|Mavriki|মরিশাস|Mauritius|Mauricio|موریس|Maurice|मॉरीशस|Mauritius|Mauritius|モーリシャス|Маврикий|모리셔스|မောရစ်ရှ|Mauritius|Maurício|Mauritius|Маврикій|ماریشس|Mavrikiy|Mauritius|毛里求斯',
    'MV': 'Maldives|Мальдивы|جزر المالديف|Maldiv adaları|মালদ্বীপ|Malediven|Maldivas|مالدیو|Maldives|मालदीव|Maladewa|Maldive|モルディブ|Мальдив аралдары|몰디브|မော်လ်ဒိုက်|Malediwy|Maldivas|Maldivler|Мальдіви|مالدیپ|Maldiv orollari|Maldives|马尔代夫',
    'MW': 'Malawi|Малави|ملاوي|Malavi|মালাউই|Malawi|Malaui|مالاوی|Malawi|मलावी|Malawi|Malawi|マラウイ|Малави|말라위|မာလာဝီ|Malawi|Malaui|Malavi|Малаві|ملاوی|Malavi|Malawi|马拉维',
    'MX': 'Mexico|Мексика|المكسيك|Meksika|মেক্সিকো|Mexiko|México|مکزیک|Mexique|मैक्सिको|Meksiko|Messico|メキシコ|Мексика|멕시코|မက္ကဆီကို|Meksyk|México|Meksika|Мексика|میکسیکو|Meksika|Mexico|墨西哥',
    'MY': 'Malaysia|Малайзия|ماليزيا|Malayziya|মালয়েশিয়া|Malaysia|Malasia|مالزی|Malaisie|मलेशिया|Malaysia|Malaysia|マレーシア|Малайзия|말레이시아|မလေးရှား|Malezja|Malásia|Malezya|Малайзія|ملائشیا|Malayziya|Malaysia|马来西亚',
    'MZ': 'Mozambique|Мозамбик|موزمبيق|Mozambik|মোজাম্বিক|Mosambik|Mozambique|موزامبیک|Mozambique|मोज़ांबिक|Mozambik|Mozambico|モザンビーク|Мозамбик|모잠비크|မိုဇမ်ဘစ်|Mozambik|Moçambique|Mozambik|Мозамбік|موزمبیق|Mozambik|Mozambique|莫桑比克',
    'NA': 'Namibia|Намибия|ناميبيا|Namibiya|নামিবিয়া|Namibia|Namibia|نامیبیا|Namibie|नामीबिया|Namibia|Namibia|ナミビア|Намибия|나미비아|နမီးဘီးယား|Namibia|Namíbia|Namibya|Намібія|نامیبیا|Namibiya|Namibia|纳米比亚',
    'NC': 'New Caledonia|Новая Каледония|كاليدونيا الجديدة|Yeni Kaledoniya|নিউ ক্যালেডোনিয়া|Neukaledonien|Nueva Caledonia|کالدونیای جدید|Nouvelle-Calédonie|न्यू कैलेडोनिया|Kaledonia Baru|Nuova Caledonia|ニューカレドニア|Жаңа Каледония|뉴칼레도니아|နယူး ကယ်လီဒိုနီးယား|Nowa Kaledonia|Nova Caledônia|Yeni Kaledonya|Нова Каледонія|نیو کلیڈونیا|Yangi Kaledoniya|New Caledonia|新喀里多尼亚',
    'NE': 'Niger|Нигер|النيجر|Niger|নাইজার|Niger|Níger|نیجر|Niger|नाइजर|Niger|Niger|ニジェール|Нигер|니제르|နိုင်ဂျာ|Niger|Níger|Nijer|Нігер|نائجر|Niger|Niger|尼日尔',
    'NF': 'Norfolk Island|о-в Норфолк|جزيرة نورفولك|Norfolk adası|নরফোক দ্বীপ|Norfolkinsel|Isla Norfolk|جزیرهٔ نورفولک|Île Norfolk|नॉरफ़ॉक द्वीप|Kepulauan Norfolk|Isola Norfolk|ノーフォーク島|Норфолк аралы|노퍽섬|နောဖုတ်ကျွန်း|Norfolk|Ilha Norfolk|Norfolk Adası|Острів Норфолк|نارفوک آئلینڈ|Norfolk oroli|Đảo Norfolk|诺福克岛',
    'NG': 'Nigeria|Нигерия|نيجيريا|Nigeriya|নাইজেরিয়া|Nigeria|Nigeria|نیجریه|Nigeria|नाइजीरिया|Nigeria|Nigeria|ナイジェリア|Нигерия|나이지리아|နိုင်ဂျီးရီးယား|Nigeria|Nigéria|Nijerya|Нігерія|نائجیریا|Nigeriya|Nigeria|尼日利亚',
    'NI': 'Nicaragua|Никарагуа|نيكاراغوا|Nikaraqua|নিকারাগুয়া|Nicaragua|Nicaragua|نیکاراگوئه|Nicaragua|निकारागुआ|Nikaragua|Nicaragua|ニカラグア|Никарагуа|니카라과|နီကာရာဂွါ|Nikaragua|Nicarágua|Nikaragua|Нікарагуа|نکاراگووا|Nikaragua|Nicaragua|尼加拉瓜',
    'NL': 'Netherlands|Нидерланды|هولندا|Niderland|নেদারল্যান্ডস|Niederlande|Países Bajos|هلند|Pays-Bas|नीदरलैंड|Belanda|Paesi Bassi|オランダ|Нидерланд|네덜란드|နယ်သာလန်|Holandia|Países Baixos|Hollanda|Нідерланди|نیدر لینڈز|Niderlandiya|Hà Lan|荷兰',
    'NO': 'Norway|Норвегия|النرويج|Norveç|নরওয়ে|Norwegen|Noruega|نروژ|Norvège|नॉर्वे|Norwegia|Norvegia|ノルウェー|Норвегия|노르웨이|နော်ဝေ|Norwegia|Noruega|Norveç|Норвегія|ناروے|Norvegiya|Na Uy|挪威',
    'NP': 'Nepal|Непал|نيبال|Nepal|নেপাল|Nepal|Nepal|نپال|Népal|नेपाल|Nepal|Nepal|ネパール|Непал|네팔|နီပေါ|Nepal|Nepal|Nepal|Непал|نیپال|Nepal|Nepal|尼泊尔',
    'NR': 'Nauru|Науру|ناورو|Nauru|নাউরু|Nauru|Nauru|نائورو|Nauru|नाउरु|Nauru|Nauru|ナウル|Науру|나우루|နော်ရူး|Nauru|Nauru|Nauru|Науру|نؤرو|Nauru|Nauru|瑙鲁',
    'NU': 'Niue|Ниуэ|نيوي|Niue|নিউয়ে|Niue|Niue|نیوئه|Niue|नीयू|Niue|Niue|ニウエ|Ниуэ|니우에|နီဥူအေ|Niue|Niue|Niue|Ніуе|نیئو|Niue|Niue|纽埃',
    'NZ': 'New Zealand|Новая Зеландия|نيوزيلندا|Yeni Zelandiya|নিউজিল্যান্ড|Neuseeland|Nueva Zelanda|نیوزیلند|Nouvelle-Zélande|न्यूज़ीलैंड|Selandia Baru|Nuova Zelanda|ニュージーランド|Жаңа Зеландия|뉴질랜드|နယူးဇီလန်|Nowa Zelandia|Nova Zelândia|Yeni Zelanda|Нова Зеландія|نیوزی لینڈ|Yangi Zelandiya|New Zealand|新西兰',
    'OM': 'Oman|Оман|عُمان|Oman|ওমান|Oman|Omán|عمان|Oman|ओमान|Oman|Oman|オマーン|Оман|오만|အိုမန်|Oman|Omã|Umman|Оман|عمان|Ummon|Oman|阿曼',
    'PA': 'Panama|Панама|بنما|Panama|পানামা|Panama|Panamá|پاناما|Panama|पनामा|Panama|Panama|パナマ|Панама|파나마|ပနားမား|Panama|Panamá|Panama|Панама|پانامہ|Panama|Panama|巴拿马',
    'PE': 'Peru|Перу|بيرو|Peru|পেরু|Peru|Perú|پرو|Pérou|पेरू|Peru|Perù|ペルー|Перу|페루|ပီရူး|Peru|Peru|Peru|Перу|پیرو|Peru|Peru|秘鲁',
    'PF': 'French Polynesia|Французская Полинезия|بولينيزيا الفرنسية|Fransa Polineziyası|ফরাসি পলিনেশিয়া|Französisch-Polynesien|Polinesia Francesa|پلی\u200cنزی فرانسه|Polynésie française|फ़्रेंच पोलिनेशिया|Polinesia Prancis|Polinesia Francese|仏領ポリネシア|Француз Полинезиясы|프랑스령 폴리네시아|ပြင်သစ် ပေါ်လီနီးရှား|Polinezja Francuska|Polinésia Francesa|Fransız Polinezyası|Французька Полінезія|فرانسیسی پولینیشیا|Fransuz Polineziyasi|Polynesia thuộc Pháp|法属波利尼西亚',
    'PG': 'Papua New Guinea|Папуа — Новая Гвинея|بابوا غينيا الجديدة|Papua-Yeni Qvineya|পাপুয়া নিউ গিনি|Papua-Neuguinea|Papúa Nueva Guinea|پاپوا گینهٔ نو|Papouasie-Nouvelle-Guinée|पापुआ न्यू गिनी|Papua Nugini|Papua Nuova Guinea|パプアニューギニア|Папуа — Жаңа Гвинея|파푸아뉴기니|ပါပူအာ နယူးဂီနီ|Papua-Nowa Gwinea|Papua-Nova Guiné|Papua Yeni Gine|Папуа-Нова Гвінея|پاپوآ نیو گنی|Papua – Yangi Gvineya|Papua New Guinea|巴布亚新几内亚',
    'PH': 'Philippines|Филиппины|الفلبين|Filippin|ফিলিপাইন|Philippinen|Filipinas|فیلیپین|Philippines|फ़िलिपींस|Filipina|Filippine|フィリピン|Филиппин аралдары|필리핀|ဖိလစ်ပိုင်|Filipiny|Filipinas|Filipinler|Філіппіни|فلپائن|Filippin|Philippines|菲律宾',
    'PK': 'Pakistan|Пакистан|باكستان|Pakistan|পাকিস্তান|Pakistan|Pakistán|پاکستان|Pakistan|पाकिस्तान|Pakistan|Pakistan|パキスタン|Пәкістан|파키스탄|ပါကစ္စတန်|Pakistan|Paquistão|Pakistan|Пакистан|پاکستان|Pokiston|Pakistan|巴基斯坦',
    'PL': 'Poland|Польша|بولندا|Polşa|পোল্যান্ড|Polen|Polonia|لهستان|Pologne|पोलैंड|Polandia|Polonia|ポーランド|Польша|폴란드|ပိုလန်|Polska|Polônia|Polonya|Польща|پولینڈ|Polsha|Ba Lan|波兰',
    'PM': 'St. Pierre & Miquelon|Сен-Пьер и Микелон|سان بيير ومكويلون|Müqəddəs Pyer və Mikelon|সেন্ট পিয়ের ও মিকুয়েলন|St. Pierre und Miquelon|San Pedro y Miquelón|سن پیر و میکلن|Saint-Pierre-et-Miquelon|सेंट पिएरे और मिक्वेलान|Saint Pierre dan Miquelon|Saint-Pierre e Miquelon|サンピエール島・ミクロン島|Сен-Пьер және Микелон|생피에르 미클롱|စိန့်ပီအဲရ်နှင့် မီကွီလွန်|Saint-Pierre i Miquelon|São Pedro e Miquelão|Saint Pierre ve Miquelon|Сен-Пʼєр і Мікелон|سینٹ پیئر اور میکلیئون|Sen-Pyer va Mikelon|Saint Pierre và Miquelon|圣皮埃尔和密克隆群岛',
    'PN': 'Pitcairn Islands|о-ва Питкэрн|جزر بيتكيرن|Pitkern adaları|পিটকেয়ার্ন দ্বীপপুঞ্জ|Pitcairninseln|Islas Pitcairn|جزایر پیت\u200cکرن|Îles Pitcairn|पिटकैर्न द्वीपसमूह|Kepulauan Pitcairn|Isole Pitcairn|ピトケアン諸島|Питкэрн аралдары|핏케언 제도|ပစ်တ်ကိန်းကျွန်းစု|Pitcairn|Ilhas Pitcairn|Pitcairn Adaları|Острови Піткерн|پٹکائرن جزائر|Pitkern orollari|Quần đảo Pitcairn|皮特凯恩群岛',
    'PR': 'Puerto Rico|Пуэрто-Рико|بورتوريكو|Puerto Riko|পুয়ের্তো রিকো|Puerto Rico|Puerto Rico|پورتوریکو|Porto Rico|पोर्टो रिको|Puerto Riko|Portorico|プエルトリコ|Пуэрто-Рико|푸에르토리코|ပေါ်တိုရီကို|Portoryko|Porto Rico|Porto Riko|Пуерто-Рико|پیورٹو ریکو|Puerto-Riko|Puerto Rico|波多黎各',
    'PS': 'Palestinian Territories|Палестинские территории|الأراضي الفلسطينية|Fələstin Əraziləri|ফিলিস্তিনি ভূখণ্ড|Palästinensische Autonomiegebiete|Territorios Palestinos|سرزمین\u200cهای فلسطینی|Territoires palestiniens|फ़िलिस्तीनी क्षेत्र|Wilayah Palestina|Territori Palestinesi|パレスチナ自治区|Палестина аймақтары|팔레스타인 지구|ပါလက်စတိုင်း ပိုင်နက်|Terytoria Palestyńskie|Territórios palestinos|Filistin Bölgeleri|Палестинські території|فلسطینی خطے|Falastin hududlari|Lãnh thổ Palestine|巴勒斯坦领土',
    'PT': 'Portugal|Португалия|البرتغال|Portuqaliya|পর্তুগাল|Portugal|Portugal|پرتغال|Portugal|पुर्तगाल|Portugal|Portogallo|ポルトガル|Португалия|포르투갈|ပေါ်တူဂီ|Portugalia|Portugal|Portekiz|Португалія|پرتگال|Portugaliya|Bồ Đào Nha|葡萄牙',
    'PW': 'Palau|Палау|بالاو|Palau|পালাউ|Palau|Palaos|پالائو|Palaos|पलाऊ|Palau|Palau|パラオ|Палау|팔라우|ပလာအို|Palau|Palau|Palau|Палау|پلاؤ|Palau|Palau|帕劳',
    'PY': 'Paraguay|Парагвай|باراغواي|Paraqvay|প্যারাগুয়ে|Paraguay|Paraguay|پاراگوئه|Paraguay|पराग्वे|Paraguay|Paraguay|パラグアイ|Парагвай|파라과이|ပါရာဂွေး|Paragwaj|Paraguai|Paraguay|Парагвай|پیراگوئے|Paragvay|Paraguay|巴拉圭',
    'QA': 'Qatar|Катар|قطر|Qətər|কাতার|Katar|Catar|قطر|Qatar|क़तर|Qatar|Qatar|カタール|Катар|카타르|ကာတာ|Katar|Catar|Katar|Катар|قطر|Qatar|Qatar|卡塔尔',
    'RE': 'Réunion|Реюньон|روينيون|Reyunyon|রিইউনিয়ন|Réunion|Reunión|رئونیون|La Réunion|रियूनियन|Réunion|Riunione|レユニオン|Реюньон|레위니옹|ရီယူနီယန်|Reunion|Reunião|Reunion|Реюньйон|ری یونین|Reyunion|Réunion|留尼汪',
    'RO': 'Romania|Румыния|رومانيا|Rumıniya|রোমানিয়া|Rumänien|Rumanía|رومانی|Roumanie|रोमानिया|Rumania|Romania|ルーマニア|Румыния|루마니아|ရိုမေးနီးယား|Rumunia|Romênia|Romanya|Румунія|رومانیہ|Ruminiya|Romania|罗马尼亚',
    'RS': 'Serbia|Сербия|صربيا|Serbiya|সার্বিয়া|Serbien|Serbia|صربستان|Serbie|सर्बिया|Serbia|Serbia|セルビア|Сербия|세르비아|ဆားဘီးယား|Serbia|Sérvia|Sırbistan|Сербія|سربیا|Serbiya|Serbia|塞尔维亚',
    'RU': 'Russia|Россия|روسيا|Rusiya|রাশিয়া|Russland|Rusia|روسیه|Russie|रूस|Rusia|Russia|ロシア|Ресей|러시아|ရုရှား|Rosja|Rússia|Rusya|Росія|روس|Rossiya|Nga|俄罗斯',
    'RW': 'Rwanda|Руанда|رواندا|Ruanda|রুয়ান্ডা|Ruanda|Ruanda|رواندا|Rwanda|रवांडा|Rwanda|Ruanda|ルワンダ|Руанда|르완다|ရဝန်ဒါ|Rwanda|Ruanda|Ruanda|Руанда|روانڈا|Ruanda|Rwanda|卢旺达',
    'SA': 'Saudi Arabia|Саудовская Аравия|المملكة العربية السعودية|Səudiyyə Ərəbistanı|সৌদি আরব|Saudi-Arabien|Arabia Saudí|عربستان سعودی|Arabie saoudite|सऊदी अरब|Arab Saudi|Arabia Saudita|サウジアラビア|Сауд Арабиясы|사우디아라비아|ဆော်ဒီအာရေးဘီးယား|Arabia Saudyjska|Arábia Saudita|Suudi Arabistan|Саудівська Аравія|سعودی عرب|Saudiya Arabistoni|Ả Rập Xê-út|沙特阿拉伯',
    'SB': 'Solomon Islands|Соломоновы о-ва|جزر سليمان|Solomon adaları|সলোমন দ্বীপপুঞ্জ|Salomonen|Islas Salomón|جزایر سلیمان|Îles Salomon|सोलोमन द्वीपसमूह|Kepulauan Solomon|Isole Salomone|ソロモン諸島|Соломон аралдары|솔로몬 제도|ဆော်လမွန်ကျွန်းစု|Wyspy Salomona|Ilhas Salomão|Solomon Adaları|Соломонові Острови|سولومن آئلینڈز|Solomon orollari|Quần đảo Solomon|所罗门群岛',
    'SC': 'Seychelles|Сейшельские о-ва|سيشل|Seyşel adaları|সিসিলি|Seychellen|Seychelles|سیشل|Seychelles|सेशेल्स|Seychelles|Seychelles|セーシェル|Сейшель аралдары|세이셸|ဆေးရှဲ|Seszele|Seicheles|Seyşeller|Сейшельські Острови|سشلیز|Seyshel orollari|Seychelles|塞舌尔',
    'SD': 'Sudan|Судан|السودان|Sudan|সুদান|Sudan|Sudán|سودان|Soudan|सूडान|Sudan|Sudan|スーダン|Судан|수단|ဆူဒန်|Sudan|Sudão|Sudan|Судан|سوڈان|Sudan|Sudan|苏丹',
    'SE': 'Sweden|Швеция|السويد|İsveç|সুইডেন|Schweden|Suecia|سوئد|Suède|स्वीडन|Swedia|Svezia|スウェーデン|Швеция|스웨덴|ဆွီဒင်|Szwecja|Suécia|İsveç|Швеція|سویڈن|Shvetsiya|Thụy Điển|瑞典',
    'SG': 'Singapore|Сингапур|سنغافورة|Sinqapur|সিঙ্গাপুর|Singapur|Singapur|سنگاپور|Singapour|सिंगापुर|Singapura|Singapore|シンガポール|Сингапур|싱가포르|စင်္ကာပူ|Singapur|Singapura|Singapur|Сінгапур|سنگاپور|Singapur|Singapore|新加坡',
    'SH': 'St. Helena, Ascension & Tristan da Cunha|о-в Св. Елены|سانت هيلينا|Müqəddəs Yelena|সেন্ট হেলেনা|St. Helena|Santa Elena|سنت هلن|Sainte-Hélène|सेंट हेलेना|Saint Helena|Sant’Elena|セントヘレナ|Әулие Елена аралы|세인트헬레나|စိန့်ဟယ်လယ်နာ|Wyspa Świętej Heleny|Santa Helena|Saint Helena|Острів Святої Єлени|سینٹ ہیلینا|Muqaddas Yelena oroli|St. Helena|圣赫勒拿',
    'SI': 'Slovenia|Словения|سلوفينيا|Sloveniya|স্লোভেনিয়া|Slowenien|Eslovenia|اسلوونی|Slovénie|स्लोवेनिया|Slovenia|Slovenia|スロベニア|Словения|슬로베니아|ဆလိုဗေးနီးယား|Słowenia|Eslovênia|Slovenya|Словенія|سلووینیا|Sloveniya|Slovenia|斯洛文尼亚',
    'SJ': 'Svalbard & Jan Mayen|Шпицберген и Ян-Майен|سفالبارد وجان ماين|Svalbard və Yan-Mayen|স্বালবার্ড ও জান মেয়েন|Spitzbergen und Jan Mayen|Svalbard y Jan Mayen|سوالبارد و یان ماین|Svalbard et Jan Mayen|स्वालबार्ड और जान मायेन|Kepulauan Svalbard dan Jan Mayen|Svalbard e Jan Mayen|スバールバル諸島・ヤンマイエン島|Шпицберген және Ян-Майен|스발바르제도-얀마웬섬|စဗိုလ်ဘတ်နှင့်ဂျန်မေရန်|Svalbard i Jan Mayen|Svalbard e Jan Mayen|Svalbard ve Jan Mayen|Шпіцберген та Ян-Маєн|سوالبرڈ اور جان ماین|Shpitsbergen va Yan-Mayen|Svalbard và Jan Mayen|斯瓦尔巴和扬马延',
    'SK': 'Slovakia|Словакия|سلوفاكيا|Slovakiya|স্লোভাকিয়া|Slowakei|Eslovaquia|اسلواکی|Slovaquie|स्लोवाकिया|Slovakia|Slovacchia|スロバキア|Словакия|슬로바키아|ဆလိုဗက်ကီးယား|Słowacja|Eslováquia|Slovakya|Словаччина|سلوواکیہ|Slovakiya|Slovakia|斯洛伐克',
    'SL': 'Sierra Leone|Сьерра-Леоне|سيراليون|Syerra-Leone|সিয়েরা লিওন|Sierra Leone|Sierra Leona|سیرالئون|Sierra Leone|सिएरा लियोन|Sierra Leone|Sierra Leone|シエラレオネ|Сьерра-Леоне|시에라리온|ဆီယာရာ လီယွန်း|Sierra Leone|Serra Leoa|Sierra Leone|Сьєрра-Леоне|سیرالیون|Syerra-Leone|Sierra Leone|塞拉利昂',
    'SM': 'San Marino|Сан-Марино|سان مارينو|San-Marino|সান মারিনো|San Marino|San Marino|سان\u200cمارینو|Saint-Marin|सैन मेरीनो|San Marino|San Marino|サンマリノ|Сан-Марино|산마리노|ဆန်မာရီနို|San Marino|San Marino|San Marino|Сан-Марино|سان مارینو|San-Marino|San Marino|圣马力诺',
    'SN': 'Senegal|Сенегал|السنغال|Seneqal|সেনেগাল|Senegal|Senegal|سنگال|Sénégal|सेनेगल|Senegal|Senegal|セネガル|Сенегал|세네갈|ဆီနီဂေါ|Senegal|Senegal|Senegal|Сенегал|سینیگل|Senegal|Senegal|塞内加尔',
    'SO': 'Somalia|Сомали|الصومال|Somali|সোমালিয়া|Somalia|Somalia|سومالی|Somalie|सोमालिया|Somalia|Somalia|ソマリア|Сомали|소말리아|ဆိုမာလီယာ|Somalia|Somália|Somali|Сомалі|صومالیہ|Somali|Somalia|索马里',
    'SR': 'Suriname|Суринам|سورينام|Surinam|সুরিনাম|Suriname|Surinam|سورینام|Suriname|सूरीनाम|Suriname|Suriname|スリナム|Суринам|수리남|ဆူရာနမ်|Surinam|Suriname|Surinam|Суринам|سورینام|Surinam|Suriname|苏里南',
    'SS': 'South Sudan|Южный Судан|جنوب السودان|Cənubi Sudan|দক্ষিণ সুদান|Südsudan|Sudán del Sur|سودان جنوبی|Soudan du Sud|दक्षिण सूडान|Sudan Selatan|Sud Sudan|南スーダン|Оңтүстік Судан|남수단|တောင် ဆူဒန်|Sudan Południowy|Sudão do Sul|Güney Sudan|Південний Судан|جنوبی سوڈان|Janubiy Sudan|Nam Sudan|南苏丹',
    'ST': 'São Tomé & Príncipe|Сан-Томе и Принсипи|ساو تومي وبرينسيبي|San-Tome və Prinsipi|সাওটোমা ও প্রিন্সিপি|São Tomé und Príncipe|Santo Tomé y Príncipe|سائوتومه و پرینسیپ|Sao Tomé-et-Principe|साओ टोम और प्रिंसिपे|Sao Tome dan Principe|São Tomé e Príncipe|サントメ・プリンシペ|Сан-Томе және Принсипи|상투메 프린시페|ဆောင်တူမေးနှင့် ပရင်စီပီ|Wyspy Świętego Tomasza i Książęca|São Tomé e Príncipe|Sao Tome ve Principe|Сан-Томе і Принсіпі|ساؤ ٹومے اور پرنسپے|San-Tome va Prinsipi|São Tomé và Príncipe|圣多美和普林西比',
    'SV': 'El Salvador|Сальвадор|السلفادور|Salvador|এল সালভেদর|El Salvador|El Salvador|السالوادور|Salvador|अल सल्वाडोर|El Salvador|El Salvador|エルサルバドル|Сальвадор|엘살바도르|အယ်လ်ဆာဗေးဒိုး|Salwador|El Salvador|El Salvador|Сальвадор|ال سلواڈور|Salvador|El Salvador|萨尔瓦多',
    'SX': 'Sint Maarten|Синт-Мартен|سانت مارتن|Sint-Marten|সিন্ট মার্টেন|Sint Maarten|Sint Maarten|سنت مارتن|Saint-Martin (partie néerlandaise)|सिंट मार्टिन|Sint Maarten|Sint Maarten|シント・マールテン|Синт-Мартен|신트마르턴|စင့်မာတင်|Sint Maarten|Sint Maarten|Sint Maarten|Сінт-Мартен|سنٹ مارٹن|Sint-Marten|Sint Maarten|荷属圣马丁',
    'SY': 'Syria|Сирия|سوريا|Suriya|সিরিয়া|Syrien|Siria|سوریه|Syrie|सीरिया|Suriah|Siria|シリア|Сирия|시리아|ဆီးရီးယား|Syria|Síria|Suriye|Сирія|شام|Suriya|Syria|叙利亚',
    'SZ': 'Eswatini|Эсватини|إسواتيني|Esvatini|ইসওয়াতিনি|Eswatini|Esuatini|اسواتینی|Eswatini|एस्वाटिनी|eSwatini|Eswatini|エスワティニ|Эсватини|에스와티니|ဆွာဇီလန်|Eswatini|Essuatíni|Esvatini|Есватіні|سواتنی|Svazilend|Eswatini|斯威士兰',
    'TC': 'Turks & Caicos Islands|Тёркс и Кайкос|جزر توركس وكايكوس|Törks və Kaykos adaları|তুর্কস ও কাইকোস দ্বীপপুঞ্জ|Turks- und Caicosinseln|Islas Turcas y Caicos|جزایر تورکس و کایکوس|Îles Turques-et-Caïques|तुर्क और कैकोज़ द्वीपसमूह|Kepulauan Turks dan Caicos|Isole Turks e Caicos|タークス・カイコス諸島|Теркс және Кайкос аралдары|터크스 케이커스 제도|တခ်စ်နှင့်ကာအီကိုစ်ကျွန်းစု|Turks i Caicos|Ilhas Turcas e Caicos|Turks ve Caicos Adaları|Острови Теркс і Кайкос|ٹرکس اور کیکوس جزائر|Turks va Kaykos orollari|Quần đảo Turks và Caicos|特克斯和凯科斯群岛',
    'TD': 'Chad|Чад|تشاد|Çad|চাদ|Tschad|Chad|چاد|Tchad|चाड|Chad|Ciad|チャド|Чад|차드|ချဒ်|Czad|Chade|Çad|Чад|چاڈ|Chad|Chad|乍得',
    'TF': 'French Southern and Antarctic Lands|Французские Южные территории|الأقاليم الجنوبية الفرنسية|Fransanın Cənub Əraziləri|ফরাসি দক্ষিণ এবং অ্যান্টার্কটিক ভূমি|Französische Süd- und Antarktisgebiete|Territorios Australes Franceses|سرزمین\u200cهای جنوبی فرانسه|Terres australes françaises|फ़्रांसीसी दक्षिणी क्षेत्र|Wilayah Selatan Prancis|Terre Australi Francesi|仏領極南諸島|Францияның оңтүстік аймақтары|프랑스령 남방 지역|ပြင်သစ် တောင်ပိုင်း ပိုင်နက်များ|Francuskie Terytoria Południowe i Antarktyczne|Territórios Franceses do Sul|Fransız Güney Toprakları|Французькі Південні Території|فرانسیسی جنوبی خطے|Fransuz Janubiy hududlari|Lãnh thổ phía Nam Thuộc Pháp|法属南部领地',
    'TG': 'Togo|Того|توغو|Toqo|টোগো|Togo|Togo|توگو|Togo|टोगो|Togo|Togo|トーゴ|Того|토고|တိုဂို|Togo|Togo|Togo|Того|ٹوگو|Togo|Togo|多哥',
    'TH': 'Thailand|Таиланд|تايلاند|Tailand|থাইল্যান্ড|Thailand|Tailandia|تایلند|Thaïlande|थाईलैंड|Thailand|Thailandia|タイ|Таиланд|태국|ထိုင်း|Tajlandia|Tailândia|Tayland|Таїланд|تھائی لینڈ|Tailand|Thái Lan|泰国',
    'TJ': 'Tajikistan|Таджикистан|طاجيكستان|Tacikistan|তাজিকিস্তান|Tadschikistan|Tayikistán|تاجیکستان|Tadjikistan|ताजिकिस्तान|Tajikistan|Tagikistan|タジキスタン|Тәжікстан|타지키스탄|တာဂျီကစ္စတန်|Tadżykistan|Tadjiquistão|Tacikistan|Таджикистан|تاجکستان|Tojikiston|Tajikistan|塔吉克斯坦',
    'TK': 'Tokelau|Токелау|توكيلاو|Tokelau|টোকেলাউ|Tokelau|Tokelau|توکلائو|Tokelau|तोकेलाउ|Tokelau|Tokelau|トケラウ|Токелау|토켈라우|တိုကလောင်|Tokelau|Tokelau|Tokelau|Токелау|ٹوکیلاؤ|Tokelau|Tokelau|托克劳',
    'TL': 'Timor-Leste|Восточный Тимор|تيمور - ليشتي|Şərqi Timor|তিমুর-লেস্তে|Timor-Leste|Timor-Leste|تیمور-لسته|Timor oriental|तिमोर-लेस्त|Timor Leste|Timor Est|東ティモール|Тимор-Лесте|동티모르|အရှေ့တီမော|Timor Wschodni|Timor-Leste|Timor-Leste|Тимор-Лешті|تیمور لیسٹ|Timor-Leste|Timor-Leste|东帝汶',
    'TM': 'Turkmenistan|Туркменистан|تركمانستان|Türkmənistan|তুর্কমেনিস্তান|Turkmenistan|Turkmenistán|ترکمنستان|Turkménistan|तुर्कमेनिस्तान|Turkmenistan|Turkmenistan|トルクメニスタン|Түрікменстан|투르크메니스탄|တာ့ခ်မင်နစ္စတန်|Turkmenistan|Turcomenistão|Türkmenistan|Туркменістан|ترکمانستان|Turkmaniston|Turkmenistan|土库曼斯坦',
    'TN': 'Tunisia|Тунис|تونس|Tunis|তিউনিসিয়া|Tunesien|Túnez|تونس|Tunisie|ट्यूनीशिया|Tunisia|Tunisia|チュニジア|Тунис|튀니지|တူနီးရှား|Tunezja|Tunísia|Tunus|Туніс|تونس|Tunis|Tunisia|突尼斯',
    'TO': 'Tonga|Тонга|تونغا|Tonqa|টোঙ্গা|Tonga|Tonga|تونگا|Tonga|टोंगा|Tonga|Tonga|トンガ|Тонга|통가|တွန်ဂါ|Tonga|Tonga|Tonga|Тонга|ٹونگا|Tonga|Tonga|汤加',
    'TR': 'Türkiye|Турция|تركيا|Türkiyə|তুরস্ক|Türkei|Turquía|ترکیه|Turquie|तुर्किये|Turki|Turchia|トルコ|Түркия|튀르키예|တူရကီ|Turcja|Turquia|Türkiye|Туреччина|ترکیہ|Turkiya|Thổ Nhĩ Kỳ|土耳其',
    'TT': 'Trinidad & Tobago|Тринидад и Тобаго|ترينيداد وتوباغو|Trinidad və Tobaqo|ত্রিনিদাদ ও টোবাগো|Trinidad und Tobago|Trinidad y Tobago|ترینیداد و توباگو|Trinité-et-Tobago|त्रिनिदाद और टोबैगो|Trinidad dan Tobago|Trinidad e Tobago|トリニダード・トバゴ|Тринидад және Тобаго|트리니다드 토바고|ထရီနီဒတ်နှင့် တိုဘက်ဂို|Trynidad i Tobago|Trinidad e Tobago|Trinidad ve Tobago|Тринідад і Тобаго|ترینیداد اور ٹوباگو|Trinidad va Tobago|Trinidad và Tobago|特立尼达和多巴哥',
    'TV': 'Tuvalu|Тувалу|توفالو|Tuvalu|টুভালু|Tuvalu|Tuvalu|تووالو|Tuvalu|तुवालू|Tuvalu|Tuvalu|ツバル|Тувалу|투발루|တူဗားလူ|Tuvalu|Tuvalu|Tuvalu|Тувалу|ٹووالو|Tuvalu|Tuvalu|图瓦卢',
    'TW': 'Taiwan|Тайвань|تايوان|Tayvan|তাইওয়ান|Taiwan|Taiwán|تایوان|Taïwan|ताइवान|Taiwan|Taiwan|台湾|Тайвань|대만|ထိုင်ဝမ်|Tajwan|Taiwan|Tayvan|Тайвань|تائیوان|Tayvan|Đài Loan|台湾',
    'TZ': 'Tanzania|Танзания|تنزانيا|Tanzaniya|তাঞ্জানিয়া|Tansania|Tanzania|تانزانیا|Tanzanie|तंज़ानिया|Tanzania|Tanzania|タンザニア|Танзания|탄자니아|တန်ဇန်းနီးယား|Tanzania|Tanzânia|Tanzanya|Танзанія|تنزانیہ|Tanzaniya|Tanzania|坦桑尼亚',
    'UA': 'Ukraine|Украина|أوكرانيا|Ukrayna|ইউক্রেন|Ukraine|Ucrania|اوکراین|Ukraine|यूक्रेन|Ukraina|Ucraina|ウクライナ|Украина|우크라이나|ယူကရိန်း|Ukraina|Ucrânia|Ukrayna|Україна|یوکرین|Ukraina|Ukraina|乌克兰',
    'UG': 'Uganda|Уганда|أوغندا|Uqanda|উগান্ডা|Uganda|Uganda|اوگاندا|Ouganda|युगांडा|Uganda|Uganda|ウガンダ|Уганда|우간다|ယူဂန်းဒါး|Uganda|Uganda|Uganda|Уганда|یوگنڈا|Uganda|Uganda|乌干达',
    'UM': 'U.S. Outlying Islands|Внешние малые о-ва (США)|جزر الولايات المتحدة النائية|ABŞ-a bağlı kiçik adacıqlar|মার্কিন যুক্তরাষ্ট্রের পার্শ্ববর্তী দ্বীপপুঞ্জ|Amerikanische Überseeinseln|Islas menores alejadas de EE. UU.|جزایر دورافتادهٔ ایالات متحده|Îles mineures éloignées des États-Unis|यू॰एस॰ आउटलाइंग द्वीपसमूह|Kepulauan Terluar AS|Isole Minori Esterne degli Stati Uniti|合衆国領有小離島|АҚШ-тың сыртқы кіші аралдары|미국령 해외 제도|ယူနိုက်တက်စတိတ် ကျွန်းနိုင်ငံများ|Dalekie Wyspy Mniejsze Stanów Zjednoczonych|Ilhas Menores Distantes dos EUA|ABD Küçük Harici Adaları|Віддалені острови США|امریکہ سے باہر کے چھوٹے جزائز|AQSH yondosh orollari|Các tiểu đảo xa của Hoa Kỳ|美国本土外小岛屿',
    'US': 'United States|Соединенные Штаты|الولايات المتحدة|Amerika Birləşmiş Ştatları|মার্কিন যুক্তরাষ্ট্র|Vereinigte Staaten|Estados Unidos|ایالات متحده|États-Unis|संयुक्त राज्य|Amerika Serikat|Stati Uniti|アメリカ合衆国|Америка Құрама Штаттары|미국|အမေရိကန် ပြည်ထောင်စု|Stany Zjednoczone|Estados Unidos|Amerika Birleşik Devletleri|Сполучені Штати|ریاست ہائے متحدہ امریکہ|Amerika Qo‘shma Shtatlari|Hoa Kỳ|美国',
    'UY': 'Uruguay|Уругвай|أورغواي|Uruqvay|উরুগুয়ে|Uruguay|Uruguay|اروگوئه|Uruguay|उरूग्वे|Uruguay|Uruguay|ウルグアイ|Уругвай|우루과이|ဥရုဂွေး|Urugwaj|Uruguai|Uruguay|Уругвай|یوروگوئے|Urugvay|Uruguay|乌拉圭',
    'UZ': 'Uzbekistan|Узбекистан|أوزبكستان|Özbəkistan|উজবেকিস্তান|Usbekistan|Uzbekistán|ازبکستان|Ouzbékistan|उज़्बेकिस्तान|Uzbekistan|Uzbekistan|ウズベキスタン|Өзбекстан|우즈베키스탄|ဥဇဘက်ကစ္စတန်|Uzbekistan|Uzbequistão|Özbekistan|Узбекистан|ازبکستان|Oʻzbekiston|Uzbekistan|乌兹别克斯坦',
    'VA': 'Vatican City|Ватикан|الفاتيكان|Vatikan|ভ্যাটিকান সিটি|Vatikanstadt|Ciudad del Vaticano|واتیکان|État de la Cité du Vatican|वेटिकन सिटी|Vatikan|Città del Vaticano|バチカン市国|Ватикан|바티칸 시국|ဗာတီကန်စီးတီး|Watykan|Cidade do Vaticano|Vatikan|Ватикан|ویٹیکن سٹی|Vatikan|Thành Vatican|梵蒂冈',
    'VC': 'St. Vincent & Grenadines|Сент-Винсент и Гренадины|سانت فنسنت وجزر غرينادين|Sent-Vinsent və Qrenadinlər|সেন্ট ভিনসেন্ট ও গ্রেনাডিনস|St. Vincent und die Grenadinen|San Vicente y las Granadinas|سنت وینسنت و گرنادین|Saint-Vincent-et-les Grenadines|सेंट विंसेंट और ग्रेनाडाइंस|Saint Vincent dan Grenadine|Saint Vincent e Grenadine|セントビンセント及びグレナディーン諸島|Сент-Винсент және Гренадин аралдары|세인트빈센트그레나딘|စိန့်ဗင်းဆင့်နှင့် ဂရိနေဒိုင်|Saint Vincent i Grenadyny|São Vicente e Granadinas|Saint Vincent ve Grenadinler|Сент-Вінсент і Гренадіни|سینٹ ونسنٹ اور گرینیڈائنز|Sent-Vinsent va Grenadin|St. Vincent và Grenadines|圣文森特和格林纳丁斯',
    'VE': 'Venezuela|Венесуэла|فنزويلا|Venesuela|ভেনেজুয়েলা|Venezuela|Venezuela|ونزوئلا|Venezuela|वेनेज़ुएला|Venezuela|Venezuela|ベネズエラ|Венесуэла|베네수엘라|ဗင်နီဇွဲလား|Wenezuela|Venezuela|Venezuela|Венесуела|وینزوئیلا|Venesuela|Venezuela|委内瑞拉',
    'VG': 'British Virgin Islands|Виргинские о-ва (Великобритания)|جزر فيرجن البريطانية|Britaniyanın Virgin adaları|ব্রিটিশ ভার্জিন দ্বীপপুঞ্জ|Britische Jungferninseln|Islas Vírgenes Británicas|جزایر ویرجین بریتانیا|Îles Vierges britanniques|ब्रिटिश वर्जिन द्वीपसमूह|Kepulauan Virgin Britania Raya|Isole Vergini Britanniche|英領ヴァージン諸島|Британдық Виргин аралдары|영국령 버진아일랜드|ဗြိတိသျှ ဗာဂျင်း ကျွန်းစု|Brytyjskie Wyspy Dziewicze|Ilhas Virgens Britânicas|Britanya Virjin Adaları|Британські Віргінські Острови|برٹش ورجن آئلینڈز|Britaniya Virgin orollari|Quần đảo Virgin thuộc Anh|英属维尔京群岛',
    'VI': 'U.S. Virgin Islands|Виргинские о-ва (США)|جزر فيرجن الأمريكية|ABŞ Virgin adaları|মার্কিন যুক্তরাষ্ট্রীয় ভার্জিন দ্বীপপুঞ্জ|Amerikanische Jungferninseln|Islas Vírgenes de EE. UU.|جزایر ویرجین ایالات متحده|Îles Vierges des États-Unis|यू॰एस॰ वर्जिन द्वीपसमूह|Kepulauan Virgin Amerika Serikat|Isole Vergini Americane|米領ヴァージン諸島|АҚШ-тың Виргин аралдары|미국령 버진아일랜드|ယူအက်စ် ဗာဂျင်း ကျွန်းစု|Wyspy Dziewicze Stanów Zjednoczonych|Ilhas Virgens Americanas|ABD Virjin Adaları|Віргінські Острови (США)|امریکی ورجن آئلینڈز|AQSH Virgin orollari|Quần đảo Virgin thuộc Hoa Kỳ|美属维尔京群岛',
    'VN': 'Vietnam|Вьетнам|فيتنام|Vyetnam|ভিয়েতনাম|Vietnam|Vietnam|ویتنام|Viêt Nam|वियतनाम|Vietnam|Vietnam|ベトナム|Вьетнам|베트남|ဗီယက်နမ်|Wietnam|Vietnã|Vietnam|Вʼєтнам|ویتنام|Vyetnam|Việt Nam|越南',
    'VU': 'Vanuatu|Вануату|فانواتو|Vanuatu|ভানুয়াটু|Vanuatu|Vanuatu|وانواتو|Vanuatu|वनुआतू|Vanuatu|Vanuatu|バヌアツ|Вануату|바누아투|ဗနွားတူ|Vanuatu|Vanuatu|Vanuatu|Вануату|وینوآٹو|Vanuatu|Vanuatu|瓦努阿图',
    'WF': 'Wallis & Futuna|Уоллис и Футуна|جزر والس وفوتونا|Uollis və Futuna|ওয়ালিস ও ফুটুনা|Wallis und Futuna|Wallis y Futuna|والیس و فوتونا|Wallis-et-Futuna|वालिस और फ़्यूचूना|Kepulauan Wallis dan Futuna|Wallis e Futuna|ウォリス・フツナ|Уоллис және Футуна|왈리스-푸투나 제도|ဝေါလစ်နှင့် ဖူကျူးနား|Wallis i Futuna|Wallis e Futuna|Wallis ve Futuna|Уолліс і Футуна|ویلیز اور فیوٹیونا|Uollis va Futuna|Wallis và Futuna|瓦利斯和富图纳',
    'WS': 'Samoa|Самоа|ساموا|Samoa|সামোয়া|Samoa|Samoa|ساموآ|Samoa|समोआ|Samoa|Samoa|サモア|Самоа|사모아|ဆမိုးအား|Samoa|Samoa|Samoa|Самоа|ساموآ|Samoa|Samoa|萨摩亚',
    'YE': 'Yemen|Йемен|اليمن|Yəmən|ইয়েমেন|Jemen|Yemen|یمن|Yémen|यमन|Yaman|Yemen|イエメン|Йемен|예멘|ယီမင်|Jemen|Iêmen|Yemen|Ємен|یمن|Yaman|Yemen|也门',
    'YT': 'Mayotte|Майотта|مايوت|Mayot|মায়োত্তে|Mayotte|Mayotte|مایوت|Mayotte|मायोते|Mayotte|Mayotte|マヨット|Майотта|마요트|မေယော့|Majotta|Mayotte|Mayotte|Майотта|مایوٹ|Mayotta|Mayotte|马约特',
    'ZA': 'South Africa|Южно-Африканская Республика|جنوب أفريقيا|Cənub Afrika|দক্ষিণ আফ্রিকা|Südafrika|Sudáfrica|افریقای جنوبی|Afrique du Sud|दक्षिण अफ़्रीका|Afrika Selatan|Sudafrica|南アフリカ|Оңтүстік Африка|남아프리카|တောင်အာဖရိက|Republika Południowej Afryki|África do Sul|Güney Afrika|Південно-Африканська Республіка|جنوبی افریقہ|Janubiy Afrika Respublikasi|Nam Phi|南非',
    'ZM': 'Zambia|Замбия|زامبيا|Zambiya|জাম্বিয়া|Sambia|Zambia|زامبیا|Zambie|ज़ाम्बिया|Zambia|Zambia|ザンビア|Замбия|잠비아|ဇမ်ဘီယာ|Zambia|Zâmbia|Zambiya|Замбія|زامبیا|Zambiya|Zambia|赞比亚',
    'ZW': 'Zimbabwe|Зимбабве|زيمبابوي|Zimbabve|জিম্বাবোয়ে|Simbabwe|Zimbabue|زیمبابوه|Zimbabwe|ज़िम्बाब्वे|Zimbabwe|Zimbabwe|ジンバブエ|Зимбабве|짐바브웨|ဇင်ဘာဘွေ|Zimbabwe|Zimbábue|Zimbabve|Зімбабве|زمبابوے|Zimbabve|Zimbabwe|津巴布韦',
}
COUNTRY_NAMES = {lang: {} for lang in LABELS}
for _code, _row in _REGIONS.items():
    for _lang, _name in zip(_REGION_LANGS, _row.split('|'), strict=True):
        COUNTRY_NAMES[_lang][_code] = _name


# The Android release already packs Steven Black's reviewed hosts (MIT) as a
# Mihomo domain trie. Exact names have the same bitmaps and labels in sing-box.
_ADS_HASH = '90098d98ed467edadbd429cb592498f2f02e93b26fb5af8c3b080fde28bdac86'
MAX_RULE_BYTES = 1 << 20


def _varint(number):
    data = bytearray()
    while number >= 128:
        data.append((number & 127) | 128)
        number >>= 7
    return data + bytes([number])


def _zstd(data):
    # Use the runner's compressor when present. No install or download is required.
    if executable := shutil.which('zstd'):
        return subprocess.run([executable, '-q', '-9', '-c'], input=data, capture_output=True,
                              check=True, timeout=15).stdout
    # MRS requires a Zstandard frame. Raw blocks need no extra codec on Python 3.11.
    frame = bytearray(b'\x28\xb5\x2f\xfd\xa0' + len(data).to_bytes(4, 'little'))
    for start in range(0, len(data), 131072):
        block = data[start:start + 131072]
        last = start + len(block) == len(data)
        frame.extend(((len(block) << 3) | last).to_bytes(3, 'little'))
        frame.extend(block)
    return bytes(frame)


def ad_files():
    engine = ROOT / 'native/android-vpn/engine'
    path = engine / 'ads.gz'
    if path.is_symlink() or not path.is_file():
        raise ValueError('Missing Android ad list')
    with path.open('rb') as stream:
        packed = stream.read(MAX_RULE_BYTES + 1)
    if len(packed) > MAX_RULE_BYTES or hashlib.sha256(packed).hexdigest() != _ADS_HASH:
        raise ValueError('Review updated Android ad list before repacking')
    trie = gzip.decompress(packed)
    if trie[:1] != b'\x01' or len(trie) > MAX_RULE_BYTES:
        raise ValueError('Bad Android domain set')
    # One default rule with a domain matcher, then the end marker and invert=false.
    rule = bytearray(b'\x01\x00\x02\x00')
    offset = 1
    for width in (8, 8, 1):
        length = int.from_bytes(trie[offset:offset + 8], 'big')
        offset += 8
        end = offset + length * width
        if not length or end > len(trie):
            raise ValueError('Bad Android domain bitmap')
        if offset == 9:
            count = int.from_bytes(trie[offset:end], 'big').bit_count()
        rule.extend(_varint(length))
        rule.extend(trie[offset:end])
        offset = end
    if offset != len(trie):
        raise ValueError('Unexpected Android domain data')
    srs = b'SRS\x02' + zlib.compress(rule + b'\xff\x00', 9)
    mrs = _zstd(b'MRS\x01\x00' + count.to_bytes(8, 'big') + bytes(8) + trie)
    license_text = iphone_profiles._read_bounded(engine / 'ads.LICENSE', 4096)
    if not license_text or max(len(srs), len(mrs)) > MAX_RULE_BYTES:
        raise ValueError('Missing ad license or oversized list')
    license_text += '\nCountry names from Unicode CLDR 49.0\n\n' + UNICODE
    return {'iphone.srs': srs, 'iphone.mrs': mrs, 'iphone.LICENSE': license_text.encode()}


def _unpacked(name, data):
    """The list inside a packed rule file. None: not readable here, or larger than any list of ours."""
    body = b''
    if name == 'iphone.srs' and data.startswith(b'SRS\x02'):
        tool = zlib.decompressobj()
        try:
            body = tool.decompress(data[4:], MAX_RULE_BYTES + 1)
        except zlib.error:
            return None
        if not tool.eof or tool.unused_data:
            return None
    elif name == 'iphone.mrs' and (executable := shutil.which('zstd')):
        with tempfile.TemporaryFile() as packed:
            packed.write(data)
            packed.seek(0)
            with subprocess.Popen([executable, '-q', '-d', '-c'], stdin=packed, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL) as tool:
                body = tool.stdout.read(MAX_RULE_BYTES + 1)
        if tool.returncode:
            return None
    return body if 0 < len(body) <= MAX_RULE_BYTES else None


def _same_rules(published):
    """The signer is another machine. Its zlib or zstd can pack the same list into other bytes."""
    expected = ad_files()
    return published.keys() == expected.keys() and all(
        data == expected[name] or (body := _unpacked(name, data)) is not None and body == _unpacked(name, expected[name])
        for name, data in published.items())


# Legacy subscriptions keep their own allowance. Only files under servers/
# are carried through the existing branch publication allowlist.
LEGACY_BYTES = iphone_profiles.MAX_PROFILES_TOTAL_BYTES
MAX_ALL_BYTES = 4_700_000


def _safe_host(value, *, lookup=False):
    """Parse the whole authority before checking a name, including IDNA and optional ports."""
    if not isinstance(value, str) or not value or '%' in value or any(c.isspace() for c in value):
        return False
    try:
        if not lookup and (value.count(':') == 1 or ']:' in value):
            value, port = links.endpoint(value)
            if not port or len(port) > 5:
                return False
            model.port(port)
        if ('[' in value or ']' in value) and not (value.startswith('[') and value.endswith(']') and ':' in value):
            return False
        host = model.host(value).rstrip('.')
    except model.UnblockError:
        return False
    # A single TLS label isn't looked up. Numeric aliases and localhost still count.
    address = lookup or '.' in host or ':' in host or re.fullmatch(r'0x[a-f0-9]+|[0-9]+', host)
    return not fresh_quality._is_spoofed_host_value(host) and (not address or public_nodes.public_host(host))


def safe_public_node(node):
    if fresh_quality.suspicious_reason(node) or not all(_safe_host(h, lookup=True) for h in dial_hosts(node)):
        return False
    for value in node.options.get('dns', ()):
        try:
            if '://' in value:
                parsed = urlsplit(value)
                if parsed.port == 0:
                    return False
                value = parsed.hostname
            if not _safe_host(value, lookup=True):
                return False
        except ValueError:
            return False
    plugin = node.options.get('plugin-opts', {})
    download = node.options.get('xhttp-opts', {}).get('download-settings', {})
    for settings in (node.options, plugin, download):
        query = settings.get('ech-opts', {}).get('query-server-name')
        if query and not _safe_host(query, lookup=True):
            return False
        for key, value in settings.get('headers', {}).items():
            if key.lower() == 'host' and not _safe_host(value):
                return False
    for value in (node.sni, plugin.get('host'), download.get('servername'), download.get('host'),
                  node.options.get('realm-opts', {}).get('sni'), *fresh_quality._transport_hosts(node)):
        if value and not _safe_host(value):
            return False
    return True


def published_options(line, node):
    """Allow omitted defaults, but no options lost or changed by the parser."""
    try:
        encoded = links.to_link(node)
    except iphone_profiles.UnblockError:
        return False
    if line == encoded:
        return True
    if node.kind == 'vmess':
        # Options and title are inside the encoded JSON, not the query string.
        return False
    endpoint, _, query = line.partition('#')[0].partition('?')
    expected, _, defaults = encoded.partition('#')[0].partition('?')
    # Some client parsers keep a path that the node parser discards.
    return endpoint == expected and Counter(links._pairs(query)) <= Counter(links._pairs(defaults))


def screen_lists(directory):
    """Filter disposable runner copies before probes or merging. Leave signed originals upstream."""
    from fresh_proxies import _read_json_dict, _read_nonempty_text, fresh_servers

    servers = directory / 'servers'
    if directory.is_symlink() or servers.is_symlink():
        raise ValueError('Unsafe list directory')
    summary = _read_json_dict(directory / 'fresh.json')
    changed = False
    count = 0
    files = [directory / 'fresh.txt', directory / 'reliable.txt']
    files.extend(p for p in servers.glob('??.txt') if iphone_profiles._COUNTRY_TXT_RE.fullmatch(p.name))
    for path in files:
        if not path.exists():
            continue
        raw = _read_nonempty_text(path)
        if raw is None and path.is_file() and not path.is_symlink() and path.stat().st_size == 0:
            continue
        if raw is None:
            raise ValueError('Unreadable public list')
        kept, countries = [], Counter()
        for line in raw.splitlines():
            if not line or line.startswith('#'):
                continue
            if len(line) > links.MAX_LINK:
                continue
            query = line.partition('#')[0].partition('?')[2]
            fields = [key.lower() for key, _ in links._pairs(query) if key != 'stun']
            if len(set(fields)) != len(fields):
                continue
            try:
                node = links.parse_link(line)
                if node.kind not in fresh_servers.KINDS or not safe_public_node(node):
                    continue
                # Re-encode only checked fields, so clients see the same options as the probe.
                kept.append(links.to_link(node) + '\n')
            except iphone_profiles.UnblockError:
                continue
            if code := fresh_servers.valid_country(iphone_profiles._place(node)):
                countries[code] += 1
        if path.name == 'fresh.txt':
            count = len(kept)
        if ''.join(kept) != raw:
            fresh_servers._atomic_write(path, ''.join(kept))
        if summary is not None and path.parent == directory:
            if path.name == 'fresh.txt':
                summary.update(published=len(kept), countries=dict(sorted(countries.items())))
            elif kept:
                summary['reliable'] = dict(published=len(kept), countries=len(countries))
            else:
                summary.pop('reliable', None)
            changed = True
    if changed:
        fresh_servers._atomic_write(directory / 'fresh.json', json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
    return count


def matches_country(path, node):
    # Legacy titles may lack a flag. A measured flag must agree with the file.
    code = iphone_profiles._place(node)
    return not code or not re.fullmatch(r'[A-Z]{2}\.(?:reliable\.txt|txt|json|yaml)', path.name) or path.name[:2] == code


def _profile_input(path):
    ip = iphone_profiles
    result = []
    seen = 0
    for line in ip._read_bounded(path).splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        seen += 1
        if seen > ip.MAX_INPUT_LINES:
            break
        for node in ip.parse_public_links(line):
            if not safe_public_node(node) or not matches_country(path, node):
                continue
            # The extra Clash group is not reserved by the general profile builder.
            if node.name == ip._FALLBACK_GROUP:
                try:
                    line = links.to_link(node.replace(name=f'{node.kind.upper()} {seen}'))
                except ip.UnblockError:
                    continue
            result.append(line)
    return ''.join(line + '\n' for line in result)


def _exit_key(parts, field):
    # Mask measured names but keep their position. Explicit and default UDP can
    # produce identical fields in different orders, and we verify the exact bytes.
    return json.dumps([{k: None if k in (field, 'detour') else v for k, v in part.items()}
                       for part in parts], allow_nan=False)


def _verify_pair_member(path, allowed, limit):
    """Rebuild the entire profile using the selected order and only known exits."""
    from public_stats import unique

    ip = iphone_profiles
    raw = ip._read_bounded(path, ip.MAX_PROFILE_BYTES).encode()
    sb = path.suffix == '.json'
    config = json.loads(raw if sb else raw.removeprefix(ip.YAML_UPDATE_HEADER), object_pairs_hook=unique)
    if sb:
        rows = {item['tag']: item for item in config['outbounds'] + config.get('endpoints', [])}
        names = rows[ip.profile.AUTO]['outbounds']
        field, builder = 'tag', ip.build_singbox_profile
    else:
        rows = {item['name']: item for item in config['proxies']}
        names = list(rows)
        field, builder = 'name', ip.build_clash_profile
    if not isinstance(names, list) or not 1 <= len(names) <= limit:
        raise ValueError('Invalid exit count')
    nodes = []
    for name in names:
        if not isinstance(name, str) or name == ip._FALLBACK_GROUP or len(name) > ip.model.MAX_NAME:
            raise ValueError('Invalid exit name')
        parts = [rows[name]]
        if sb and 'detour' in rows[name]:
            parts.append(rows[rows[name]['detour']])
        node = allowed[_exit_key(parts, field)].replace(name=name)
        if not matches_country(path, node):
            raise ValueError('Mismatched profile country')
        nodes.append(node)
    expected = builder(nodes, limit=limit)
    if raw != expected.body:
        raise ValueError('Inconsistent iPhone profile')


def verify_updates(directory, base):
    """A short run can reorder and relabel exits from its signed input, including slower backups."""
    from fresh_proxies import _read_server_list, fresh_servers

    ip = iphone_profiles
    options = ip.profile_options()
    allowed = {'.json': {}, '.yaml': {}}
    known = set()
    original = set()
    try:
        for name, limit in [('reliable.txt', fresh_quality.RELIABLE_MAX), ('fresh.txt', fresh_servers.MAX_TOTAL)]:
            source = ip._read_bounded(base / name)
            original.update(line for line in source.splitlines() if line and not line.startswith('#'))
            for node in ip.parse_public_links(source, max_lines=limit):
                if not fresh_servers.exportable(node) or not safe_public_node(node):
                    continue
                # The probe writes share links before building its profiles.
                converted = ip.parse_public_links(links.to_link(node))
                if not converted:
                    continue
                node = converted[0]
                known.add(node.key)
                plan = ip.profile.plan([node], options)
                clash = ip.profile._outbounds(plan, options)
                allowed['.yaml'][_exit_key(clash, 'name')] = node
                try:
                    sb = ip.profile_singbox._convert(plan.links[0], options, set())
                except ip.UnblockError:
                    continue
                allowed['.json'][_exit_key(sb, 'tag')] = node
        for path in [directory / 'reliable.txt', *(directory / 'servers').glob('*.reliable.txt')]:
            text = _read_server_list(path, publication=True)
            nodes = ip.parse_public_links(text)
            lines = [line for line in (text or '').splitlines() if line and not line.startswith('#')]
            if not nodes or len(nodes) != len(lines) or len(nodes) > fresh_quality.RELIABLE_MAX:
                raise ValueError('Invalid short list')
            # Parsing alone discards unknown options. A new line must be the probe's exact encoding.
            for line, node in zip(lines, nodes, strict=True):
                if node.key not in known or (line not in original and line != links.to_link(node)):
                    raise ValueError('Unexpected short list entry')
        for suffix, exits in allowed.items():
            _verify_pair_member(directory / ('iphone' + suffix), exits, ip.ALL_TARGET)
            for path in (directory / 'servers').glob('??' + suffix):
                _verify_pair_member(path, exits, ip.COUNTRY_TARGET)
    except (ip.UnblockError, IndexError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError('Invalid short update') from exc


def verify_publication(directory, sizes):
    """Recreate the published profiles from the final lists, including localized Groups and rules."""
    from fresh_proxies import _read_json_dict, _read_server_list, same_json

    ip = iphone_profiles
    summary = _read_json_dict(directory / 'fresh.json') if 'fresh.json' in sizes else {}
    if summary is None:
        raise ValueError('Invalid fresh summary')
    counts = Counter()
    for name in sizes:
        if name in ('fresh.txt', 'reliable.txt') or (name.startswith('servers/') and name.endswith('.txt')):
            if _read_server_list(directory / name, publication=True,
                                 counts=counts if name == 'fresh.txt' else None) is None:
                raise ValueError('Invalid public list')
    if 'fresh.json' in sizes and ('fresh.txt' in sizes or 'published' in summary or 'countries' in summary):
        total = counts.total()
        counts.pop(None, None)  # Legacy links can lack a measured flag.
        if (not same_json(summary.get('published'), total)
                or not same_json(summary.get('countries', {}), counts)):
            raise ValueError('Inconsistent server counts')
    files = {name for name in sizes if name in ('iphone.json', 'iphone.yaml') or
             (name.startswith('servers/') and (name.startswith('servers/iphone.') or
                                               ip._COUNTRY_PROFILE_RE.fullmatch(Path(name).name)))}
    if not files:
        if 'iphone_profiles' in summary:
            raise ValueError('Missing published profiles')
        return
    rules = {name: (directory / 'servers' / name).read_bytes()
             for name in ('iphone.srs', 'iphone.mrs', 'iphone.LICENSE') if f'servers/{name}' in files}
    if rules and not _same_rules(rules):
        raise ValueError('Inconsistent ad lists')
    # Only countries retained by the final size pass contributed to these profiles.
    sources = {'fresh.txt', 'reliable.txt'}
    sources.update(str(Path(name).with_suffix('.txt')) for name in files
                   if ip._COUNTRY_PROFILE_RE.fullmatch(Path(name).name))
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        for name in sources:
            if text := _profile_input(directory / name):
                ip._atomic_write_bytes(work / name, text.encode())
        info = _build(work, ip.ALL_TARGET, ip.COUNTRY_TARGET, ip.MAX_PROFILE_BYTES, sum(sizes[n] for n in files), rules)
        info.pop('total_bytes')
        if 'fresh.json' in sizes and not same_json(summary.get('iphone_profiles'), info):
            raise ValueError('Inconsistent iPhone summary')
        expected = {p.relative_to(work).as_posix() for p in work.rglob('*') if p.is_file() and p.suffix != '.txt'}
        if files != expected or any((work / name).read_bytes() != (directory / name).read_bytes() for name in files):
            raise ValueError('Inconsistent published profiles')


def build(directory, *, all_limit=iphone_profiles.ALL_TARGET, country_limit=iphone_profiles.COUNTRY_TARGET,
          max_file_bytes=iphone_profiles.MAX_PROFILE_BYTES, max_total_bytes=MAX_ALL_BYTES, countries=None):
    ip = iphone_profiles
    target = directory / 'servers'
    if directory.is_symlink() or target.is_symlink():
        raise ValueError('Unsafe profile directory')
    # Build from clean inputs without changing signed lists or reusing an old profile.
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        sources = [directory / 'reliable.txt', directory / 'fresh.txt']
        sources.extend(path for path in target.glob('??.txt') if ip._COUNTRY_TXT_RE.fullmatch(path.name)
                       and (countries is None or path.stem in countries))
        for source in sources:
            if text := _profile_input(source):
                ip._atomic_write_bytes(work / source.relative_to(directory), text.encode())
        info = _build(work, all_limit, country_limit, max_file_bytes, max_total_bytes)
        generated = set()
        for path in work.rglob('*'):
            if path.is_file() and path.suffix != '.txt':
                output = directory / path.relative_to(work)
                ip._atomic_write_bytes(output, path.read_bytes())
                generated.add(output)
    managed = {target / f'iphone{suffix}.{ext}' for ext in ('yaml', 'json')
               for suffix in ('', *('.' + lang for lang in LABELS))}
    managed.update(target / name for name in ('iphone.srs', 'iphone.mrs', 'iphone.LICENSE'))
    managed.update(directory / name for name in ('iphone.json', 'iphone.yaml'))
    managed.update(path for path in target.glob('??.*') if ip._COUNTRY_PROFILE_RE.fullmatch(path.name))
    for path in managed - generated:
        ip._remove_if_exists(path)
    return info


def _build(directory, all_limit, country_limit, max_file_bytes, max_total_bytes, rules=None):
    ip = iphone_profiles
    limit = max(1, all_limit)
    info = ip.build_branch_profiles(directory, all_limit=limit, country_limit=country_limit,
                                    max_file_bytes=max_file_bytes,
                                    max_total_bytes=min(max_total_bytes, LEGACY_BYTES))
    target = directory / 'servers'
    # Legacy clients use the union. One client may be unable to represent every exit of a country.
    by_format = {ext: [cc for cc in info['countries'] if (target / f'{cc}.{ext}').is_file()]
                 for ext in ('json', 'yaml')}
    if by_format['json'] != by_format['yaml']:
        info['by_format'] = by_format
    info['smart'] = {}
    files = {}
    if info['sing_box'] or info['clash']:
        nodes = [*ip.parse_public_links(ip._read_bounded(directory / 'reliable.txt')),
                 *ip.parse_public_links(ip._read_bounded(directory / 'fresh.txt'))]
        # Some measured countries have partners only in their own file.
        for code in info['countries']:
            text = ip._read_bounded(target / f'{code}.txt')
            nodes.extend(n for n in ip.parse_public_links(text, max_lines=8) if ip._place(n) == code)
        try:
            rules = ad_files() if rules is None else rules
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            print(f'iPhone Groups omitted: {type(error).__name__} packing ads', file=sys.stderr)
            rules = {}
        budget = min(max_total_bytes, MAX_ALL_BYTES) - info['total_bytes'] - sum(map(len, rules.values()))
        if not rules:
            budget = 0
        # Reduce only supplemental countries. The default pool must not shrink.
        for capacity in range(ip.SMART_MAX, max(info['sing_box'], info['clash']) - 16, -16):
            if budget <= 0:
                break
            profiles, features = {}, {}
            for sb, ext in ((True, 'json'), (False, 'yaml')):
                count = info['sing_box' if sb else 'clash']
                if not count:
                    continue
                pool = ip.smart_pool(nodes, sing_box=sb, limit=count, capacity=capacity)
                if pool is None:
                    continue
                features[ext] = dict(countries=sorted(pool.countries), double=bool(pool.pair))
                for lang, labels in LABELS.items():
                    profiles[f'iphone.{lang}.{ext}'] = ip.smart_profile(
                        pool, labels, sing_box=sb, country_names=COUNTRY_NAMES[lang])
                profiles[f'iphone.{ext}'] = profiles[f'iphone.en.{ext}']
            if (profiles and max(map(len, profiles.values())) <= max_file_bytes
                    and sum(map(len, profiles.values())) <= budget):
                files = {**rules, **profiles}
                info['smart'] = features
                break
    for name, data in files.items():
        ip._atomic_write_bytes(target / name, data)
        info['total_bytes'] += len(data)
    return info


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--dir', type=Path, required=True, help='servers branch snapshot directory')
    parser.add_argument('--screen-lists', action='store_true', help='clean temporary input lists in place, without building profiles')
    parser.add_argument('--least', type=int, default=0, help='minimum public servers after screening')
    parser.add_argument('--all-limit', type=int, default=iphone_profiles.ALL_TARGET,
                        help='max servers in iphone.json and iphone.yaml')
    parser.add_argument('--country-limit', type=int, default=iphone_profiles.COUNTRY_TARGET,
                        help='max servers in each servers/<CC>.json and servers/<CC>.yaml')
    parser.add_argument('--max-file-bytes', type=int, default=iphone_profiles.MAX_PROFILE_BYTES,
                        help='max bytes per profile file')
    parser.add_argument('--max-total-bytes', type=int, default=MAX_ALL_BYTES,
                        help='max bytes across all generated profile files')
    args = parser.parse_args(argv)

    if not args.dir.is_dir():
        print('Target directory does not exist.', file=sys.stderr)
        return 1
    if args.screen_lists:
        try:
            if screen_lists(args.dir) < args.least:
                return 2
        except (ValueError, OSError, RecursionError, OverflowError):
            print('Cannot prepare public server lists.', file=sys.stderr)
            return 1
        return 0
    info = build(
        args.dir,
        all_limit=args.all_limit,
        country_limit=args.country_limit,
        max_file_bytes=args.max_file_bytes,
        max_total_bytes=args.max_total_bytes,
    )
    print(
        f"sing_box={info['sing_box']} clash={info['clash']} "
        f"countries={len(info['countries'])} smart={len(info['smart'])} bytes={info['total_bytes']}"
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
