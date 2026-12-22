// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.Intent;
import android.net.Uri;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** A voluntary report. The person sees every letter of it before anything can leave the phone. */
final class ReportScreen extends Screen {
    private String country, operator, region, network, text;

    @Override String title() { return t("report_title"); }

    private static List<FieldReport.Attempt> attempts() {
        List<FieldReport.Attempt> tries = new ArrayList<>();
        if (TestScreen.keys != null) tries.addAll(FieldReport.collect(TestScreen.tested, TestScreen.keys));
        if (TestScreen.sites != null) tries.addAll(FieldReport.collectSites(TestScreen.sites));
        return tries;
    }

    @Override void build() {
        ui.label(page, t("report_hint"), 16);
        if (attempts().isEmpty()) {
            ui.message(page, t("error_nothing_to_report"), Ui.WAIT);
            if (!app.state().nodes.isEmpty()) ui.button(page, t("keys_test"), Ui.PRIMARY, () -> app.open(new TestScreen(false, true)));
            ui.button(page, t("bypass_test"), Ui.TONAL, () -> app.open(new TestScreen(true, true)));
            return;
        }
        if (text != null) {
            exact();
            return;
        }
        if (network == null) {
            String here = Look.country(app).toLowerCase(Locale.ROOT);
            country = FieldReport.COUNTRIES.containsKey(here) ? here : null;
            network = "wifi".equals(Look.link(app)) ? "home" : "mobile";
        }
        List<String> countries = new ArrayList<>(FieldReport.COUNTRIES.keySet());
        choice("report_country", countries, country, this::countryName, value -> {
            if (!value.equals(country)) operator = region = null;
            country = value;
        });
        if (country == null) return;
        choice("report_operator", FieldReport.operators(country), operator, ReportScreen::operatorName, value -> operator = value);
        choice("report_network", FieldReport.NETWORKS, network, value -> t("report_" + value), value -> network = value);
        if (!FieldReport.regions(country).isEmpty()) {
            List<String> regions = new ArrayList<>(FieldReport.regions(country));
            regions.add(0, "");
            choice("report_region", regions, region == null ? "" : region, ReportScreen::regionName, value -> region = value.isEmpty() ? null : value);
        }
        ui.button(page, t("report_show"), Ui.PRIMARY, this::compose);
    }

    private interface Namer { String name(String value); }

    private void choice(String name, List<String> values, String now, Namer names, java.util.function.Consumer<String> set) {
        List<String> words = new ArrayList<>();
        for (String value : values) words.add(names.name(value));
        int index = values.indexOf(now);
        ui.row(page, t(name), index < 0 ? t("report_choose") : words.get(index), () -> app.choose(t(name), words, index, chosen -> {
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

    private void exact() {
        ui.label(page, t("report_exact"), 16);
        ui.code(page, text.trim(), 14);
        if (region != null) ui.note(page, t("report_narrow"));
        if (FieldReport.nothingWorked(text)) ui.message(page, t("report_nothing"), Ui.WAIT);
        ui.button(page, t("share"), Ui.PRIMARY, () -> app.shareText(text));
        ui.button(page, t("copy"), Ui.SECONDARY, () -> app.copy(text));
        ui.message(page, t("report_github"), Ui.WAIT);
        ui.button(page, t("report_open"), Ui.SECONDARY, () -> {
            String link;
            try { link = FieldReport.github(text); }
            catch (OpenNodes.Failure failure) {
                app.say(Problem.text(failure.code), Ui.BAD);
                return;
            }
            app.launch(new Intent(Intent.ACTION_VIEW, Uri.parse(link)), -1, "error_generic");
        });
    }

    @Override boolean back() {
        if (text == null) return false;
        text = null;
        redraw();
        return true;
    }

}
