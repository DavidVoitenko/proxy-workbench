"""Private Telegram polling, opt-in. The public Worker compiles the same dialog."""
from __future__ import annotations

import argparse
import getpass
import hmac
from http.client import HTTPException
import json
import re
import secrets
import struct
import sys
import time
from typing import NamedTuple
from urllib import error, request
import warnings
import zlib

from proxy_workbench.base import i18n, secrets as passwords, tls
from proxy_workbench.unblock.sharing import family_links, share


SITE = 'https://proxyworkbench.com/'
GUIDES = {'iphone': 'iphone-telegram', 'android': 'phone-android', 'desktop': 'connect',
          'country': 'choose-country', 'proxy': 'free-telegram-proxy', 'help': 'it-does-not-work'}
ACTIONS = {'start': 'iphone', 'computer': 'desktop', 'telegram': 'proxy', **{k: k for k in GUIDES}}
LIMIT = 12
MAX_PEOPLE = 2048
MAX_SERVERS = 12
TOKEN = re.compile(r'[1-9][0-9]{4,15}:[A-Za-z0-9_-]{20,128}')
CODE = re.compile(r'[A-Za-z0-9_-]{16,64}')
VAULT_REF = 'telegram-bot'


class Words(NamedTuple):
    iphone: str
    computer: str
    country: str
    proxy: str
    help: str
    caution: str
    code: str
    paste: str
    private: str


