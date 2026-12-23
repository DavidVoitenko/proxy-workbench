// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.content.Intent;
import android.net.Uri;
import android.widget.LinearLayout;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import org.proxyworkbench.vpn.check.FieldReport;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** A voluntary report. The person sees every letter of it before anything can leave the phone. */
final class ReportScreen extends Screen {
    private String country, operator, region, network, text;

    @Override public String title() { return t("menu_report"); }

    private static List<FieldReport.Attempt> attempts() {
        List<FieldReport.Attempt> tries = new ArrayList<>();
        if (TestScreen.keys != null) tries.addAll(FieldReport.collect(TestScreen.tested, TestScreen.keys));
        if (TestScreen.sites != null) tries.addAll(FieldReport.collectSites(TestScreen.sites));
        return tries;
    }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), true, true);
        if (attempts().isEmpty()) {
            p.emblem(page, "report", Parts.PURPLE);
            p.lead(page, t("report_hint"), true);
            p.main(page, t("bypass_test"), () -> app.open(new TestScreen(true, true)));
            if (!app.state().nodes.isEmpty()) p.second(page, t("keys_test"), () -> app.open(new TestScreen(false, true)));
            p.calm();
            return;
        }
        if (text != null) {
            exact(p);
            return;
        }
        p.emblem(page, "report", Parts.PURPLE);
        p.lead(page, t("report_hint"), true);
        if (network == null) {
            String here = Look.country(app).toLowerCase(Locale.ROOT);
            country = FieldReport.COUNTRIES.containsKey(here) ? here : null;
            network = "wifi".equals(Look.link(app)) ? "home" : "mobile";
        }
        LinearLayout form = p.group(page);
        List<String> countries = new ArrayList<>(FieldReport.COUNTRIES.keySet());
        choice(p, form, "globe", "report_country", countries, country, this::countryName, value -> {
            if (!value.equals(country)) operator = region = null;
            country = value;
        });
        if (country == null) {
            p.calm();
            return;
        }
        choice(p, form, "phone", "report_operator", FieldReport.operators(country), operator, ReportScreen::operatorName, value -> operator = value);
        choice(p, form, "wifi", "report_network", FieldReport.NETWORKS, network, value -> t("report_" + value), value -> network = value);
        if (!FieldReport.regions(country).isEmpty()) {
            List<String> regions = new ArrayList<>(FieldReport.regions(country));
            regions.add(0, "");
            choice(p, form, "list", "report_region", regions, region == null ? "" : region, ReportScreen::regionName, value -> region = value.isEmpty() ? null : value);
        }
        p.main(page, t("report_show"), this::compose);
        p.calm();
    }

    private interface Namer { String name(String value); }

    private void choice(Parts p, LinearLayout form, String icon, String name, List<String> values, String now, Namer names,
                        java.util.function.Consumer<String> set) {
        List<String> words = new ArrayList<>();
        for (String value : values) words.add(names.name(value));
        int index = values.indexOf(now);
        p.row(form, icon, Parts.PURPLE, t(name), index < 0 ? t("report_choose") : words.get(index), "", () -> app.choose(t(name), words, index, chosen -> {
            set.accept(values.get(chosen));
            redrawHere();
        }));
    }

    private String countryName(String code) {
        String name = new Locale("", code.toUpperCase(Locale.ROOT)).getDisplayCountry(app.getResources().getConfiguration().getLocales().get(0));
        return name.isEmpty() ? FieldReport.COUNTRIES.get(code) : name;
    }

    private static String operatorName(String code) { return code.endsWith("-other") ? Lang.t("report_other") : FieldReport.OPERATORS.get(code); }

    private static String regionName(String code) { return code.isEmpty() ? Lang.t("report_no_region") : Lang.t("region_" + code.replace('-', '_')); }

    private void compose() {
        if (operator == null) {
            app.say(t("report_need_operator"), Ui.WAIT);
            return;
        }
        try {
            text = FieldReport.build(attempts(), operator, region, network, WhyScreen.active(), System.currentTimeMillis());
            redraw();
        } catch (OpenNodes.Failure failure) {
            app.say(Problem.text(failure.code), Ui.BAD);
        }
    }

    private void exact(Parts p) {
        p.lead(page, t("report_exact"), true);
        LinearLayout card = p.card(page);
        android.widget.TextView words = p.words(card, text.trim(), 15, 400, ui.text());
        words.setTypeface(android.graphics.Typeface.MONOSPACE);
        words.setTextIsSelectable(false);
        if (region != null) p.note(page, t("report_narrow"));
        if (FieldReport.nothingWorked(text)) p.hint(page, "help", t("report_nothing"), Parts.AMBER);
        p.main(page, t("share"), () -> app.shareText(text));
        p.second(page, t("copy"), () -> app.copy(text));
        LinearLayout more = p.details(page, false);
        p.note(more, t("report_github"));
        p.row(more, "link", Parts.PURPLE, t("report_open"), () -> {
            String link;
            try { link = FieldReport.github(text); }
            catch (OpenNodes.Failure failure) {
                app.say(Problem.text(failure.code), Ui.BAD);
                return;
            }
            app.launch(new Intent(Intent.ACTION_VIEW, Uri.parse(link)), -1, "error_generic");
        });
    }

    @Override public boolean back() {
        if (text == null) return false;
        text = null;
        redraw();
        return true;
    }

}
