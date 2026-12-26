"""Build auto-switching iPhone profiles (iphone.json, iphone.yaml, per-country) inside a `servers` folder.

    python packaging/fresh_iphone.py --dir DIR

Reads `reliable.txt`, `fresh.txt` and `servers/<CC>.txt` in DIR with no network calls
and writes compact, size-bounded sing-box and Clash/Mihomo profiles.
The optional Groups links are servers/iphone.<lang>.{json,yaml} in the snapshot.
The old URLs stay independent of rule downloads and extra country probes.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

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
    return {'iphone.srs': srs, 'iphone.mrs': mrs, 'iphone.LICENSE': license_text.encode()}


# Legacy subscriptions keep their own allowance. Only files under servers/
# are carried through the existing branch publication allowlist.
LEGACY_BYTES = iphone_profiles.MAX_PROFILES_TOTAL_BYTES
MAX_ALL_BYTES = 4_700_000


def build(directory, *, all_limit=iphone_profiles.ALL_TARGET, country_limit=iphone_profiles.COUNTRY_TARGET,
          max_file_bytes=iphone_profiles.MAX_PROFILE_BYTES, max_total_bytes=MAX_ALL_BYTES):
    ip = iphone_profiles
    limit = max(1, all_limit)
    info = ip.build_branch_profiles(directory, all_limit=limit, country_limit=country_limit,
                                    max_file_bytes=max_file_bytes,
                                    max_total_bytes=min(max_total_bytes, LEGACY_BYTES))
    target = directory / 'servers'
    info['smart'] = {}
    if target.is_symlink():
        return info
    files = {}
    if info['sing_box'] or info['clash']:
        nodes = [*ip.parse_public_links(ip._read_bounded(directory / 'reliable.txt')),
                 *ip.parse_public_links(ip._read_bounded(directory / 'fresh.txt'))]
        # Some measured countries have partners only in their own file.
        for code in info['countries']:
            text = ip._read_bounded(target / f'{code}.txt')
            nodes.extend(n for n in ip.parse_public_links(text, max_lines=8) if ip._place(n) == code)
        try:
            rules = ad_files()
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
                    profiles[f'iphone.{lang}.{ext}'] = ip.smart_profile(pool, labels, sing_box=sb)
                profiles[f'iphone.{ext}'] = profiles[f'iphone.en.{ext}']
            if (profiles and max(map(len, profiles.values())) <= max_file_bytes
                    and sum(map(len, profiles.values())) <= budget):
                files = {**rules, **profiles}
                info['smart'] = features
                break
    # Rebuilding after an owner's opt-out must also retire every stale translation.
    managed = {f'iphone{suffix}.{ext}' for ext in ('yaml', 'json')
               for suffix in ('', *('.' + lang for lang in LABELS))}
    managed.update(('iphone.srs', 'iphone.mrs', 'iphone.LICENSE'))
    for name in managed - files.keys():
        ip._remove_if_exists(target / name)
    for name, data in files.items():
        ip._atomic_write_bytes(target / name, data)
        info['total_bytes'] += len(data)
    return info


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--dir', type=Path, required=True, help='servers branch snapshot directory')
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