# Short labels from the iPhone and proxy guides, site home/open and app phone/home.
WORDS = {
    'en': Words('VPN on iPhone', 'Computer', 'Change the country', 'Proxy for Telegram', 'Not working?',
                'Strangers run the free servers. Avoid passwords and banking.', 'Code',
                'Open {app} and add the key from the clipboard.', 'This code opens your server. Do not show it to strangers.'),
    'ru': Words('VPN на iPhone', 'Компьютер', 'Сменить страну', 'Прокси для Telegram', 'Не работает',
                'Бесплатные серверы держат незнакомые люди. Не вводите пароли и не открывайте банк.', 'Код',
                'Откройте {app} и добавьте ключ из буфера обмена.', 'Этот код открывает ваш сервер. Не показывайте его посторонним.'),
    'uk': Words('VPN на iPhone', 'Комп’ютер', 'Змінити країну', 'Проксі для Telegram', 'Не працює?',
                'Безкоштовні сервери тримають незнайомці: без паролів і банку', 'Код',
                'Відкрийте {app} і додайте ключ із буфера обміну.', 'Цей код відкриває ваш сервер. Не показуйте його стороннім.'),
    'de': Words('VPN auf dem iPhone', 'Computer', 'Land wechseln', 'Proxy für Telegram', 'Klappt nicht?',
                'Kostenlose Server betreiben Fremde: keine Passwörter, kein Banking', 'Code',
                'Öffnen Sie {app} und fügen Sie den Schlüssel aus der Zwischenablage hinzu.', 'Dieser Code öffnet Ihren Server. Zeigen Sie ihn keinen Fremden.'),
    'es': Words('VPN en iPhone', 'Ordenador', 'Cambiar de país', 'Proxy para Telegram', '¿No funciona?',
                'Servidores gratis de desconocidos: ni contraseñas ni banco', 'Código',
                'Abra {app} y añada la clave desde el portapapeles.', 'Este código da acceso a su servidor. No se lo muestre a desconocidos.'),
    'fr': Words('VPN sur iPhone', 'Ordinateur', 'Changer de pays', 'Proxy pour Telegram', 'Ça ne marche pas\xa0?',
                'Serveurs gratuits gérés par des inconnus\xa0: pas de mots de passe ni de banque', 'Code',
                'Ouvrez {app} et ajoutez la clé depuis le presse-papiers.', 'Ce code ouvre votre serveur. Ne le montrez pas à des inconnus.'),
    'pt': Words('VPN no iPhone', 'Computador', 'Trocar de país', 'Proxy para o Telegram', 'Não está funcionando?',
                'Os servidores grátis são de desconhecidos: sem senhas nem banco', 'Código',
                'Abra {app} e adicione a chave da área de transferência.', 'Este código abre o seu servidor. Não mostre a estranhos.'),
    'it': Words('VPN su iPhone', 'Computer', 'Cambia paese', 'Proxy per Telegram', 'Non funziona?',
                'I server gratuiti sono di sconosciuti: niente password né banca', 'Codice',
                'Apri {app} e aggiungi la chiave dagli appunti.', 'Questo codice apre il tuo server. Non mostrarlo a estranei.'),
    'pl': Words('VPN na iPhone’a', 'Komputer', 'Zmień kraj', 'Proxy do Telegrama', 'Nie działa?',
                'Darmowe serwery należą do nieznajomych: bez haseł i banku', 'Kod',
                'Otwórz {app} i dodaj klucz ze schowka.', 'Ten kod otwiera Twój serwer. Nie pokazuj go obcym.'),
    'tr': Words('iPhone’da VPN', 'Bilgisayar', 'Ülkeyi değiştir', 'Telegram için proxy', 'Çalışmıyor mu?',
                'Ücretsiz sunucular yabancılara ait: parola ve banka yok', 'Kod',
                '{app} uygulamasını açıp anahtarı panodan ekleyin.', 'Bu kod sunucunuzu açar. Yabancılara göstermeyin.'),
    'zh': Words('iPhone 上的 VPN', '电脑', '更换国家', 'Telegram 代理', '还是不行？',
                '免费服务器由陌生人运营：请勿输入密码或登录网银', '代码',
                '打开 {app}，从剪贴板添加密钥。', '此二维码可打开您的服务器。请勿给陌生人看。'),
    'ja': Words('iPhone VPN', 'パソコン', '国を変更', 'Telegram のプロキシ', 'うまくいきませんか？',
                '無料サーバーは他人の運営です。パスワードや銀行は使わないでください', 'コード',
                '{app} を開き、クリップボードからキーを追加します。', 'このコードであなたのサーバーが使えます。他人に見せないでください。'),
    'fa': Words('VPN در iPhone', 'رایانه', 'تغییر کشور', 'پروکسی برای Telegram', 'کار نمی\u200cکند؟',
                'سرورهای رایگان مال غریبه\u200cهاست: بدون گذرواژه و بانک', 'کد',
                '{app} را باز کنید و کلید را از حافظهٔ کپی اضافه کنید.', 'این کد سرور شما را باز می\u200cکند. آن را به غریبه\u200cها نشان ندهید.'),
    'ar': Words('VPN على iPhone', 'الكمبيوتر', 'تغيير البلد', 'بروكسي لـ Telegram', 'ألا يعمل؟',
                'يدير الخوادم المجانية غرباء: بلا كلمات مرور أو مصرف', 'الرمز',
                'افتح {app} وأضف المفتاح من الحافظة.', 'يفتح هذا الرمز خادمك. لا تعرضه للغرباء.'),
    'hi': Words('iPhone पर VPN', 'कंप्यूटर', 'देश बदलें', 'Telegram के लिए प्रॉक्सी', 'काम नहीं कर रहा?',
                'मुफ़्त सर्वर अनजान लोग चलाते हैं: पासवर्ड और बैंक से बचें', 'कोड',
                '{app} खोलें और क्लिपबोर्ड से कुंजी जोड़ें।', 'यह कोड आपका सर्वर खोलता है। इसे अनजान लोगों को न दिखाएँ।'),
    'id': Words('VPN di iPhone', 'Komputer', 'Ganti negara', 'Proxy untuk Telegram', 'Tidak berhasil?',
                'Server gratis dikelola orang asing: tanpa kata sandi dan bank', 'Kode',
                'Buka {app} dan tambahkan kunci dari papan klip.', 'Kode ini membuka server Anda. Jangan tunjukkan kepada orang asing.'),
    'vi': Words('VPN trên iPhone', 'Máy tính', 'Đổi quốc gia', 'Proxy cho Telegram', 'Không hoạt động?',
                'Máy chủ miễn phí của người lạ: tránh mật khẩu, ngân hàng', 'Mã',
                'Mở {app} và thêm khóa từ bảng nhớ tạm.', 'Mã này mở quyền truy cập máy chủ của bạn. Đừng đưa cho người lạ xem.'),
    'ko': Words('iPhone VPN', '컴퓨터', '국가 변경', 'Telegram 프록시', '연결이 안 되나요?',
                '무료 서버는 남이 운영해요. 비밀번호와 은행은 피하세요', '코드',
                '{app}을(를) 열고 클립보드에서 키를 추가하세요.', '이 코드는 내 서버를 열어요. 낯선 사람에게 보여 주지 마세요.'),
    'ur': Words('iPhone پر VPN', 'کمپیوٹر', 'ملک بدلیں', 'Telegram کے لیے پراکسی', 'کام نہیں کر رہا؟',
                'مفت سرور اجنبی چلاتے ہیں: پاس ورڈ اور بینک نہیں', 'کوڈ',
                '{app} کھولیں اور کلپ بورڈ سے کلید شامل کریں۔', 'یہ کوڈ آپ کا سرور کھولتا ہے۔ اسے اجنبیوں کو نہ دکھائیں۔'),
    'bn': Words('iPhone-এ VPN', 'কম্পিউটার', 'দেশ বদলান', 'Telegram-এর জন্য প্রক্সি', 'কাজ করছে না?',
                'বিনামূল্যের সার্ভার অপরিচিতদের: পাসওয়ার্ড বা ব্যাংক নয়', 'কোড',
                '{app} খুলে ক্লিপবোর্ড থেকে কী-টি যোগ করুন।', 'এই কোডটি আপনার সার্ভার খুলে দেয়। অপরিচিত কাউকে দেখাবেন না।'),
    'uz': Words('iPhone’da VPN', 'Kompyuter', 'Mamlakatni almashtirish', 'Telegram uchun proksi', 'Ishlamayaptimi?',
                'Bepul serverlar begonalarniki: parol kiritmang, bank ochmang', 'Kod',
                '{app} ilovasini oching va buferdan kalitni qo‘shing.', 'Bu kod serveringizni ochadi. Uni begonalarga ko‘rsatmang.'),
    'kk': Words('iPhone-дағы VPN', 'Компьютер', 'Елді ауыстыру', 'Telegram үшін прокси', 'Істемей тұр ма?',
                'Тегін серверлер бейтаныс адамдардікі: құпиясөзсіз, банксіз', 'Код',
                '{app} ашып, алмасу буферінен кілт қосыңыз.', 'Бұл код серверіңізді ашады. Оны бөгде адамдарға көрсетпеңіз.'),
    'az': Words('iPhone-da VPN', 'Kompüter', 'Ölkəni dəyiş', 'Telegram üçün proxy', 'Alınmır?',
                'Pulsuz serverlər başqalarınındır: parol yazmayın, bank açmayın', 'Kod',
                '{app} tətbiqini açıb mübadilə buferindən açarı əlavə edin.', 'Bu kod serverinizi açır. Onu yad adamlara göstərməyin.'),
    'my': Words('iPhone တွင် VPN', 'ကွန်ပျူတာ', 'နိုင်ငံပြောင်းရန်', 'Telegram အတွက် ပရောက်စီ', 'အဆင်မပြေဘူးလား။',
                'အခမဲ့ဆာဗာများကို သူစိမ်းများ လည်ပတ်သည်- စကားဝှက်၊ ဘဏ် မသုံးပါနှင့်', 'ကုဒ်',
                '{app} ကို ဖွင့်ပြီး ကလစ်ဘုတ်မှ ကီးကို ထည့်ပါ။', 'ဤကုဒ်က သင့်ဆာဗာကို ဖွင့်ပေးသည်။ သူစိမ်းများကို မပြပါနှင့်။'),
}


