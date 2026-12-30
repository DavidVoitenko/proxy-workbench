"""Translations for the local Home Assistant VPN proxy app."""
from __future__ import annotations

import json

# 24 project languages (zh mapped to Home Assistant's zh-Hans) plus zh-Hant.
TRANSLATIONS = {
    'en': {
        'enabled': ('Enable proxy', 'Turn on only after setting your personal VLESS link and password.'),
        'server': ('Personal VLESS link', 'One personal vless:// link with TLS or Reality.'),
        'password': ('Proxy password', 'New random password of 12 to 255 printable ASCII characters without spaces.'),
        'port': 'HTTP and SOCKS5 proxy (trusted home network only)',
    },
    'ru': {
        'enabled': ('Включить прокси', 'Включайте только после ввода личной ссылки VLESS и пароля.'),
        'server': ('Личная ссылка VLESS', 'Одна личная ссылка vless:// с TLS или Reality.'),
        'password': ('Пароль прокси', 'Новый случайный пароль от 12 до 255 печатных знаков ASCII без пробелов.'),
        'port': 'Прокси HTTP и SOCKS5 (только доверенная домашняя сеть)',
    },
    'uk': {
        'enabled': ('Увімкнути проксі', 'Вмикайте лише після введення особистого посилання VLESS і пароля.'),
        'server': ('Особисте посилання VLESS', 'Одне особисте посилання vless:// із TLS або Reality.'),
        'password': ('Пароль проксі', 'Новий випадковий пароль від 12 до 255 друкованих символів ASCII без пробілів.'),
        'port': 'Проксі HTTP і SOCKS5 (лише довірена домашня мережа)',
    },
    'de': {
        'enabled': ('Proxy aktivieren', 'Erst einschalten, nachdem der persönliche VLESS-Link und das Passwort gesetzt sind.'),
        'server': ('Persönlicher VLESS-Link', 'Ein persönlicher vless://-Link mit TLS oder Reality.'),
        'password': ('Proxy-Passwort', 'Neues Zufallspasswort aus 12 bis 255 druckbaren ASCII-Zeichen ohne Leerzeichen.'),
        'port': 'HTTP- und SOCKS5-Proxy (nur vertrauenswürdiges Heimnetz)',
    },
    'es': {
        'enabled': ('Activar proxy', 'Actívelo solo después de indicar su enlace VLESS personal y la contraseña.'),
        'server': ('Enlace VLESS personal', 'Un enlace vless:// personal con TLS o Reality.'),
        'password': ('Contraseña del proxy', 'Nueva contraseña aleatoria de 12 a 255 caracteres ASCII imprimibles sin espacios.'),
        'port': 'Proxy HTTP y SOCKS5 (solo red doméstica de confianza)',
    },
    'fr': {
        'enabled': ('Activer le proxy', 'Activez uniquement après avoir renseigné votre lien VLESS personnel et le mot de passe.'),
        'server': ('Lien VLESS personnel', 'Un lien vless:// personnel avec TLS ou Reality.'),
        'password': ('Mot de passe du proxy', 'Nouveau mot de passe aléatoire de 12 à 255 caractères ASCII imprimables sans espace.'),
        'port': 'Proxy HTTP et SOCKS5 (réseau domestique de confiance uniquement)',
    },
    'pt': {
        'enabled': ('Ativar proxy', 'Ative apenas depois de definir a sua ligação VLESS pessoal e a palavra-passe.'),
        'server': ('Ligação VLESS pessoal', 'Uma ligação vless:// pessoal com TLS ou Reality.'),
        'password': ('Palavra-passe do proxy', 'Nova palavra-passe aleatória de 12 a 255 caracteres ASCII imprimíveis sem espaços.'),
        'port': 'Proxy HTTP e SOCKS5 (apenas rede doméstica de confiança)',
    },
    'it': {
        'enabled': ('Attiva proxy', 'Attiva solo dopo aver inserito il link VLESS personale e la password.'),
        'server': ('Link VLESS personale', 'Un link vless:// personale con TLS o Reality.'),
        'password': ('Password del proxy', 'Nuova password casuale da 12 a 255 caratteri ASCII stampabili senza spazi.'),
        'port': 'Proxy HTTP e SOCKS5 (solo rete domestica attendibile)',
    },
    'pl': {
        'enabled': ('Włącz proxy', 'Włącz dopiero po wpisaniu osobistego linku VLESS i hasła.'),
        'server': ('Osobisty link VLESS', 'Jeden osobisty link vless:// z TLS lub Reality.'),
        'password': ('Hasło proxy', 'Nowe losowe hasło od 12 do 255 drukowalnych znaków ASCII bez spacji.'),
        'port': 'Proxy HTTP i SOCKS5 (tylko zaufana sieć domowa)',
    },
    'tr': {
        'enabled': ('Proxy’yi etkinleştir', 'Yalnızca kişisel VLESS bağlantınızı ve parolanızı girdikten sonra açın.'),
        'server': ('Kişisel VLESS bağlantısı', 'TLS veya Reality kullanan tek bir kişisel vless:// bağlantısı.'),
        'password': ('Proxy parolası', 'Boşluksuz 12 ila 255 yazdırılabilir ASCII karakterden oluşan yeni rastgele parola.'),
        'port': 'HTTP ve SOCKS5 proxy (yalnızca güvenilir ev ağı)',
    },
    'zh-Hans': {
        'enabled': ('启用代理', '仅在填写个人 VLESS 链接和密码后开启。'),
        'server': ('个人 VLESS 链接', '一条使用 TLS 或 Reality 的个人 vless:// 链接。'),
        'password': ('代理密码', '12 到 255 个不含空格的可打印 ASCII 字符的新随机密码。'),
        'port': 'HTTP 和 SOCKS5 代理（仅限受信任的家庭网络）',
    },
    'zh-Hant': {
        'enabled': ('啟用代理', '僅在填寫個人 VLESS 連結與密碼後開啟。'),
        'server': ('個人 VLESS 連結', '一條使用 TLS 或 Reality 的個人 vless:// 連結。'),
        'password': ('代理密碼', '12 至 255 個不含空格的可列印 ASCII 字元的新隨機密碼。'),
        'port': 'HTTP 與 SOCKS5 代理（僅限受信任的家庭網路）',
    },
    'ja': {
        'enabled': ('プロキシを有効にする', '個人の VLESS リンクとパスワードを設定してから有効にしてください。'),
        'server': ('個人の VLESS リンク', 'TLS または Reality を使用する個人の vless:// リンクを 1 件入力します。'),
        'password': ('プロキシのパスワード', 'スペースを含まない 12〜255 文字の印字可能な ASCII 文字の新しいランダムなパスワード。'),
        'port': 'HTTP・SOCKS5 プロキシ（信頼できる自宅ネットワークのみ）',
    },
    'fa': {
        'enabled': ('فعال سازی پروکسی', 'فقط پس از وارد کردن پیوند شخصی VLESS و رمز عبور روشن کنید.'),
        'server': ('پیوند شخصی VLESS', 'یک پیوند شخصی vless:// با TLS یا Reality.'),
        'password': ('رمز عبور پروکسی', 'رمز عبور تصادفی جدید با ۱۲ تا ۲۵۵ نویسه قابل چاپ ASCII بدون فاصله.'),
        'port': 'پروکسی HTTP و SOCKS5 (فقط شبکه خانگی مورد اعتماد)',
    },
    'ar': {
        'enabled': ('تفعيل الوكيل', 'فعّله فقط بعد إدخال رابط VLESS الشخصي وكلمة المرور.'),
        'server': ('رابط VLESS الشخصي', 'رابط vless:// شخصي واحد مع TLS أو Reality.'),
        'password': ('كلمة مرور الوكيل', 'كلمة مرور عشوائية جديدة من 12 إلى 255 حرف ASCII قابل للطباعة دون مسافات.'),
        'port': 'وكيل HTTP وSOCKS5 (الشبكة المنزلية الموثوقة فقط)',
    },
    'hi': {
        'enabled': ('प्रॉक्सी चालू करें', 'अपना निजी VLESS लिंक और पासवर्ड सेट करने के बाद ही चालू करें।'),
        'server': ('निजी VLESS लिंक', 'TLS या Reality वाला एक निजी vless:// लिंक।'),
        'password': ('प्रॉक्सी पासवर्ड', 'बिना स्पेस वाले 12 से 255 मुद्रण योग्य ASCII अक्षरों का नया यादृच्छिक पासवर्ड।'),
        'port': 'HTTP और SOCKS5 प्रॉक्सी (केवल विश्वसनीय घरेलू नेटवर्क)',
    },
    'id': {
        'enabled': ('Aktifkan proxy', 'Nyalakan hanya setelah mengisi tautan VLESS pribadi dan kata sandi.'),
        'server': ('Tautan VLESS pribadi', 'Satu tautan vless:// pribadi dengan TLS atau Reality.'),
        'password': ('Kata sandi proxy', 'Kata sandi acak baru sepanjang 12 hingga 255 karakter ASCII yang dapat dicetak tanpa spasi.'),
        'port': 'Proxy HTTP dan SOCKS5 (hanya jaringan rumah tepercaya)',
    },
    'vi': {
        'enabled': ('Bật proxy', 'Chỉ bật sau khi nhập liên kết VLESS cá nhân và mật khẩu.'),
        'server': ('Liên kết VLESS cá nhân', 'Một liên kết vless:// cá nhân dùng TLS hoặc Reality.'),
        'password': ('Mật khẩu proxy', 'Mật khẩu ngẫu nhiên mới gồm 12 đến 255 ký tự ASCII in được, không có dấu cách.'),
        'port': 'Proxy HTTP và SOCKS5 (chỉ mạng gia đình tin cậy)',
    },
    'ko': {
        'enabled': ('프록시 사용', '개인 VLESS 링크와 비밀번호를 설정한 뒤에만 켜세요.'),
        'server': ('개인 VLESS 링크', 'TLS 또는 Reality가 적용된 개인 vless:// 링크 하나입니다.'),
        'password': ('프록시 비밀번호', '공백 없이 인쇄 가능한 ASCII 문자 12~255자로 된 새 무작위 비밀번호입니다.'),
        'port': 'HTTP 및 SOCKS5 프록시 (신뢰할 수 있는 홈 네트워크 전용)',
    },
    'ur': {
        'enabled': ('پراکسی فعال کریں', 'اپنا ذاتی VLESS لنک اور پاس ورڈ درج کرنے کے بعد ہی آن کریں۔'),
        'server': ('ذاتی VLESS لنک', 'TLS یا Reality کے ساتھ ایک ذاتی vless:// لنک۔'),
        'password': ('پراکسی پاس ورڈ', 'بغیر خالی جگہ کے 12 سے 255 قابلِ طباعت ASCII حروف کا نیا بے ترتیب پاس ورڈ۔'),
        'port': 'HTTP اور SOCKS5 پراکسی (صرف قابلِ اعتماد گھریلو نیٹ ورک)',
    },
    'bn': {
        'enabled': ('প্রক্সি চালু করুন', 'আপনার ব্যক্তিগত VLESS লিংক এবং পাসওয়ার্ড সেট করার পরেই চালু করুন।'),
        'server': ('ব্যক্তিগত VLESS লিংক', 'TLS বা Reality-সহ একটি ব্যক্তিগত vless:// লিংক।'),
        'password': ('প্রক্সি পাসওয়ার্ড', 'ফাঁকা স্থান ছাড়া ১২ থেকে ২৫৫টি মুদ্রণযোগ্য ASCII অক্ষরের নতুন এলোমেলো পাসওয়ার্ড।'),
        'port': 'HTTP ও SOCKS5 প্রক্সি (শুধু বিশ্বস্ত হোম নেটওয়ার্ক)',
    },
    'uz': {
        'enabled': ('Proksini yoqish', 'Faqat shaxsiy VLESS havolasi va parol kiritilgandan keyin yoqing.'),
        'server': ('Shaxsiy VLESS havolasi', 'TLS yoki Reality bilan bitta shaxsiy vless:// havolasi.'),
        'password': ('Proksi paroli', 'Boʻsh joysiz 12 dan 255 tagacha bosiladigan ASCII belgidan iborat yangi tasodifiy parol.'),
        'port': 'HTTP va SOCKS5 proksi (faqat ishonchli uy tarmogʻi)',
    },
    'kk': {
        'enabled': ('Проксиді қосу', 'Тек жеке VLESS сілтемесі мен құпиясөзді енгізгеннен кейін қосыңыз.'),
        'server': ('Жеке VLESS сілтемесі', 'TLS немесе Reality қолданатын бір жеке vless:// сілтемесі.'),
        'password': ('Прокси құпиясөзі', 'Бос орынсыз 12–255 басып шығарылатын ASCII таңбасынан тұратын жаңа кездейсоқ құпиясөз.'),
        'port': 'HTTP және SOCKS5 прокси (тек сенімді үй желісі)',
    },
    'az': {
        'enabled': ('Proksini aktiv et', 'Yalnız şəxsi VLESS bağlantınızı və şifrənizi daxil etdikdən sonra açın.'),
        'server': ('Şəxsi VLESS bağlantısı', 'TLS və ya Reality ilə bir şəxsi vless:// bağlantısı.'),
        'password': ('Proksi şifrəsi', 'Boşluqsuz 12-dən 255-ə qədər çap edilən ASCII simvoldan ibarət yeni təsadüfi şifrə.'),
        'port': 'HTTP və SOCKS5 proksi (yalnız etibarlı ev şəbəkəsi)',
    },
    'my': {
        'enabled': ('ပရောက်စီကို ဖွင့်ပါ', 'ကိုယ်ပိုင် VLESS လင့်ခ်နှင့် စကားဝှက်ကို ထည့်သွင်းပြီးမှသာ ဖွင့်ပါ။'),
        'server': ('ကိုယ်ပိုင် VLESS လင့်ခ်', 'TLS သို့မဟုတ် Reality ပါသော ကိုယ်ပိုင် vless:// လင့်ခ်တစ်ခု။'),
        'password': ('ပရောက်စီ စကားဝှက်', 'ကွက်လပ်မပါသော ပုံနှိပ်နိုင်သည့် ASCII အက္ခရာ ၁၂ မှ ၂၅၅ လုံးအထိ ကျပန်းစကားဝှက်အသစ်။'),
        'port': 'HTTP နှင့် SOCKS5 ပရောက်စီ (ယုံကြည်ရသော အိမ်ကွန်ရက်သာ)',
    },
}

LOCALES = tuple(TRANSLATIONS)


def _quote(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)


def render_yaml(locale: str) -> bytes:
    """Return a UTF-8 LF YAML file matching Home Assistant's app translation schema."""
    entry = TRANSLATIONS[locale]
    lines = ['configuration:']
    for key in ('enabled', 'server', 'password'):
        name, description = entry[key]
        lines.extend((
            f'  {key}:',
            f'    name: {_quote(name)}',
            f'    description: {_quote(description)}',
        ))
    lines.extend((
        'network:',
        f'  "7890/tcp": {_quote(entry["port"])}',
        '',
    ))
    return '\n'.join(lines).encode('utf-8')
