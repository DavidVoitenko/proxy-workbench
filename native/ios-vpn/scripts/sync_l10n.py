#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
"""Generate all 24 iOS `.lproj/Localizable.strings` bundles from Android XML resources."""
from __future__ import annotations

import csv
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parents[3]
ANDROID_RES = REPO_ROOT / "native" / "android-vpn" / "res"
IOS_RESOURCES = REPO_ROOT / "native" / "ios-vpn" / "Resources"

# Exact 24-locale mapping from Android res/values* to iOS .lproj names.
LOCALE_MAP: dict[str, str] = {
    "values": "en",
    "values-ar": "ar",
    "values-az": "az",
    "values-bn": "bn",
    "values-de": "de",
    "values-es": "es",
    "values-fa": "fa",
    "values-fr": "fr",
    "values-hi": "hi",
    "values-in": "id",
    "values-it": "it",
    "values-ja": "ja",
    "values-kk": "kk",
    "values-ko": "ko",
    "values-my": "my",
    "values-pl": "pl",
    "values-pt": "pt",
    "values-ru": "ru",
    "values-tr": "tr",
    "values-uk": "uk",
    "values-ur": "ur",
    "values-uz": "uz",
    "values-vi": "vi",
    "values-zh": "zh-Hans",
}

# Android string keys imported into the iOS app.
SELECTED_KEYS: tuple[str, ...] = (
    "ads_title",
    "update_download",
    "subscription_ask",
    "subscription_load",
    # Core navigation & actions
    "face_home",
    "face_countries",
    "face_welcome",
    "face_free",
    "face_tap",
    "face_auto",
    "face_switch",
    "face_start",
    "face_off",
    "face_fastest",
    "face_country",
    "face_home_connecting",
    "face_progress",
    "face_way_title",
    "face_way_fast",
    "face_download",
    "face_upload",
    "face_exit",
    "face_home_weak",
    "face_home_stopped",
    "face_home_own",
    "face_cut",
    "face_find",
    "face_empty",
    "face_discover",
    "face_nothing",
    "face_route_all",
    "face_route_blocked",
    "face_unknown",
    "face_try",
    "face_unchecked",
    "face_untested",
    "face_unchecked_hint",
    "face_none_there",
    "face_reading",
    "face_checking",
    "face_keeps",
    "face_kept",
    "face_other",
    "face_no_other",
    "face_seek",
    "face_seek_more",
    "face_silent",
    "face_near",
    "face_server",
    "face_star",
    "face_unstar",
    "face_updating",
    "face_updated",
    "face_counts",
    "face_order_speed",
    "face_order_name",
    "face_order_many",
    "face_order_region",
    "face_region_europe",
    "face_region_asia",
    "face_region_america",
    "face_region_oceania",
    "face_region_africa",
    "face_widened",
    "face_checking_rest",
    "face_found_opening",
    "face_found",
    "face_more",
    "face_more_busy",
    "face_now",
    "face_ago_minutes",
    "face_ago_hours",
    "face_ago_days",
    "face_brief_now",
    "face_brief_ago_minutes",
    "face_brief_ago_hours",
    "face_brief_ago_days",
    "face_about",
    "face_use",
    "face_ban",
    "face_ban_ask",
    "face_pardon",
    "face_how_title",
    "face_how_from",
    "face_how_from_text",
    "face_how_grow",
    "face_how_grow_text",
    "face_how_check",
    "face_how_check_text",
    "face_how_numbers",
    "face_how_numbers_text",
    "face_how_empty",
    "face_how_empty_text",
    # General controls & status
    "add",
    "add_file",
    "add_key",
    "add_scan",
    "again",
    "auto_lead",
    "auto_title",
    "back",
    "best_auto_hint",
    "cancel",
    "check",
    "clipboard_empty",
    "close",
    "connect",
    "copied",
    "copy",
    "delete",
    "details",
    "details_hide",
    "disconnect",
    "disconnect_first",
    "done",
    "error_busy",
    "error_file",
    "error_generic",
    "error_key",
    "error_key_kind",
    "error_no_network",
    "error_storage",
    "error_subscription",
    "error_too_many",
    "expert_title",
    "field_clear",
    "field_empty",
    "health_connected",
    "health_no_internet",
    "health_no_key",
    "health_no_key_more",
    "health_no_network",
    "health_off",
    "health_searching",
    "health_starting",
    "health_stopped",
    "health_stopped_more",
    "health_stranger",
    "health_unclear",
    "home_no_keys",
    "key_chosen",
    "key_cut",
    "key_dead",
    "key_delete_ask",
    "key_public",
    "key_unverified",
    "key_use",
    "key_use_hint",
    "keys_auto",
    "keys_automatic",
    "keys_check",
    "keys_delete_all",
    "keys_delete_all_ask",
    "keys_deleted",
    "keys_empty",
    "keys_only",
    "language",
    "language_code",
    "menu_public_hint",
    "own_all",
    "own_check",
    "own_lead",
    "own_line",
    "own_paste",
    "own_yours",
    "review_add",
    "review_checking",
    "review_silent",
    "review_works",
    "review_works_of",
    "routes_hide",
    "routes_hide_hint",
    "support_title",
    "trouble_no_network",
    "trouble_no_internet",
    "trouble_country_silent",
    # UI, kinds, pause, licenses
    "ui_today",
    "ui_traffic_quiet",
    "ui_traffic_idle",
    "ui_size_gb",
    "size_kb",
    "size_mb",
    "rate_mbit",
    "site_offline",
    "games_connecting",
    "kind_free",
    "kind_own",
    "look_title",
    "licences_title",
    "licences_source",
    "quick_pause",
    "quick_pause_hint",
    "quick_pause_5",
    "quick_pause_15",
    "quick_pause_60",
    "quick_paused_until",
    "quick_resume_now",
    "quick_pause_hide_ask",
    "phone_lists",
    "phone_lists_done",
    # Risk & safety sheet
    "risk_title",
    "risk_lead",
    "risk_who",
    "risk_free",
    "risk_free_sees",
    "risk_free_good",
    "risk_free_never",
    "risk_own",
    "risk_own_sees",
    "risk_own_good",
    "risk_own_never",
    "risk_sees",
    "risk_good",
    "risk_never",
    "risk_protects",
    "risk_lock",
    "risk_lock_text",
    "risk_plain",
    "risk_plain_text",
    "risk_forged",
    "risk_forged_text",
    "risk_limits",
    "risk_limits_owner",
    "risk_limits_sites",
    "risk_limits_account",
    "risk_rules",
    "risk_rules_law",
    "risk_rules_licence",
    # Speed & exit checks
    "check_title",
    "check_download",
    "check_upload",
    "check_unit",
    "check_speed_fast",
    "check_speed_good",
    "check_speed_slow",
    "check_speed_weak",
    "check_country",
    "check_leaks",
    "check_leaks_none",
    "check_leaks_open",
)