def dialog(language_code):
    """Compile the commands, keyboard and guide replies for either transport."""
    lang = language_code.lower().split('-')[0].split('_')[0] if isinstance(language_code, str) else ''
    if lang not in WORDS:
        lang = 'en'
    words = WORDS[lang]
    suffix = {'en': '', 'zh': '.zh-CN'}.get(lang, '.' + lang)
    buttons = []
    guides = {}
    labels = (words.iphone, 'Android', words.computer, words.country, words.proxy, words.help)
    for (action, path), label in zip(GUIDES.items(), labels, strict=True):
        buttons.append(dict(text=label, callback_data=action))
        guides[action] = dict(text='📖 ' + label, url=f'{SITE}start/{path}{suffix}.html')
    return dict(lang=lang, menu=[buttons[:2], buttons[2:4], buttons[4:5], buttons[5:]],
                guides=guides, caution=words.caution)


def _qr_png(value):
    rows = share.qr_matrix(value)
    size = (len(rows) + 8) * 8

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))

    # Each module is exactly one byte of 1-bit pixels, with a four-module margin.
    margin = b'\xff' * 4
    blank = (b'\0' + b'\xff' * (size // 8)) * 32
    body = b''.join((b'\0' + margin + bytes(0 if cell else 255 for cell in row) + margin) * 8
                    for row in rows)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 1, 0, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(blank + body + blank)) + chunk(b'IEND', b''))


