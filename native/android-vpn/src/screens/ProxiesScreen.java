// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.SharedPreferences;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.IOException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.check.ServiceDesk;
import org.proxyworkbench.vpn.screens.keys.AddScreen;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.search.ReserveKeeper;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.ProxyFinder;
import org.proxyworkbench.vpn.state.Json;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** Free proxies that work now, to copy, to share or to connect through. The search lives only while this page is seen. */
final class ProxiesScreen extends Screen {
    private static final ProxyFinder FINDER = new ProxyFinder(); // the page may be left and opened again
    private final Map<ProxyFinder.Proxy, LinearLayout> places = new HashMap<>();
    private Parts p;
    private LinearLayout list;
    private TextView working, progress;
    private boolean searching;
    private String ended = "";              // a sentence about the last search
    private ProxyFinder.Proxy opened, asked; // with its actions below it, and the one that is checked again
    private Look again;

    @Override public String title() { return t("proxies_title"); }

    @Override public void build() {
        p = new Parts(this);
        p.head(title(), true, true);
        places.clear();
        list = null;
        working = progress = null;
        boolean first = FINDER.found.isEmpty() && !searching;
        if (first) {
            if (!p.large()) p.art(page, "open", p.narrow() ? 150 : 184); // the button stays in sight
            p.lead(page, t("proxies_lead"), true);
        }
        p.hint(page, "people", t("proxies_risk"), Parts.AMBER);
        p.quiet(page, t("risk_title"), () -> app.open(new RiskScreen()));
        choice();
        if (searching) status();
        else p.main(page, t(FINDER.fresh(SystemClock.elapsedRealtime()) ? "proxies_more" : "proxies_find"), this::start);
        if (!ended.isEmpty()) p.lead(page, ended, true).setPadding(p.dp(10), p.dp(16), p.dp(10), 0);
        results();
        LinearLayout more = p.details(page, false);
        p.note(more, t("proxies_how"));
        p.note(more, Lang.join(t("proxies_sources"), "\n" + String.join("\n", pages())).replace("\n ", "\n"));
        if (first) p.calm();
    }

    private List<String> pages() {
        try { return ProxyFinder.homepages(ReserveKeeper.asset(app, ProxyFinder.FILE)); }
        catch (IOException | RuntimeException missing) { return new ArrayList<>(); }
    }

    // ---- What the person wants ----

    private void choice() {
        LinearLayout row = p.bare(page, this::countries);
        p.flag(row, FINDER.country, p.narrow() ? 40 : 44);
        p.text(row, FINDER.country == null ? t("proxies_any") : Countries.name(FINDER.country), "");
        p.arrow(row);
        Parts.Flow kinds = p.chips(page);
        for (String kind : new String[]{"", "http", "socks5"})
            p.chip(kinds, null, kind.isEmpty() ? t("proxies_kinds") : kind.equals("http") ? "HTTP" : "SOCKS5", kind.equals(FINDER.kind), () -> {
                if (kind.equals(FINDER.kind)) return;
                FINDER.kind = kind;
                chosen();
            });
    }

    /** Countries where a proxy works now stand first and with their number. For the others the search has to look. */
    private void countries() {
        Map<String, Integer> here = FINDER.places();
        List<String> codes = new ArrayList<>(here.keySet()), names = new ArrayList<>();
        codes.addAll(FINDER.others(here.keySet()));
        names.add(t("proxies_any"));
        for (String code : codes) names.add(Flag.draw(code) + "  " + Countries.name(code) + (here.containsKey(code) ? "\u00A0· " + here.get(code) : ""));
        app.choose(t("proxies_country"), names, FINDER.country == null ? 0 : codes.indexOf(FINDER.country) + 1, index -> {
            String code = index == 0 ? null : codes.get(index - 1);
            if (code == null ? FINDER.country == null : code.equals(FINDER.country)) return;
            FINDER.country = code;
            chosen();
        });
    }

    /** A search that runs goes on for the new choice, and what was found stays. */
    private void chosen() {
        ended = "";
        opened = null;
        if (searching) search();
        else redrawHere();
    }

    // ---- The search ----

    private void start() { agreed(t("proxies_find"), true, this::search); }

