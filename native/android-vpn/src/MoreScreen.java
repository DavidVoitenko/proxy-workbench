// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.res.ColorStateList;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.Switch;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** Everything that the main page does not need. */
final class MoreScreen extends Screen {
    private int order;
    private boolean appeared;

    @Override String title() { return t("settings"); }

    @Override void build() {
        order = 0;
        LinearLayout connection = group("section_connection");
        item(connection, "key", "menu_servers", () -> app.open(new KeysScreen())).setTooltipText(t("home_ready", app.state().nodes.size()));
        item(connection, "globe", "menu_sites", () -> app.open(new RoutesScreen()));
        item(connection, "apps", "apps_title", () -> app.open(new AppsScreen()));
        item(connection, "shield", "menu_always", app::vpnSettings);
        Switch strangers = new Switch(app);
        strangers.setText(t("menu_public"));
        strangers.setTextSize(16);
        strangers.setTextColor(ui.text());
        strangers.setSwitchPadding(ui.dp(8));
        strangers.setCompoundDrawablesRelative(ui.icon("people", 23, ui.emerald()), null, null, null);
        strangers.setCompoundDrawablePadding(ui.dp(14));
        strangers.setSaveEnabled(false);
        strangers.setFilterTouchesWhenObscured(true);
        strangers.setPaddingRelative(ui.dp(16), ui.dp(10), ui.dp(12), ui.dp(10));
        strangers.setMinimumHeight(ui.dp(56));
        strangers.setChecked(AutoRun.strangers(app));
        strangers.setThumbTintList(new ColorStateList(new int[][]{{android.R.attr.state_checked}, {}},
            new int[]{ui.emerald(), ui.muted()}));
        strangers.setOnCheckedChangeListener((button, checked) -> {
            if (checked == AutoRun.strangers(app)) return;
            if (!checked) AutoRun.strangers(app, false);
            else {
                button.setChecked(false);
                app.confirm(t("way_risk"), t("allow_public"), () -> {
                    AutoRun.strangers(app, true);
                    button.setChecked(true);
                });
            }
        });
        separate(connection);
        connection.addView(strangers, Ui.wide(0));
        appear(strangers);

        LinearLayout help = group("section_help");
        item(help, "send", "menu_share", () -> app.open(new GiveScreen(null))).setTooltipText(t("give_hint"));
        item(help, "file", "receive_title", () -> app.open(new ReceiveScreen(null)));
        item(help, "check", "entry_title", () -> app.open(new EntryScreen(null))).setTooltipText(t("entry_row"));
        item(help, "report", "menu_report", () -> app.open(new ReportScreen()));

        LinearLayout options = group("section_app");
        item(options, "language", "language", this::language);
        item(options, "update", "menu_update", () -> app.open(new UpdateScreen()));
        item(options, "advanced", "expert_title", () -> app.open(new ExpertScreen())).setTooltipText(t("expert_hint"));
        appeared = true;
        TextView note = ui.note(page, "Workbench VPN " + app.version() + "\n" + t("license"));
        note.setGravity(Gravity.CENTER);
        note.setPadding(0, ui.dp(20), 0, 0);
    }

    private LinearLayout group(String name) {
        TextView title = ui.heading(page, t(name), 15);
        title.setTextColor(ui.ink());
        title.setPaddingRelative(ui.dp(10), ui.dp(18), ui.dp(10), ui.dp(8));
        LinearLayout group = ui.column(page);
        group.setBackground(ui.panel(false));
        return group;
    }

    private void separate(LinearLayout group) {
        View divider = new View(app);
        divider.setBackgroundColor(ui.line());
        LinearLayout.LayoutParams line = new LinearLayout.LayoutParams(-1, Math.max(1, ui.dp(1)));
        line.setMarginStart(ui.dp(52));
        group.addView(divider, line);
    }

    private void appear(View view) {
        if (!appeared) ui.enter(view, 25 * order++, false);
    }

    private TextView item(LinearLayout group, String icon, String title, Runnable action) {
        if (group.getChildCount() > 0) separate(group);
        TextView row = ui.label(group, t(title), 16);
        row.setCompoundDrawablesRelative(ui.icon(icon, 23, ui.emerald()), null, ui.icon("next", 18, ui.muted()), null);
        row.setCompoundDrawablePadding(ui.dp(14));
        row.setPaddingRelative(ui.dp(16), ui.dp(12), ui.dp(14), ui.dp(12));
        row.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        ui.touch(row, action);
        row.setMinimumHeight(ui.dp(56));
        appear(row);
        return row;
    }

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
            case "FirstScreen": return new FirstScreen();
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