# iOS-specific strings (with clean EN and RU translations; other locales fall back to EN
# when not present in Android XML).
IOS_EXTRA_EN: dict[str, str] = {
    "ios_tab_more": "More",
    "ios_app_title": "Workbench",
    "ios_own_screen_title": "My own server or proxy",
    "ios_warning_stranger_title": "Don’t enter passwords\nor open your banking app",
    "ios_speed_normal": "normal",
    "ios_speed_slow": "slow",
    "ios_speed_fast": "fast",
    "ios_on_demand_title": "Always use VPN",
    "ios_on_demand_hint": "Reconnect automatically whenever iOS switches networks or wakes up.",
    "ios_kill_switch_title": "Protect on disconnect",
    "ios_kill_switch_hint": "Block traffic if the VPN connection drops.",
    "ios_public_servers_title": "Servers of other people",
    "ios_public_servers_hint": "Use the public list if you have no servers of your own.",
    "ios_theme_title": "Appearance",
    "ios_theme_dark": "Dark",
    "ios_theme_light": "Light",
    "ios_theme_system": "System",
    "ios_qr_title": "Scan a QR code",
    "ios_qr_pick_photo": "Choose from Photos",
    "ios_qr_simulator_hint": "Camera is unavailable here. Pick a photo with a QR code or paste a link.",
    "ios_subscription_refresh": "Refresh subscription",
    "ios_subscription_added": "Subscription saved",
    "ios_licences_summary": "This iOS and iPadOS app is released under GPL-3.0-only with the App Store additional permission. The tunnel uses Xray-core (MPL-2.0) via libXray and hev-socks5-tunnel (MIT).",
    "ios_kill_switch_pause_blocked": "Pause is disabled while Protect on disconnect is on.",
    "ios_verifying_exit": "Verifying exit and certificates",
    "ios_a11y_toggle_vpn": "Toggle VPN connection",
    "ios_a11y_country_picker": "Selected country",
    "ios_a11y_scan_qr": "Scan QR code",
    "ios_a11y_paste_link": "Paste from clipboard",
    "ios_signed_verified": "Signed list verified",
}