    /** Whatever the person has not been told yet is one question. `whole`: a search, which costs traffic. */
    private void agreed(String yes, boolean whole, Runnable then) {
        if (exposed(carrier())) return; // before a question whose answer would lead nowhere
        SharedPreferences memory = app.getSharedPreferences("screen", Context.MODE_PRIVATE);
        java.util.Map<String, String> news = new java.util.LinkedHashMap<>();
        if (!Model.others(app)) news.put("proxies", t("proxies_ask"));
        if (carrier() == null) news.put("proxies_seen", t("proxies_seen"));
        if (whole && ReserveKeeper.metered(app)) news.put("proxies_mobile", t("proxies_mobile"));
        news.keySet().removeIf(name -> memory.getBoolean(name, false));
        if (news.isEmpty()) {
            then.run();
            return;
        }
        app.confirm(String.join("\n\n", news.values()), yes, () -> {
            SharedPreferences.Editor edit = memory.edit();
            for (String name : news.keySet()) edit.putBoolean(name, true);
            edit.apply();
            then.run();
        });
    }

    /** The server in use. Lists and strangers with a proxy see it then, and not this phone. */
    private OpenNodes.Node carrier() { return ServiceDesk.server(app); }

    /** True when nothing may be asked now, and the page says why. */
    private boolean exposed(OpenNodes.Node carrier) {
        if (!app.state().hide || carrier != null) return false;
        app.say(t("proxies_hidden"), Ui.WAIT);
        return true;
    }

    private void search() {
        OpenNodes.Node carrier = carrier();
        if (exposed(carrier)) return;
        Map<String, Object> task;
        try { task = FINDER.search(ReserveKeeper.asset(app, ProxyFinder.FILE), carrier != null, SystemClock.elapsedRealtime()); }
        catch (IOException | RuntimeException broken) {
            app.say(t("error_generic"), Ui.BAD);
            return;
        }
        stopAsking();
        ask(Look.proxies(app, task, app.state(), carrier, this::hear, new Look.Answer<Map<String, Object>>() {
            @Override public void done(Map<String, Object> answer) { end(ProxyFinder.End.of(answer)); }
            @Override public void failed(String code) {
                over("");
                app.say(Problem.text(code), Ui.BAD);
            }
        }));
        searching = true;
        ended = "";
        opened = null;
        redrawHere();
    }

    private void hear(Map<String, Object> news) {
        if (!searching) return;
        for (ProxyFinder.Proxy proxy : FINDER.hear(news, SystemClock.elapsedRealtime())) if (FINDER.wanted(proxy)) add(proxy);
        tell();
    }

    private void end(ProxyFinder.End how) {
        if (how == ProxyFinder.End.NO_LISTS) over(unreachable(t("proxies_no_lists")));
        else if (how == ProxyFinder.End.NO_SERVER) over(app.state().hide ? t("proxies_hidden") : t("proxies_no_lists"));
        else if (FINDER.found.isEmpty()) over(t("proxies_none"));
        else over(how == ProxyFinder.End.ALL ? t("proxies_end") : "");
    }

    private void over(String words) {
        searching = false;
        ended = words;
        answered();
        FINDER.sort();
        redrawHere();
    }

    private void stop() {
        forget();
        over("");
    }

    private void status() {
        LinearLayout row = p.bare(page, null);
        ((LinearLayout.LayoutParams) row.getLayoutParams()).topMargin = p.dp(18);
        row.addView(new Parts.Ring(p), new LinearLayout.LayoutParams(p.dp(58), p.dp(58)));
        LinearLayout words = new LinearLayout(app);
        words.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams wide = Ui.share();
        wide.setMarginStart(p.dp(12));
        wide.setMarginEnd(p.dp(8));
        row.addView(words, wide);
        working = p.words(words, "", 19, 600, ui.text());
        working.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        progress = p.words(words, "", 16, 400, ui.muted());
        progress.setPadding(0, p.dp(4), 0, 0);
        p.square(row, "close", t("proxies_stop"), 48, this::stop);
        tell();
    }

    private void tell() {
        if (working == null) return;
        boolean reading = FINDER.addresses == 0;
        Ui.put(working, reading && FINDER.found.isEmpty() ? t("proxies_reading") : t("proxies_working", ProxyFinder.working(FINDER.shown())));
        Ui.put(progress, reading ? "" : t("proxies_checked", FINDER.checked, FINDER.addresses));
        progress.setVisibility(reading ? View.GONE : View.VISIBLE);
    }

    // ---- What was found ----

    private void results() {
        List<ProxyFinder.Proxy> shown = FINDER.shown();
        if (!searching && !FINDER.found.isEmpty()) {
            long minutes = (SystemClock.elapsedRealtime() - FINDER.at) / 60_000;
            if (!shown.isEmpty()) p.section(page, t("proxies_working", ProxyFinder.working(shown)));
            else {
                p.lead(page, t("proxies_other", ProxyFinder.working(FINDER.found)), true).setPadding(p.dp(10), p.dp(18), p.dp(10), 0);
                p.quiet(page, t("proxies_show"), () -> {
                    FINDER.country = null;
                    FINDER.kind = "";
                    chosen();
                });
            }
            if (minutes >= 5 && !shown.isEmpty()) p.note(page, t("proxies_old", minutes));
        }
        list = p.column(page);
        for (ProxyFinder.Proxy proxy : shown) add(proxy);
        if (!searching && shown.size() > 1) p.second(page, t("proxies_all"), () -> copy(FINDER.text()));
    }

