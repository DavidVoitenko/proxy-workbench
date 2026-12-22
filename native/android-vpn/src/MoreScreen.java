// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** Everything that the main page does not need. */
final class MoreScreen extends Screen {
    @Override String title() { return t("more"); }

    @Override void build() {
        row("keys_title", app.state().nodes.isEmpty() ? t("keys_empty") : t("home_ready", app.state().nodes.size()), new KeysScreen());
        row("routes_title", "", new RoutesScreen());
        row("give_title", t("give_hint"), new GiveScreen(null));
        row("receive_title", t("receive_hint"), new ReceiveScreen(null));
        row("entry_title", t("entry_row"), new EntryScreen(null));
        row("report_title", "", new ReportScreen());
        row("update_title", t("update_now", app.version()), new UpdateScreen());
        ui.row(page, t("language"), languageName(Locales.chosen(app)), this::language);
        row("expert_title", t("expert_hint"), new ExpertScreen());
        ui.note(page, t("license"));
    }

    private void row(String name, String hint, Screen next) { ui.row(page, t(name), hint, () -> app.open(next)); }

    /** Every language in its own words, so it is found by those who need it. */
    private String languageName(String code) {
        if (code == null) return t("language_phone");
        Locale locale = Locale.forLanguageTag(code);
        String name = locale.getDisplayLanguage(locale);
        return name.substring(0, 1).toUpperCase(locale) + name.substring(1);
    }

    private void language() {
        List<String> names = new ArrayList<>();
        names.add(languageName(null));
        for (String code : Locales.CODES) names.add(languageName(code));
        String now = Locales.chosen(app);
        app.choose(t("language"), names, now == null ? 0 : 1 + Locales.CODES.indexOf(now), index -> {
            Locales.choose(app, index == 0 ? null : Locales.CODES.get(index - 1));
            app.recreate();
        });
    }

    /** Pages that are restored after a change of the language, the theme or the font. The others hold somebody's data. */
    static Screen page(String name) {
        switch (name) {
            case "MoreScreen": return new MoreScreen();
            case "AddScreen": return new AddScreen();
            case "NoKeyScreen": return new NoKeyScreen();
            case "KeysScreen": return new KeysScreen();
            case "RoutesScreen": return new RoutesScreen();
            case "WhyScreen": return new WhyScreen();
            case "GiveScreen": return new GiveScreen(null);
            case "ReportScreen": return new ReportScreen();
            case "UpdateScreen": return new UpdateScreen();
            case "ReceiveScreen": return new ReceiveScreen(null);
            case "EntryScreen": return new EntryScreen(null);
            case "ScanScreen": return new ScanScreen(null);
            case "AppsScreen": return new AppsScreen();
            case "ExpertScreen": return new ExpertScreen();
            case "PoolScreen": return new PoolScreen();
            default: return null;
        }
    }
}