IOS_EXTRA_RU: dict[str, str] = {
    "ios_tab_more": "Ещё",
    "ios_app_title": "Workbench",
    "ios_own_screen_title": "Свой сервер или прокси",
    "ios_warning_stranger_title": "Не вводите пароли\nи не открывайте банк",
    "ios_speed_normal": "нормально",
    "ios_speed_slow": "медленно",
    "ios_speed_fast": "быстро",
    "ios_on_demand_title": "Всегда через VPN",
    "ios_on_demand_hint": "Переподключаться автоматически при смене сети и выходе из сна.",
    "ios_kill_switch_title": "Защита при обрыве",
    "ios_kill_switch_hint": "Если VPN отключится, сайты не откроются до восстановления связи.",
    "ios_public_servers_title": "Серверы других людей",
    "ios_public_servers_hint": "Если своих нет, искать сервер в открытом списке.",
    "ios_theme_title": "Оформление",
    "ios_theme_dark": "Тёмная",
    "ios_theme_light": "Светлая",
    "ios_theme_system": "Системная",
    "ios_qr_title": "Сканировать QR-код",
    "ios_qr_pick_photo": "Выбрать из Фото",
    "ios_qr_simulator_hint": "Камера здесь недоступна. Выберите фото с QR-кодом или вставьте ссылку.",
    "ios_subscription_refresh": "Обновить подписку",
    "ios_subscription_added": "Подписка сохранена",
    "ios_licences_summary": "Это приложение для iOS и iPadOS распространяется по GPL-3.0-only с дополнительным разрешением для App Store. Туннель использует Xray-core (MPL-2.0) через libXray и hev-socks5-tunnel (MIT).",
    "ios_kill_switch_pause_blocked": "Пауза недоступна, пока включена защита при обрыве.",
    "ios_verifying_exit": "Проверяем выход и сертификаты",
    "ios_a11y_toggle_vpn": "Включить или выключить VPN",
    "ios_a11y_country_picker": "Выбранная страна",
    "ios_a11y_scan_qr": "Сканировать QR-код",
    "ios_a11y_paste_link": "Вставить из буфера обмена",
    "ios_signed_verified": "Подпись списка подтверждена",
}


ANDROID_ALIASES = {
    "ios_qr_pick_photo": "scan_picture", "ios_subscription_added": "saved",
    "ios_tab_more": "more", "ios_own_screen_title": "help_own_server",
    "ios_warning_stranger_title": "way_risk", "ios_speed_normal": "speed_normal",
    "ios_speed_fast": "speed_fast", "ios_speed_slow": "speed_slow",
    "ios_theme_title": "theme", "ios_theme_light": "theme_light", "ios_theme_dark": "theme_dark",
    "ios_public_servers_title": "menu_public", "ios_qr_title": "add_scan",
    "ios_a11y_scan_qr": "add_scan", "ios_a11y_paste_link": "own_paste",
    "ios_subscription_refresh": "subscription_refresh", "ios_a11y_country_picker": "face_country",
    "ios_qr_simulator_hint": "scan_no_camera", "ios_verifying_exit": "health_starting",
    "ios_kill_switch_title": "routes_hide", "ios_kill_switch_hint": "routes_hide_hint",
    "ios_on_demand_hint": "autonet_always_on_hint", "ios_public_servers_hint": "face_how_from_text",
}


