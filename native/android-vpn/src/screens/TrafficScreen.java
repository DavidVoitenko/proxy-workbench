// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.content.Intent;
import android.provider.Settings;
import android.text.InputType;
import android.text.format.DateFormat;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.text.SimpleDateFormat;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import org.proxyworkbench.vpn.session.Usage;
import org.proxyworkbench.vpn.session.UsageStore;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** How much has gone through the VPN: today, in a week, in a month, and an own limit that only gives notice. */
public final class TrafficScreen extends Screen {
    private static final long GB = 1L << 30;
    private static final int[] LIMITS = {1, 2, 5, 10, 20, 50};

    @Override public String title() { return t("daily_use_title"); }

    @Override public void build() {
        UsageStore.look(app, false);
        Parts p = new Parts(this);
        p.head(title(), false, true);
        LinearLayout sums = p.group(page);
        sum(p, sums, t("ui_today"), UsageStore.today(app));
        sum(p, sums, t("daily_use_week"), UsageStore.week(app));
        sum(p, sums, t("daily_use_month", date(UsageStore.monthBegan(app))), UsageStore.month(app));
        p.note(page, t("daily_use_counted"));
        limit(p);
        List<Usage.Day> days = UsageStore.days(app);
        if (days.isEmpty()) return;
        p.section(page, t("daily_use_days"));
        LinearLayout more = p.details(page, false);
        LinearLayout list = p.group(more);
        for (Usage.Day day : days) sum(p, list, date(day.date), day.sum);
        p.quiet(page, t("daily_erase"), () -> app.confirm(t("daily_use_erase_ask"), t("daily_erase"), () -> {
            UsageStore.erase(app);
            redraw();
        }));
    }

    /** "1 December" in the language of the app, which can be another one than that of the phone. */
    static String date(LocalDate day) {
        Locale words = Locale.forLanguageTag(Lang.t("language_code"));
        return new SimpleDateFormat(DateFormat.getBestDateTimePattern(words, "dMMMM"), words).format(Date.from(day.atTime(12, 0).atZone(ZoneId.systemDefault()).toInstant()));
    }

    private void sum(Parts p, LinearLayout group, String name, Usage.Sum measured) {
        LinearLayout row = p.bare(group, null);
        Usage.Sum sum = measured.even();
        String parts = t("daily_use_parts", UsageStore.text(sum.mobile), UsageStore.text(sum.other)), all = UsageStore.text(sum.all());
        p.text(row, name, parts.replace(" \u00B7 ", ui.rtl() ? "\n\u200F" : "\n")); // the dot would hang at the end of a line, and "Wi-Fi" turns no line around
        TextView value = p.words(row, all, p.narrow() ? 17 : 19, 700, ui.text());
        value.setFontFeatureSettings("tnum");
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(-2, -2);
        place.setMarginStart(p.dp(12));
        value.setLayoutParams(place);
        row.setContentDescription(Lang.join(name + ":", all + ".", parts));
        row.setFocusable(true);
    }

    private void limit(Parts p) {
        long limit = UsageStore.limit(app);
        p.section(page, t("daily_use_limit"));
        LinearLayout card = p.tall(p.bare(page, null));
        p.text(card, t("daily_use_own"), t("daily_use_own_hint"));
        p.toggle(card, limit > 0, on -> {
            UsageStore.limit(app, on ? 5 * GB : 0);
            page.post(this::redrawHere);
            return true;
        });
        if (limit == 0) return;
        if (UsageStore.silent(app)) p.row(p.group(page), "help", Parts.AMBER, t("auto_silent"), () -> app.launch( // and then no notice would come
            new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, app.getPackageName()), -1, "error_generic"));
        long used = UsageStore.used(app);
        int percent = Usage.percent(used, limit);
        p.hint(page, "gauge", t("daily_use_state", UsageStore.text(used), UsageStore.text(limit)), percent >= Usage.FULL ? Parts.RED : percent >= Usage.NEAR ? Parts.AMBER : Parts.GREEN);
        Parts.Flow chips = p.chips(page);
        for (int size : LIMITS) p.chip(chips, null, UsageStore.text(size * GB), size * GB == limit, () -> set(size * GB));
        Parts.Field typed = p.new Field(page, "gauge", t("daily_use_typed"), t("daily_use_typed"), false);
        typed.edit.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL);
        p.second(page, t("save"), () -> {
            double wanted;
            try { wanted = Double.parseDouble(typed.text().replace(',', '.').replaceAll("[^0-9.]", "")); }
            catch (NumberFormatException none) { wanted = 0; }
            if (wanted < .1 || wanted > 10_000) typed.edit.setError(t("daily_use_typed"));
            else set((long) (wanted * GB));
        });
        LinearLayout what = p.group(page);
        boolean all = UsageStore.all(app);
        p.choice(what, t("daily_use_mobile_only"), !all, () -> count(false));
        p.choice(what, t("daily_use_everything"), all, () -> count(true));
        p.row(p.group(page), "clock", Parts.AZURE, t("daily_use_start"), "", Lang.number(UsageStore.start(app)), () -> {
            List<String> names = new ArrayList<>();
            for (int day = 1; day <= Usage.LAST_START; day++) names.add(Lang.number(day));
            app.choose(t("daily_use_start"), names, UsageStore.start(app) - 1, index -> {
                UsageStore.start(app, index + 1);
                redrawHere();
            });
        });
    }

    private void set(long bytes) {
        UsageStore.limit(app, bytes);
        redrawHere();
        app.notice(t("saved"));
    }

    private void count(boolean all) {
        if (all == UsageStore.all(app)) return;
        UsageStore.all(app, all);
        redrawHere();
    }
}