def _event(update, started):
    callback = update.get('callback_query')
    if callback is not None and not isinstance(callback, dict):
        return
    source = callback if callback is not None else update
    msg = source.get('message')
    if not isinstance(msg, dict) or any(k in msg for k in ('sender_chat', 'via_bot', 'forward_origin', 'business_connection_id')):
        return
    actor = (callback if callback is not None else msg).get('from')
    chat = msg.get('chat')
    if not isinstance(actor, dict) or not isinstance(chat, dict) or chat.get('type') != 'private':
        return
    who = actor.get('id')
    if (actor.get('is_bot') is not False or type(who) is not int or not 0 < who < 2**52
            or type(chat.get('id')) is not int or chat['id'] != who):
        return
    if callback is not None:
        key, text = callback.get('id'), callback.get('data')
        if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', key):
            return
        if not isinstance(text, str) or not re.fullmatch(r'[a-z]{2,12}(?::[A-Z]{2})?', text):
            return
        command, _, arg = text.partition(':')
    else:
        key, text = None, msg.get('text')
        # Telegram may still have commands queued from a previous session.
        if type(msg.get('date')) is not int or not started <= msg['date'] <= int(time.time()) + 60:
            return
        if not isinstance(text, str) or len(text) > 128:
            return
        match = re.fullmatch(r'/([a-z]{2,12})(?:@[A-Za-z0-9_]{5,32})?(?: ([A-Za-z0-9_-]{1,64}))?', text)
        if not match:
            return
        command, arg = match[1], match[2] or ''
    return who, actor.get('language_code'), key, command, arg