def unescape_android(text: str) -> str:
    """Convert Android XML string escaping and format specifiers to Apple .strings format."""
    if text is None:
        return ""
    value = text.strip()
    # Unescape Android backslash escapes.
    value = value.replace("\\'", "'")
    value = value.replace('\\"', '"')
    value = value.replace("\\n", "\n")
    value = value.replace("\\t", "\t")
    value = value.replace("\\\\", "\\")
    # Remove enclosing quotes if Android wrapped the whole string.
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        value = value[1:-1]
    # Convert Android positional & non-positional format specifiers.
    value = re.sub(r"%(\d+)\$s", r"%\1$@", value)
    value = re.sub(r"%(\d+)\$d", r"%\1$lld", value)
    value = re.sub(r"(?<!%)%s", "%@", value)
    value = re.sub(r"(?<!%)%d", "%lld", value)
    return value


def escape_apple_strings(value: str) -> str:
    """Escape a string value for Apple Localizable.strings."""
    out = value.replace("\\", "\\\\")
    out = out.replace('"', '\\"')
    out = out.replace("\n", "\\n")
    out = out.replace("\r", "")
    out = out.replace("\t", "\\t")
    return out


def load_locale_strings(folder: Path) -> dict[str, str]:
    found: dict[str, str] = {}
    if not folder.is_dir():
        return found
    for xml_path in sorted(folder.glob("*.xml")):
        try:
            root = ET.parse(xml_path).getroot()
        except ET.ParseError as exc:
            raise RuntimeError(f"Failed to parse {xml_path}: {exc}") from exc
        for el in root.findall("string"):
            name = el.attrib.get("name")
            if not name:
                continue
            raw = "".join(el.itertext())
            found[name] = unescape_android(raw)
    return found


def render_strings_file(pairs: list[tuple[str, str]], lang: str) -> str:
    lines = [
        f'/* SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception */',
        f'/* Generated by native/ios-vpn/scripts/sync_l10n.py for {lang}. */',
        "",
    ]
    for key, val in pairs:
        lines.append(f'"{escape_apple_strings(key)}" = "{escape_apple_strings(val)}";')
    return "\n".join(lines) + "\n"


def main() -> int:
    with Path(__file__).with_name("browser_strings.csv").open(encoding="utf-8") as file:
        browser = {row.pop("locale"): row for row in csv.DictReader(file, delimiter="|")}
    if set(browser) != set(LOCALE_MAP.values()) or any(not all(row.values()) for row in browser.values()):
        raise ValueError("Missing browser translations")
    english = load_locale_strings(ANDROID_RES / "values")
    all_keys = list(SELECTED_KEYS) + list(IOS_EXTRA_EN.keys())

    missing_en = [k for k in SELECTED_KEYS if k not in english]
    if missing_en:
        print(f"Missing EN Android keys: {missing_en}", file=sys.stderr)
        return 1

    IOS_RESOURCES.mkdir(parents=True, exist_ok=True)
    for android_dir, ios_lang in LOCALE_MAP.items():
        localized = english if android_dir == "values" else load_locale_strings(ANDROID_RES / android_dir)
        pairs: list[tuple[str, str]] = []
        for key in all_keys:
            if key in IOS_EXTRA_EN:
                if ios_lang == "ru":
                    value = IOS_EXTRA_RU[key]
                elif key == "ios_theme_system":
                    value = browser[ios_lang]["system"]
                elif ios_lang != "en" and key in ANDROID_ALIASES:
                    value = localized[ANDROID_ALIASES[key]]
                else:
                    value = IOS_EXTRA_EN[key]
            else:
                value = localized.get(key) or english[key]
            pairs.append((key, value))
        pairs.extend(("browser_" + key, value) for key, value in browser[ios_lang].items() if key != "system")
        pairs.append(("browser_app", "Proxy Workbench"))
        pairs.append(("browser_license", "GPL-3.0-only + App Store exception • Xray-core / libXray (MPL-2.0)"))
        out_dir = IOS_RESOURCES / f"{ios_lang}.lproj"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_file = out_dir / "Localizable.strings"
        out_file.write_text(render_strings_file(pairs, ios_lang), encoding="utf-8", newline="\n")
        # iOS reads the permission prompt from InfoPlist.strings, not Localizable.strings.
        camera = localized["scan_hint"] + " " + localized["scan_permission"]
        info = render_strings_file([("NSCameraUsageDescription", camera)], ios_lang)
        (out_dir / "InfoPlist.strings").write_text(info, encoding="utf-8", newline="\n")

    print(f"Generated {len(LOCALE_MAP)} .lproj bundles with {len(pairs)} keys each.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
