// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import android.content.Context;
import android.content.SharedPreferences;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.Set;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Lang;

/** The countries of Away on this phone. An empty list is the default, and then nothing here changes or costs anything. */
public final class AwayStore {
    private static final String NAME = "away";
    private static final class Cache {
        final String raw;
        final Set<String> codes;
        Cache(String raw, Set<String> codes) {
            this.raw = raw;
            this.codes = codes;
        }
    }
    private static volatile Cache cache = new Cache("", Collections.emptySet());

    private AwayStore() { }

    private static SharedPreferences memory(Context context) { return context.getSharedPreferences("screen", Context.MODE_PRIVATE); }

    /** In the order of the choice. Any thread. */
    public static Set<String> of(Context context) {
        String saved = memory(context).getString(NAME, "");
        Cache now = cache;
        if (!saved.equals(now.raw)) {
            now = new Cache(saved, saved.isEmpty() ? Collections.emptySet() : Collections.unmodifiableSet(Away.read(saved)));
            cache = now;
        }
        return now.codes;
    }

    public static boolean closed(Context context, String country) { return Away.closed(of(context), country); }

    /** Without the servers that are known to stand in one of them. Any thread. */
    static OpenNodes left(Context context, OpenNodes list) { return Away.without(list, of(context), node -> Known.place(context, node)); }

    /** Keys of saved servers that a session may not even try by itself. The one that the person has picked stays, see AutoRun.pinnedByHand(). */
    public static Set<String> refused(Context context, OpenNodes state) {
        Set<String> away = of(context);
        if (away.isEmpty() || state.mode != OpenNodes.Mode.AUTO) return Collections.emptySet();
        Set<String> keys = new HashSet<>();
        for (OpenNodes.Node node : state.nodes) if (Away.closed(away, Known.place(context, node))) keys.add(node.key);
        return keys;
    }

    static void keep(Context context, Set<String> codes) {
        String next = Away.save(codes);
        SharedPreferences.Editor edit = memory(context).edit();
        (next.isEmpty() ? edit.remove(NAME) : edit.putString(NAME, next)).apply();
    }

    /** After a move from another phone. The caller waits for the file. */
    public static void moved(Context context, Set<String> codes) {
        String next = Away.save(codes);
        SharedPreferences.Editor edit = memory(context).edit();
        (next.isEmpty() ? edit.remove(NAME) : edit.putString(NAME, next)).commit();
    }

    /** A switch on the page, which calls AutoRun.awayChanged() when it is left: the chosen country gives way then. */
    public static void set(MainActivity app, String country, boolean away) {
        Set<String> next = new LinkedHashSet<>(of(app));
        if (!(away ? next.add(country) : next.remove(country))) return;
        keep(app, next);
    }

    /** Before the person picks a country that is left out: a question, because one tap in a long list must not undo a decision. */
    public static void ask(MainActivity app, String country, Runnable then) {
        if (!closed(app, country)) {
            then.run();
            return;
        }
        app.confirm(Lang.t("daily_away_ask", Countries.name(country)), Lang.t("daily_away_allow"), () -> {
            keep(app, Away.chosen(of(app), country));
            then.run();
        });
    }

    /** The rows of the page Countries change with this. */
    public static String version(Context context) { return memory(context).getString(NAME, ""); }
}