class FamilyBot:
    """One foreground session. Only a selected Family link can leave the computer."""

    def __init__(self, servers, codes, *, clock=time.monotonic):
        if not 1 <= len(servers) <= MAX_SERVERS or not 1 <= len(codes) <= 16:
            raise ValueError('bad_selection')
        self._servers = {}
        for country, link in servers.items():
            if not re.fullmatch('[A-Z]{2}', country):
                raise ValueError('bad_country')
            node = family_links.decode(link)
            if not node.name.startswith('Family-') or link != link.strip() or not share.qr_fits(link):
                raise ValueError('bad_server')
            self._servers[country] = link
        self._key = secrets.token_bytes(32)
        self._clock = clock
        self._invites = {}
        for code in codes:
            if not CODE.fullmatch(code):
                raise ValueError('bad_code')
            self._invites[self._tag('invite', code)] = None
        if len(self._invites) != len(codes):
            raise ValueError('duplicate_code')
        self._started = int(time.time())
        self._expires = clock() + 8 * 3600
        self._rates = {}
        self.offset = 0

    def _tag(self, purpose, value):
        return hmac.digest(self._key, f'{purpose}:{value}'.encode('ascii'), 'sha256')

    def revoke(self, code):
        self._invites.pop(self._tag('invite', code), None)

    def close(self):
        self._servers.clear()
        self._invites.clear()
        self._rates.clear()

    def _respond(self, who, language, key, command, arg, call):
        now = self._clock()
        if now >= self._expires or not self._servers:
            self.close()
            return
        tag = self._tag('chat', who)
        if command == 'stop':
            self._invites = {k: v for k, v in self._invites.items() if v != tag}
        cutoff = now - 60
        # The last accepted command determines the order of eviction.
        while self._rates:
            oldest = next(iter(self._rates))
            if self._rates[oldest][-1] > cutoff:
                break
            del self._rates[oldest]
        times = self._rates.get(tag, [])
        while times and times[0] <= cutoff:
            times.pop(0)
        if len(times) >= LIMIT or (not times and len(self._rates) >= MAX_PEOPLE):
            return
        times.append(now)
        self._rates.pop(tag, None)
        self._rates[tag] = times
        if key:
            try:
                call('answerCallbackQuery', dict(callback_query_id=key))
            except BotError as exc:
                if exc.status != 400:  # An expired spinner does not invalidate the private chat.
                    raise
            if self._clock() >= self._expires:
                self.close()
                return
        ui = dialog(language)
        words = WORDS[ui['lang']]
        action = ACTIONS.get(command)
        if command == 'start' and not key and CODE.fullmatch(arg) and tag not in self._invites.values():
            invite = self._tag('invite', arg)
            if invite in self._invites and self._invites[invite] is None:
                self._invites[invite] = tag
        common = dict(chat_id=who, protect_content=True)
        if tag not in self._invites.values():
            if not key:
                call('sendMessage', dict(common, text='🔒 /start ' + words.code))
            return
        if not action:
            return
        if action in ('help', 'proxy'):
            guide = ui['guides'][action]
            rows = [[guide], *ui['menu']]
            text = guide['text'] + '\n' + words.caution
        elif action == 'country' and arg.upper() not in self._servers:
            picks = [dict(text=cc, callback_data='country:' + cc) for cc in self._servers]
            rows = [picks[i:i + 3] for i in range(0, len(picks), 3)] + ui['menu']
            text = words.country
        else:
            cc = arg.upper() if action == 'country' else next(iter(self._servers))
            link = self._servers[cc]
            app = {'android': 'Workbench VPN', 'desktop': 'Proxy Workbench'}.get(action, 'Karing')
            rows = [[ui['guides']['iphone' if action == 'country' else action]], *ui['menu']]
            text = cc + ' · ' + words.paste.replace('{app}', app) + '\n' + words.private
            if len(link) <= 256:
                rows.insert(0, [dict(text='📋 ' + cc, copy_text=dict(text=link))])
            # A code entity keeps URLs inside an account from becoming clickable.
            if len((link + '\n' + text).encode('utf-16-le')) <= 2048:
                text = link + '\n' + text
                common['caption_entities'] = [dict(type='code', offset=0, length=len(link))]
            else:
                text = cc + ' · QR · ' + app + '\n' + words.private

            def granted():
                return self._clock() < self._expires and tag in self._invites.values()

            call('sendPhoto', dict(common, caption=text, reply_markup=dict(inline_keyboard=rows)),
                 photo=_qr_png(link), permitted=granted)
            return
        call('sendMessage', dict(common, text=text, link_preview_options=dict(is_disabled=True),
                                 reply_markup=dict(inline_keyboard=rows)))

    def handle(self, update, call):
        if not isinstance(update, dict):
            return
        number = update.get('update_id')
        if type(number) is not int or not self.offset <= number < 2**52:
            return
        self.offset = number + 1
        event = _event(update, self._started)
        if event:
            self._respond(*event, call)

    def poll(self, call):
        try:
            while self._servers and self._clock() < self._expires:
                batch = call('getUpdates', dict(offset=self.offset, timeout=20, limit=10,
                                                allowed_updates=['message', 'callback_query']))
                if not isinstance(batch, list) or len(batch) > 10:
                    raise BotError()
                previous = self.offset
                received = bool(batch)
                while batch:
                    try:
                        self.handle(batch.pop(0), call)
                    except BotError as exc:
                        if exc.status not in (400, 403):
                            raise
                if received and self.offset == previous:
                    raise BotError()
        finally:
            self.close()


class BotError(Exception):
    """No response body, request URL or upstream exception in errors."""

    def __init__(self, status=0):
        self.status = status
        super().__init__('bot_request_failed')


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class _ThroughVPN(request.HTTPSHandler):
    """Pin the current local proxy. Never fall back to a direct connection."""

    def __init__(self):
        super().__init__(context=tls.default_context())
        self.proxy = request.getproxies().get('https', '').removeprefix('http://').removesuffix('/')
        if (not re.fullmatch(r'(?:127\.0\.0\.1|localhost):[0-9]{1,5}', self.proxy)
                or not 1 <= int(self.proxy.split(':')[1]) <= 65535):
            raise BotError()

    def https_open(self, req):
        if req.host != self.proxy or req.origin_req_host != 'api.telegram.org':
            raise BotError()
        return super().https_open(req)


def _multipart(fields, photo):
    boundary = secrets.token_hex(24)
    parts = []
    for key, value in fields.items():
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{text}\r\n'.encode())
    parts.append((f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="vpn.png"\r\n'
                  'Content-Type: image/png\r\n\r\n').encode())
    return b''.join(parts) + photo + f'\r\n--{boundary}--\r\n'.encode(), 'multipart/form-data; boundary=' + boundary


def _read(reply, deadline):
    buf = bytearray()
    while len(buf) <= 512 * 1024 and time.monotonic() < deadline:
        chunk = reply.read1(16384)
        if not chunk:
            data = json.loads(buf.decode('utf-8'))
            if isinstance(data, dict):
                return data
            break
        buf.extend(chunk)
    raise BotError()


