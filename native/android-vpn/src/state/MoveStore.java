// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import android.content.Context;
import android.content.SharedPreferences;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Set;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.PassingStore;
import org.proxyworkbench.vpn.QuickStore;
import org.proxyworkbench.vpn.RotateStore;
import org.proxyworkbench.vpn.check.Safety;
import org.proxyworkbench.vpn.check.ServiceDesk;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.AwayStore;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.search.Finds;
import org.proxyworkbench.vpn.search.Known;
import org.proxyworkbench.vpn.search.Pairs;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.search.Tor;
import org.proxyworkbench.vpn.search.Warp;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.OpenStore;
import org.proxyworkbench.vpn.ui.Theme;

/**
 * Android storage bridge for PhoneMove. Reads and writes only user choices, own servers, starred and banned servers.
 * Never touches public lists, reports, Cloudflare registration or device state, and never connects by itself.
 */
public final class MoveStore {
    private MoveStore() { }

    public static final class Applied {
        public final OpenStore store;
        public final boolean lookChanged;

        Applied(OpenStore store, boolean lookChanged) {
            this.store = store;
            this.lookChanged = lookChanged;
        }
    }

    /** Captures the current phone snapshot. Call on a background thread. */
    public static PhoneMove.Snapshot capture(MainActivity app) {
        OpenNodes state = app.state();
        List<OpenNodes.Node> own = new ArrayList<>();
        for (OpenNodes.Node node : state.nodes) {
            if (!state.strangers.contains(node.key) && !Pairs.pair(node)) own.add(node);
        }
        Set<String> manual = PhoneMove.manualKeysFromNodesJson(state.save());
        List<PhoneMove.Star> stars = PhoneMove.starsFromFindsJson(OpenStore.found(app).save());
        List<String> bans = Known.bannedIds(app);

        SharedPreferences screen = app.getSharedPreferences("screen", Context.MODE_PRIVATE);
        SharedPreferences guard = app.getSharedPreferences("guard", Context.MODE_PRIVATE);

        String country = AutoRun.country(app);
        String order = screen.getString("countries", Countries.Order.SPEED.name());
        boolean strangersSet = screen.contains("strangers");
        boolean strangers = screen.getBoolean("strangers", false);
        String level = guard.getString("level", Shield.Level.ONE.name());
        String first = guard.getString("first", null);
        boolean ownLater = guard.getBoolean("own_later", true);
        boolean askOwn = Safety.asking(app);
        boolean checkedOnly = Safety.checkedOnly(app);

        List<String> services = splitCsv(screen.getString("services", ""));
        List<String> must = splitCsv(screen.getString("must", ""));
        int rotate = RotateStore.minutes(app);
        boolean recentHidden = QuickStore.recentHidden(app);
        boolean torOn = Tor.on(app);
        String torBridges = Tor.here(app) ? Tor.bridges(app) : "";
        String language = Locales.chosen(app);
        String theme = Theme.chosen(app);

        return new PhoneMove.Snapshot(
            own, manual, state.subscription, stars, bans,
            country, order, strangers, strangersSet,
            level, first, ownLater, askOwn, checkedOnly,
            state.everything, state.hide, state.quic, state.ads,
            state.sites, state.direct,
            state.only, state.outside, state.inside,
            services, must, rotate, recentHidden,
            torOn, torBridges, language, theme, PassingStore.answers(app, state), AwayStore.of(app));
    }

    /**
     * Applies a validated snapshot according to mode. Call on a background thread while the app is idle.
     * Never starts a connection or grants Cloudflare terms consent.
     */
    public static Applied apply(MainActivity app, PhoneMove.Snapshot incoming, PhoneMove.Mode mode) throws Exception {
        if (!app.idle()) throw new OpenNodes.Failure("vpn_is_on");
        OpenStore reviewed = app.store;
        if (reviewed == null) throw new OpenNodes.Failure("not_saved");

        String oldLang = Locales.chosen(app);
        String oldTheme = Theme.chosen(app);
        boolean warpAccepted = Warp.accepted(app);

        PhoneMove.Snapshot merged = PhoneMove.merge(capture(app), incoming, mode, warpAccepted);
        OpenNodes nextNodes = PhoneMove.applyToNodes(reviewed.state, merged, mode);
        OpenStore saved = OpenStore.save(app, reviewed, nextNodes);

        Finds nextFinds = PhoneMove.applyToFinds(OpenStore.found(app).save(), merged, mode);
        Known.applyMove(app, nextFinds, merged.bans);

        SharedPreferences.Editor screen = app.getSharedPreferences("screen", Context.MODE_PRIVATE).edit();
        screen.putBoolean("welcome", true);
        if (merged.country == null) screen.remove("country");
        else screen.putString("country", merged.country);
        screen.putString("countries", merged.countriesOrder);
        if (merged.strangersSet) screen.putBoolean("strangers", merged.strangers);
        else screen.remove("strangers");
        if (merged.services.isEmpty()) screen.remove("services");
        else screen.putString("services", String.join(",", merged.services));
        if (merged.mustOpen.isEmpty()) screen.remove("must");
        else screen.putString("must", String.join(",", merged.mustOpen));
        screen.commit();

        SharedPreferences.Editor guard = app.getSharedPreferences("guard", Context.MODE_PRIVATE).edit();
        guard.putString("level", merged.shieldLevel);
        if (merged.shieldFirst == null) guard.remove("first");
        else guard.putString("first", merged.shieldFirst);
        guard.putBoolean("own_later", merged.shieldOwnLater);
        guard.commit();
        AwayStore.moved(app, new java.util.LinkedHashSet<>(merged.away));
        PassingStore.answers(app, saved.state, merged.passing); // after the level, to which an exception belongs

        SharedPreferences.Editor safety = app.getSharedPreferences("safety", Context.MODE_PRIVATE).edit();
        safety.putBoolean("ask_own", merged.askOwn);
        safety.putBoolean("checked_only", merged.checkedOnly);
        safety.commit();

        RotateStore.minutes(app, merged.rotateMinutes);

        SharedPreferences.Editor quick = app.getSharedPreferences("quick", Context.MODE_PRIVATE).edit();
        quick.putBoolean("recentHidden", merged.recentHidden);
        if (merged.recentHidden) quick.remove("recent");
        quick.commit();

        if (Tor.here(app)) {
            Tor.on(app, merged.torOn);
            Tor.bridges(app, merged.torBridges);
        }

        boolean langChanged = oldLang == null ? merged.language != null : !oldLang.equals(merged.language);
        boolean themeChanged = !oldTheme.equals(merged.theme);
        if (langChanged) {
            app.getSharedPreferences("screen", Context.MODE_PRIVATE).edit().putString("language", merged.language).commit();
            Locales.choose(app, merged.language);
        }
        if (themeChanged) {
            app.getSharedPreferences("screen", Context.MODE_PRIVATE).edit().putString("theme", merged.theme).commit();
            Theme.choose(app, merged.theme);
        }
        ServiceDesk.stop();
        return new Applied(saved, langChanged || themeChanged);
    }

    private static List<String> splitCsv(String raw) {
        if (raw == null || raw.isEmpty()) return Collections.emptyList();
        List<String> out = new ArrayList<>();
        for (String item : Arrays.asList(raw.split(","))) if (!item.isEmpty()) out.add(item);
        return out;
    }
}
