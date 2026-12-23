# SPDX-License-Identifier: GPL-3.0-only
"""Accessibility checks for the Android Java UI: roles, states, contrast, 200% font growth, RTL, remote focus, and motion."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'native/android-vpn/src'


def _read(rel):
    return (SRC / rel).read_text(encoding='utf-8')


def _lin(channel):
    value = channel / 255.0
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def _lum(argb):
    return 0.2126 * _lin((argb >> 16) & 0xFF) + 0.7152 * _lin((argb >> 8) & 0xFF) + 0.0722 * _lin(argb & 0xFF)


def _over(fg, bg):
    alpha = ((fg >> 24) & 0xFF) / 255.0
    red = round(((fg >> 16) & 0xFF) * alpha + ((bg >> 16) & 0xFF) * (1.0 - alpha))
    green = round(((fg >> 8) & 0xFF) * alpha + ((bg >> 8) & 0xFF) * (1.0 - alpha))
    blue = round((fg & 0xFF) * alpha + (bg & 0xFF) * (1.0 - alpha))
    return 0xFF000000 | (red << 16) | (green << 8) | blue


def _blend(a, b, part):
    out = 0
    for shift in range(0, 32, 8):
        out |= round(((a >> shift) & 0xFF) * (1.0 - part) + ((b >> shift) & 0xFF) * part) << shift
    return out


def _ratio(fg, bg):
    if ((fg >> 24) & 0xFF) < 0xFF:
        fg = _over(fg, bg)
    l1, l2 = _lum(fg), _lum(bg)
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)


def _hex(text, pattern, group=1):
    match = re.search(pattern, text, re.S)
    if not match:
        raise AssertionError(f'Pattern not found: {pattern}')
    return int(match.group(group), 16)


class AccessibilityRolesAndStates(unittest.TestCase):
    def test_shared_touch_and_press_assign_button_role_and_min_size(self):
        ui = _read('ui/Ui.java')
        self.assertIn('public static void asButton(View view)', ui)
        touch = ui[ui.index('public void touch('):ui.index('public LinearLayout horizontal(')]
        self.assertIn('if (!(view instanceof Button) && !(view instanceof CompoundButton)) asButton(view);', touch)
        self.assertIn('view.setMinimumHeight(dp(48));', touch)
        self.assertIn('view.setMinimumWidth(dp(48));', touch)

        parts = _read('ui/Parts.java')
        press = parts[parts.index('public void press('):parts.index('public void appear(')]
        self.assertIn('view.setMinimumWidth(Math.max(view.getMinimumWidth(), dp(48)));', press)
        self.assertIn('if (!(view instanceof Button) && !(view instanceof android.widget.CompoundButton)) Ui.asButton(view);', press)

    def test_country_and_keys_and_proxies_expose_state_not_only_colour(self):
        country = _read('screens/CountryScreen.java')
        self.assertIn('row.setSelected(used);', country)
        self.assertIn('t("health_connected")', country[country.index('private void servers('):])
        self.assertIn('new Parts.Mark(p, true)', country[country.index('private void servers('):])
        self.assertIn('CountriesScreen.Signal(ui, item.fresh(System.currentTimeMillis()) ? Countries.Speed.of(item.ms) : Countries.Speed.UNKNOWN, used)', country)

        countries = _read('screens/CountriesScreen.java')
        sig = countries[countries.index('static final class Signal'):]
        self.assertIn('setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);', sig)
        self.assertIn('Paint.Style.STROKE', sig)

        keys = _read('screens/keys/KeysScreen.java')
        server = keys[keys.index('static LinearLayout server('):keys.index('public static Integer delay(')]
        self.assertIn('row.setSelected(picked);', server)
        self.assertNotIn('status(node)', server)

        proxies = _read('screens/ProxiesScreen.java')
        self.assertIn('row.setSelected(opened == proxy);', proxies)

    def test_recent_countries_exposes_long_click_action(self):
        home = _read('screens/HomeScreen.java')
        recent = home[home.index('private void recentCountries('):home.index('private void otherServer(')]
        self.assertIn('ACTION_LONG_CLICK, t("quick_remove")', recent)

    def test_risk_card_is_not_a_live_region_and_trouble_announces_reason(self):
        parts = _read('ui/Parts.java')
        risk = parts[parts.index('public void risk('):parts.index('public TextView hint(')]
        self.assertIn('words.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_NONE);', risk)

        home = _read('screens/HomeScreen.java')
        trouble = home[home.index('private void trouble()'):]
        self.assertIn('why.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);', trouble)

    def test_consent_dialog_uses_real_neutral_button(self):
        main = _read('MainActivity.java')
        window = main[main.index('public AlertDialog window('):main.index('public void choose(')]
        self.assertIn('AlertDialog.BUTTON_NEUTRAL', window)
        consent = main[main.index('public void consent('):main.index('public void load(')]
        self.assertIn('.setNeutralButton(Lang.t("risk_title"), null)', consent)
        self.assertNotIn('ClickableSpan', consent)


class AccessibilityContrast(unittest.TestCase):
    def test_selected_row_contrast_passes_in_dark_theme(self):
        parts = _read('ui/Parts.java')
        top = _hex(parts, r'case SELECTED:.*?top = dark \? 0x([0-9A-Fa-f]{8})')
        bot = _hex(parts, r'case SELECTED:.*?bottom = dark \? 0x([0-9A-Fa-f]{8})')
        dark_block = re.search(r'DARK = \{(.*?)\};', parts, re.S).group(1)
        amber_dark = int(re.findall(r', 0x([0-9A-Fa-f]{8})\}', dark_block)[5], 16)
        for bg in (top, bot):
            self.assertGreaterEqual(_ratio(0xFFF9FCFB, bg), 4.5)
            self.assertGreaterEqual(_ratio(0xFFDDFBEF, bg), 4.5)
            self.assertGreaterEqual(_ratio(amber_dark, bg), 4.5)

    def test_promo_card_contrast_passes_over_glow_and_tide(self):
        parts = _read('ui/Parts.java')
        top = _hex(parts, r'case PROMO:\s*top = 0x([0-9A-Fa-f]{8});')
        bot = _hex(parts, r'case PROMO:.*?bottom = 0x([0-9A-Fa-f]{8});')
        spot = _hex(parts, r'kind == PROMO \? 0x([0-9A-Fa-f]{8})')
        tide = _hex(parts, r'tide = new LinearGradient\([^)]*, 0x([0-9A-Fa-f]{8}), 0x')
        for bg in (top, _over(spot, top), bot, _over(tide, bot)):
            self.assertGreaterEqual(_ratio(0xFFFFFFFF, bg), 4.5)
            self.assertGreaterEqual(_ratio(0xFFD5F7E8, bg), 4.5)

    def test_dark_warm_and_fresh_cards_pass_for_all_tint_texts(self):
        parts = _read('ui/Parts.java')
        warm_spot = _hex(parts, r'kind == WARM \? dark \? 0x([0-9A-Fa-f]{8})')
        fresh_spot = _hex(parts, r'kind == FRESH \? dark \? 0x([0-9A-Fa-f]{8})')
        dark_block = re.search(r'DARK = \{(.*?)\};', parts, re.S).group(1)
        fgs = [int(h, 16) for h in re.findall(r', 0x([0-9A-Fa-f]{8})\}', dark_block)]
        self.assertEqual(len(fgs), 7)
        warm_bg = _over(warm_spot, 0xFF16211F)
        fresh_bg = _over(fresh_spot, 0xFF122925)
        for fg in fgs:
            self.assertGreaterEqual(_ratio(fg, warm_bg), 4.5)
            self.assertGreaterEqual(_ratio(fg, fresh_bg), 4.5)

    def test_light_amber_passes_on_light_selected_row(self):
        parts = _read('ui/Parts.java')
        light_block = re.search(r'LIGHT = \{(.*?)\};', parts, re.S).group(1)
        amber_fg = int(re.findall(r', 0x([0-9A-Fa-f]{8})\}', light_block)[5], 16)
        sel_bot = _hex(parts, r'case SELECTED:.*?bottom = dark \? 0x[0-9A-Fa-f]{8} : 0x([0-9A-Fa-f]{8});')
        self.assertGreaterEqual(_ratio(amber_fg, sel_bot), 4.5)

    def test_toggle_tracks_and_knobs_pass_ui_contrast(self):
        parts = _read('ui/Parts.java')
        match = re.search(
            r'blend\(dark \? 0x([0-9A-Fa-f]{8}) : 0x([0-9A-Fa-f]{8}), dark \? 0x([0-9A-Fa-f]{8}) : 0x([0-9A-Fa-f]{8}), place\)',
            parts,
        )
        dark_off, light_off, dark_on, light_on = (int(g, 16) for g in match.groups())
        shine = _hex(parts, r'shine = new LinearGradient\([^)]*, 0x([0-9A-Fa-f]{8}), 0x00FFFFFF')
        dark_off_knob = _hex(parts, r'blend\(dark \? 0x([0-9A-Fa-f]{8}) : 0xFFFFFFFF, 0xFFFFFFFF, place\)')
        self.assertGreaterEqual(_ratio(dark_off, 0xFF14221F), 3.0)
        self.assertGreaterEqual(_ratio(dark_off_knob, dark_off), 3.0)
        self.assertGreaterEqual(_ratio(dark_on, 0xFF14221F), 3.0)
        self.assertGreaterEqual(_ratio(0xFFFFFFFF, _over(shine, dark_on)), 3.0)
        self.assertGreaterEqual(_ratio(light_off, 0xFFFFFFFF), 3.0)
        self.assertGreaterEqual(_ratio(0xFFFFFFFF, light_off), 3.0)
        self.assertGreaterEqual(_ratio(light_on, 0xFFFFFFFF), 3.0)
        self.assertGreaterEqual(_ratio(0xFFFFFFFF, _over(shine, light_on)), 3.0)

    def test_borders_radio_signal_nav_and_connect_orb_contrast(self):
        ui = _read('ui/Ui.java')
        dark_field_border = _hex(ui, r'box\(surface\(\), dark \? 0x([0-9A-Fa-f]{8}) : 0x[0-9A-Fa-f]{8}, RADIUS_CARD\)')
        self.assertGreaterEqual(_ratio(dark_field_border, 0xFF080C12), 3.0)

        parts = _read('ui/Parts.java')
        light_field_rim = _hex(parts, r'field \? 0x([0-9A-Fa-f]{8}) : 0x240C2C2A')
        light_field_foot = _hex(parts, r'field \? 0x([0-9A-Fa-f]{8}) : 0x380C2C2A')
        self.assertGreaterEqual(_ratio(light_field_rim, 0xFFF4F7F8), 3.0)
        self.assertGreaterEqual(_ratio(light_field_foot, 0xFFF4F7F8), 3.0)

        radio_match = re.search(r'ui\.box\(0, dark \? 0x([0-9A-Fa-f]{8}) : 0x([0-9A-Fa-f]{8}), MARK / 2\)', parts)
        dark_radio, light_radio = (int(g, 16) for g in radio_match.groups())
        self.assertGreaterEqual(_ratio(dark_radio, 0xFF14221F), 3.0)
        self.assertGreaterEqual(_ratio(light_radio, 0xFFFFFFFF), 3.0)

        fold_light = float(re.search(r'foldScale = dark \? \.34f : (\.[0-9]+)f', parts).group(1))
        ribbon_bg = _blend(0xFFF4F7F8, 0xFF92D2DC, fold_light)
        self.assertGreaterEqual(_ratio(0xFF06704E, ribbon_bg), 4.5)
        self.assertGreaterEqual(_ratio(0xFF4A605E, ribbon_bg), 4.5)

        countries = _read('screens/CountriesScreen.java')
        sig_match = re.search(r'inactive = onSelected \? active : \(ui\.dark \? 0x([0-9A-Fa-f]{8}) : 0x([0-9A-Fa-f]{8})\)', countries)
        dark_sig, light_sig = (int(g, 16) for g in sig_match.groups())
        self.assertGreaterEqual(_ratio(dark_sig, 0xFF14221F), 3.0)
        self.assertGreaterEqual(_ratio(light_sig, 0xFFFFFFFF), 3.0)

        nav = _read('ui/Navigation.java')
        light_glow = _hex(nav, r'ui\.dark \? 0x[0-9A-Fa-f]{8} : 0x([0-9A-Fa-f]{8})')
        self.assertGreaterEqual(_ratio(0xFF06704E, _over(light_glow, 0xFFFFFFFF)), 4.5)

        connect = _read('ui/ConnectView.java')
        mid = _hex(connect, r'filled = new RadialGradient\([^;]*0xFF00774D,0x([0-9A-Fa-f]{8}),0xFF20')
        self.assertGreaterEqual(_ratio(0xFFFFFFFF, mid), 3.0)
        for colour in re.search(r': new int\[\]\{(0xFF0A9468,0xFF08805A,0xFF06704E),', connect).group(1).split(','):
            self.assertGreaterEqual(_ratio(0xFFFFFFFF, int(colour, 16)), 3.0)
        button = re.search(r'case MAIN:.*?top = dark \? 0x\w{8} : 0x(\w{8}); bottom = dark \? 0x\w{8} : 0x(\w{8});', parts, re.S)
        for colour in button.groups():      # white words on the filled button of the light theme
            self.assertGreaterEqual(_ratio(0xFFFFFFFF, _over(0x33FFFFFF, int(colour, 16))), 3.0)
            self.assertGreaterEqual(_ratio(0xFFFFFFFF, int(colour, 16)), 4.0)


class AccessibilityScalingRtlAndMotion(unittest.TestCase):
    def test_headings_code_labels_and_chips_grow_at_large_font(self):
        parts = _read('ui/Parts.java')
        head = parts[parts.index('public TextView head('):parts.index('private TextView headline(')]
        self.assertNotIn('setMaxLines(2)', head)
        self.assertNotIn('TruncateAt.END', head)

        code = parts[parts.index('public LinearLayout code('):parts.index('public TextView lead(')]
        self.assertIn('line.setMaxLines(2);', code)
        self.assertIn('line.setMinHeight(dp(40));', code)
        self.assertIn('new LinearLayout.LayoutParams(-1, -2)', code)

        home = _read('screens/HomeScreen.java')
        chip = home[home.index('private LinearLayout actionChip('):home.index('private void switchServer(')]
        self.assertIn('label.setSingleLine(!ui.large());', chip)

    def test_rtl_mirroring_and_ltr_technical_text(self):
        parts = _read('ui/Parts.java')
        self.assertIn('name.equals("list")', parts)
        sized = parts[parts.index('private static class Sized'):parts.index('private static final class Turned')]
        self.assertIn('public boolean isAutoMirrored()', sized)
        self.assertIn('public void setAutoMirrored(boolean mirrored)', sized)
        code = parts[parts.index('public LinearLayout code('):parts.index('public TextView lead(')]
        self.assertIn('line.setTextDirection(View.TEXT_DIRECTION_LTR);', code)

        ui = _read('ui/Ui.java')
        self.assertGreaterEqual(ui.count('setTextDirection(View.TEXT_DIRECTION_LTR)'), 2)
        countries = _read('screens/CountriesScreen.java')
        self.assertIn('search.setTextDirection(View.TEXT_DIRECTION_LOCALE);', countries)

        for rel, count in (
            ('screens/keys/GiveScreen.java', 1),
            ('screens/ShareVpnScreen.java', 2),
            ('screens/HealthScreen.java', 1),
            ('screens/ReportScreen.java', 1),
            ('usb/UsbPanel.java', 2),
        ):
            self.assertGreaterEqual(_read(rel).count('setTextDirection('), count, rel)

        track = _read('ui/StepTrack.java')
        self.assertIn('Lang.t("home_tor", "\\u2066" + Lang.number(done) + "%\\u2069")', track)

    def test_usb_panel_error_scroll_respects_reduced_motion(self):
        usb = _read('usb/UsbPanel.java')
        fn = usb[usb.index('private void showFormError('):usb.index('public void open()')]
        self.assertEqual(fn.count('if (Ui.motion()) scroll.smoothScrollTo('), 2)
        self.assertEqual(fn.count('else scroll.scrollTo('), 2)


if __name__ == '__main__':
    unittest.main()