class BotAPI:
    def __init__(self, token, *, opener=None, sleep=time.sleep):
        if type(token) is not str or not TOKEN.fullmatch(token):
            raise BotError()
        self._base = 'https://api.telegram.org/bot' + token + '/'
        self._opener = opener or request.build_opener(_NoRedirect(), _ThroughVPN())
        self._sleep = sleep

    def __call__(self, method, fields, *, photo=None, permitted=None):
        timeout = 30 if method == 'getUpdates' else 8
        data, content = (json.dumps(fields).encode(), 'application/json') if photo is None else _multipart(fields, photo)
        for attempt in range(3):
            if permitted is not None and not permitted():
                return
            status, body = 0, {}
            try:
                req = request.Request(self._base + method, data=data, headers={'Content-Type': content})
                deadline = time.monotonic() + timeout
                try:
                    reply = self._opener.open(req, timeout=timeout)
                except error.HTTPError as exc:
                    reply = exc
                with reply:
                    status = reply.code
                    body = _read(reply, deadline)
            except (OSError, ValueError, RecursionError, HTTPException, BotError):
                if not status and method != 'getUpdates':
                    break  # Delivery uncertain. Do not send a second copy.
            if status == 200 and body.get('ok') is True and 'result' in body:
                return body['result']
            if status == 200 and type(body.get('error_code')) is int:
                status = body['error_code']
            delay = 2 ** attempt
            if status == 429:
                params = body.get('parameters')
                if isinstance(params, dict):
                    delay = params.get('retry_after', delay)
                if type(delay) is not int or not 1 <= delay <= 30:
                    break
            elif status and not 500 <= status < 600:
                break
            if attempt < 2:
                self._sleep(delay)
        raise BotError(status)


def _local(en, ru):
    return ru if i18n.LANG == 'ru' else en


def _ask(prompt):
    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        return getpass.getpass(prompt + ' ')


def _session():
    servers, codes = {}, []
    while len(servers) < MAX_SERVERS:
        entry = _ask(_local('Country code, space, Family link (Enter to finish)',
                            'Код страны, пробел, ссылка из раздела «Близкие» (Enter для завершения)'))
        if not entry:
            break
        country, _, link = entry.partition(' ')
        if country.upper() in servers:
            raise ValueError('duplicate_country')
        servers[country.upper()] = link
    while len(codes) < 16:
        code = _ask(_local('One-time code, 16 to 64 characters (Enter to finish)',
                           'Одноразовый код, от 16 до 64 знаков (Enter для завершения)'))
        if not code:
            break
        codes.append(code)
    return FamilyBot(servers, codes)


def main(argv=None):
    parser = argparse.ArgumentParser(description=_local(
        'Private Telegram bot. Only run starts polling, through your local HTTPS proxy.',
        'Личный бот Telegram. Только run включает опрос через местный прокси для HTTPS.'))
    parser.add_argument('action', nargs='?', choices=('save', 'run', 'forget'))
    action = parser.parse_args(argv).action
    if not action:
        parser.print_help()
        return 0
    try:
        vault = passwords.open_vault('os', service='proxy-workbench.telegram-bot')
        if action == 'forget':
            return 0 if vault.delete(VAULT_REF) else 1
        if action == 'save':
            token = _ask(_local('BotFather token', 'Токен от BotFather'))
            if not TOKEN.fullmatch(token):
                raise BotError()
            vault.stage(VAULT_REF, passwords.SecretPayload('', token, passwords.make_verifier(token)))
            vault.mark_ready(VAULT_REF)
            return 0
        api = BotAPI(vault.get(VAULT_REF).password)
        print(_local('Telegram will receive the selected links. Ctrl+C stops the bot and revokes all codes.',
                     'Telegram получит выбранные ссылки. Ctrl+C остановит бота и отзовёт все коды.'))
        session = _session()
        print(_local('Waiting for private messages.', 'Жду личные сообщения.'))
        session.poll(api)
        return 0
    except KeyboardInterrupt:
        return 0
    except Exception:
        print(_local('Bot stopped. Check the password store, token, local proxy, links and codes.',
                     'Бот остановлен. Проверьте хранилище паролей, токен, местный прокси, ссылки и коды.'),
              file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