    private void add(ProxyFinder.Proxy proxy) {
        LinearLayout place = p.column(list);
        places.put(proxy, place);
        fill(proxy);
    }

    /** One proxy, and below it what can be done with it. */
    private void fill(ProxyFinder.Proxy proxy) {
        LinearLayout place = places.get(proxy);
        if (place == null) return;
        place.removeAllViews();
        LinearLayout row = p.bare(place, () -> {
            ProxyFinder.Proxy before = opened;
            opened = before == proxy ? null : proxy;
            if (before != null) fill(before);
            if (before != proxy) fill(proxy);
        });
        p.flag(row, proxy.country, p.narrow() ? 40 : 44);
        boolean works = !proxy.silent && asked != proxy;
        p.text(row, proxy.place(), works ? Lang.quoted(proxy.address) : t(asked == proxy ? "proxies_checking" : "proxies_silent"));
        LinearLayout side = new LinearLayout(app);
        side.setOrientation(LinearLayout.VERTICAL);
        row.addView(side, new LinearLayout.LayoutParams(-2, -2));
        if (works) p.words(side, proxy.pace(), 17, 600, proxy.ms < 1000 ? ui.good() : ui.muted()).setGravity(Gravity.END);
        TextView type = p.words(side, proxy.type(), 14, 500, ui.muted());
        type.setGravity(Gravity.END);
        type.setPadding(0, p.dp(works ? 4 : 0), 0, 0);
        if (opened == proxy) actions(place, proxy);
    }

    private void actions(LinearLayout place, ProxyFinder.Proxy proxy) {
        LinearLayout box = p.group(place);
        if (proxy.exit != null && !proxy.silent) p.note(box, t("proxies_exit", Lang.quoted(proxy.exit))).setPadding(p.dp(18), p.dp(10), p.dp(18), p.dp(6));
        p.row(box, "power", Parts.GREEN, t("proxies_connect"), () -> connect(proxy));
        p.row(box, "copy", Parts.AZURE, t("proxies_copy"), () -> copy(proxy.address));
        p.row(box, "link", Parts.BLUE, t("proxies_link"), () -> copy(proxy.url()));
        p.row(box, "share", Parts.PURPLE, t("share"), () -> app.shareText(proxy.url()));
        p.row(box, "check", Parts.AMBER, t("again"), () -> check(proxy));
    }

    /** Not MainActivity.copy(): its message is at the top of the page, far from the finger. */
    private void copy(String text) {
        ((ClipboardManager) app.getSystemService(Context.CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText("Workbench VPN", text));
        app.notice(text.indexOf('\n') < 0 ? t("copied") : Lang.join(t("copied"), t("risk_copied"))); // a whole list goes to another app
    }

    private void check(ProxyFinder.Proxy proxy) { agreed(t("check"), false, () -> asked(proxy)); }

    private void asked(ProxyFinder.Proxy proxy) {
        OpenNodes.Node carrier = carrier();
        if (exposed(carrier)) return;
        stopAsking();
        asked = proxy;
        fill(proxy);
        app.keepAwake();
        again = Look.proxies(app, ProxyFinder.again(proxy, carrier != null), app.state(), carrier, news -> { }, new Look.Answer<Map<String, Object>>() {
            @Override public void done(Map<String, Object> answer) {
                proxy.read(answer.get("proxy") == null ? null : Json.object(answer.get("proxy")));
                stopAsking();
            }
            @Override public void failed(String code) {
                stopAsking();
                app.notice(Problem.text(code)); // the phone has no network, which says nothing about the proxy
            }
        });
    }

    private void stopAsking() {
        if (again != null) again.cancel();
        again = null;
        ProxyFinder.Proxy last = asked;
        asked = null;
        if (last != null) fill(last);
        app.keepAwake();
    }

    /** The same way as for a proxy of a seller: its own page checks it whole before anything is saved. */
    private void connect(ProxyFinder.Proxy proxy) {
        searching = false;
        AddScreen.given = AddScreen.direct = AddScreen.alone = true;
        app.take(proxy.named(), true);
    }

    @Override public boolean working() { return again != null || super.working(); }

    @Override public void leave() {
        AddScreen.given = AddScreen.direct = AddScreen.alone = false;
        if (searching) FINDER.sort();
        searching = false;
        stopAsking();
        super.leave();
    }
}
