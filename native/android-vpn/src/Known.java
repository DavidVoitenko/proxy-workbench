// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import java.io.IOException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

/**
 * What this phone knows about servers of other people between two searches: the last public list, and for every server
 * the country that sites have seen through it. The list is sealed like the person's own servers. The countries stand
 * beside a part of a hash, so they name neither a server nor an address.
 */
final class Known {
    private static final int PLACES = 300, OF_COUNTRY = 6;
    private static final long DAY_MS = 86_400_000, TEST_MS = 40_000, TEST_AGAIN_MS = 30 * 60_000;
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    // On the main thread.
    private static boolean loading;
    private static long tested, next;
    private static volatile Look.Download download;
    private static CoreSession test;
    private static Object turn; // of the test that is being prepared
    // The list and the reserve, or null before they are read. Read on any thread.
    private static volatile OpenNodes list, reserve;
    private static volatile Seeds seeds; // from the package of the app
    private static final Map<String, Long> taken = new ConcurrentHashMap<>(); // lists of this hour by their id
    private static final long HOUR_MS = 60 * 60_000L;
    private static final int WORKED = 40; // servers that have carried a connection
    private static final Map<String, String> named = new ConcurrentHashMap<>(); // names of servers, which take long to read
    private static final Map<String, Integer> speeds = new ConcurrentHashMap<>(); // ms of a test in this process
    private static final int TESTED = 4000, USED = 1000; // servers of strangers that have heard from this phone, in a file of their own
    private static final Object MET = new Object();

    private Known() { }

    private static SharedPreferences memory(Context context) { return context.getSharedPreferences("servers", Context.MODE_PRIVATE); }

    private static String brief(String key) { return key.substring(0, 16); }

    // ---- The list ----

    /** Reads both files. Not on the main thread. */
    static synchronized OpenNodes load(Context context) {
        reserve = ReserveKeeper.load(context).list;
        if (list == null) list = OpenStore.list(context);
        if (seeds == null) try { seeds = Seeds.read(ReserveKeeper.asset(context, Seeds.FILE)); }
        catch (IOException | RuntimeException none) { seeds = Seeds.NONE; }
        for (OpenNodes.Node node : strangers()) place(context, node); // the main thread finds the names read
        return list;
    }

    static boolean loaded() { return list != null; }

    /** The last list, and behind it the servers that came with the app. Not on the main thread. */
    static OpenNodes all(Context context) { return merge(load(context), seeds.open()); }

    static Seeds seeds(Context context) {
        load(context);
        return seeds;
    }

    /** In the order to test them here and now. */
    static OpenNodes ordered(Context context, OpenNodes nodes, Queue.Sight sight) {
        return OpenNodes.strangers(Queue.order(nodes.nodes, worked(context)::contains, sight));
    }

    /** Keys of servers that have carried a connection on this phone, as parts of hashes. */
    private static Worked worked(Context context) { return new Worked(memory(context).getString("worked", "")); }

    /** Looks like a set of whole keys. */
    private static final class Worked {
        private final List<String> keys;
        Worked(String saved) { keys = new ArrayList<>(java.util.Arrays.asList(saved.split(" "))); }
        boolean contains(String key) { return keys.contains(brief(key)); }
    }

    /** This server has opened pages. From now on it is asked before the unknown ones. */
    static void worked(Context context, String key) {
        List<String> keys = worked(context).keys;
        keys.remove(brief(key));
        keys.remove("");
        keys.add(0, brief(key));
        memory(context).edit().putString("worked", String.join(" ", keys.subList(0, Math.min(WORKED, keys.size())))).apply();
        note(context, "used", java.util.Collections.singletonList(key), USED);
    }

    /** What load() has found, for the main thread. */
    static List<OpenNodes.Node> strangers() {
        List<OpenNodes.Node> all = new ArrayList<>();
        if (list != null) all.addAll(list.nodes);
        if (seeds != null) all.addAll(seeds.open().nodes);
        if (reserve != null) all.addAll(reserve.nodes);
        return all;
    }

    /** Whether the list was downloaded within this time. */
    static boolean fresh(Context context, long ms) {
        long age = System.currentTimeMillis() - memory(context).getLong("at", 0);
        return age >= 0 && age < ms && memory(context).getInt("count", 0) > 0;
    }

    /** Whether some list has not been downloaded in this hour. */
    static boolean more(Context context, boolean limited) {
        try { return !left(context, limited).isEmpty(); }
        catch (IOException | RuntimeException broken) { return false; }
    }

    private static List<PublicLists.Source> left(Context context, boolean limited) throws IOException {
        List<PublicLists.Source> rest = new ArrayList<>();
        long now = SystemClock.elapsedRealtime();
        for (PublicLists.Source source : PublicLists.suited(PublicLists.read(ReserveKeeper.asset(context, "public_sources.json")), Look.region(context), limited)) {
            Long at = taken.get(source.id);
            if (at == null || now - at > HOUR_MS) rest.add(source);
        }
        return rest;
    }

    /**
     * Downloads several lists that are made for this country and network and were not read in this hour, until there are
     * servers of more than one kind. Not on the main thread. Returns what has come, or nothing, and then the old list stays,
     * whose servers may still work.
     */
    static OpenNodes renew(Context context, boolean limited, Look.Download task, java.util.function.BooleanSupplier wanted) {
        OpenNodes before = load(context);
        Queue.Stock stock = new Queue.Stock();
        try {
            PublicLists.load(left(context, limited), true, task, (source, nodes) -> {
                if (!wanted.getAsBoolean()) return false;
                taken.put(source.id, SystemClock.elapsedRealtime());
                stock.add(nodes);
                return !stock.enough();
            });
        } catch (IOException | RuntimeException unavailable) { /* what has come, or the old list, may still work */ }
        if (stock.nodes.isEmpty() || !wanted.getAsBoolean()) return OpenNodes.EMPTY;
        // What has worked stays, or a long list would push it out.
        Worked worked = worked(context);
        OpenNodes fresh = OpenNodes.strangers(Queue.order(stock.nodes, key -> false, Queue.Sight.NOTHING));
        List<OpenNodes.Node> all = new ArrayList<>();
        for (OpenNodes.Node node : before.nodes) if (worked.contains(node.key)) all.add(node);
        all.addAll(fresh.nodes);
        all.addAll(before.nodes);
        keep(context, OpenNodes.strangers(all));
        return fresh;
    }

    /**
     * After the first connection through a server that came with the app, or that is old: a fresh list through that very
     * server, because the usual way to the lists may be closed. Called often on the main thread.
     */
    static void consider(Context context, OpenNodes state) {
        long now = SystemClock.elapsedRealtime();
        if (now < next || loading || test != null || download != null || !state.strangers.contains(String.valueOf(state.picked))
            || !AutoRun.strangers(context) || AutoRun.view().running() || AutoRun.limited(context) || fresh(context, ReserveKeeper.metered(context) ? 3 * DAY_MS : DAY_MS)) return;
        next = now + HOUR_MS / 4;
        Context app = context.getApplicationContext();
        Look.Download task = download = new Look.Download(app, state, 60_000, null).through(state.nodes.get(state.index()), true);
        new Thread(() -> {
            renew(app, false, task, () -> download == task && AutoRun.strangers(app));
            MAIN.post(() -> { if (download == task) download = null; });
        }, "public-lists").start();
    }

    private static synchronized void keep(Context context, OpenNodes found) {
        for (OpenNodes.Node node : found.nodes) place(context, node);
        list = found;
        try { OpenStore.list(context, found); }
        catch (Exception full) { return; } // it still serves this process
        memory(context).edit().putLong("at", System.currentTimeMillis()).putInt("count", found.nodes.size()).apply();
    }

    /** The first ones stay in front, and there is no more than one list may have. */
    static OpenNodes merge(OpenNodes first, OpenNodes second) {
        if (first.nodes.isEmpty() || second.nodes.isEmpty()) return first.nodes.isEmpty() ? second : first;
        return first.add(OpenNodes.parse(second.export()).ofStrangers());
    }

    /** "Delete all keys" leaves nothing behind. Called by OpenStore, so it must not wait for a thread that waits for the files. */
    static void cleared(Context context) {
        list = reserve = null;
        speeds.clear();
        taken.clear();
        memory(context).edit().clear().apply();
        met(context).edit().clear().apply();
    }

    // ---- For the page Countries, on the main thread ----

    static boolean loading() { return loading; }

    private static void tell() { if (TunnelService.changed != null) TunnelService.changed.run(); }

    /** A search needs the network for itself, and the consent may be withdrawn. */
    static void stop() {
        loading = false;
        if (download != null) download.cancel();
        if (test != null) test.cancel();
        download = null;
        test = null;
        turn = null;
    }

    /** Reads what is here, downloads a list when there is none of today, and then measures some servers of every country. */
    static void open(MainActivity app) {
        if (loading || test != null) return;
        loading = true;
        Context context = app.getApplicationContext();
        Look.Download task = download = new Look.Download(context, app.state(), 20_000, null);
        new Thread(() -> {
            load(context);
            MAIN.post(() -> {
                if (download != task) return;
                if (!AutoRun.strangers(context) || AutoRun.view().running() || fresh(context, DAY_MS)) {
                    ready(context, app.state());
                    return;
                }
                tell(); // the old list until the new one comes
                new Thread(() -> {
                    renew(context, AutoRun.limited(context), task, () -> download == task && AutoRun.strangers(context));
                    MAIN.post(() -> { if (download == task) ready(context, app.state()); });
                }, "public-lists").start();
            });
        }, "public-lists").start();
    }

    private static void ready(Context context, OpenNodes saved) {
        stop();
        tell();
        // Hundreds of short connections are too much for a data limit, and a new test says the same.
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        Network network = networks.getActiveNetwork();
        long now = SystemClock.elapsedRealtime();
        if (Shield.doubled(context) || AutoRun.view().running() || tested != 0 && now - tested < TEST_AGAIN_MS || !CoreSession.current(networks, network, false)
            || !networks.getNetworkCapabilities(network).hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED)) return;
        tested = now;
        Object mine = turn = new Object();
        boolean others = AutoRun.strangers(context);
        new Thread(() -> {
            OpenNodes some = sample(context, saved, others);
            MAIN.post(() -> { if (turn == mine && !some.nodes.isEmpty()) test(context, network, some); });
        }, "test-countries").start();
    }

    private static void test(Context context, Network network, OpenNodes some) {
        long now = SystemClock.elapsedRealtime();
        long[] told = {now};
        CoreSession run = test = new CoreSession(context, some, null, network, now + TEST_MS, report -> {
            for (Map.Entry<Integer, Integer> row : report.delays.entrySet())
                if (row.getKey() < some.nodes.size()) measured(some.nodes.get(row.getKey()).key, row.getValue());
            if (SystemClock.elapsedRealtime() - told[0] < 1_000) return;
            told[0] = SystemClock.elapsedRealtime();
            tell();
        }, null, result -> {
            test = null;
            tell();
        });
        new Thread(run, "test-countries").start();
    }

    /** A few servers of every country, those of the person first. */
    private static OpenNodes sample(Context context, OpenNodes saved, boolean others) {
        OpenNodes all = others && list != null ? merge(merge(saved, list), seeds.open()) : saved;
        Map<String, Integer> count = new HashMap<>();
        return all.only(node -> {
            if (!others && saved.strangers.contains(node.key)) return false;
            String place = place(context, node);
            return place != null && count.merge(place, 1, Integer::sum) <= OF_COUNTRY;
        });
    }

    // ---- What was learned about the servers ----

    /** The country that sites see through this server, or what its name says about it. Null when nobody knows. */
    static String place(Context context, OpenNodes.Node node) {
        String seen = memory(context).getString(brief(node.key), null);
        if (seen != null) return seen;
        String key = Lang.t("language_code") + node.name;
        String code = named.get(key);
        if (code == null) named.put(key, code = String.valueOf(Flag.code(node.name)));
        return code.equals("null") ? null : code;
    }

    static void seen(Context context, String key, String country) {
        SharedPreferences memory = memory(context);
        if (country == null || country.equals(memory.getString(brief(key), null))) return;
        SharedPreferences.Editor edit = memory.edit();
        if (memory.getAll().size() > PLACES) for (String old : memory.getAll().keySet()) if (old.length() == 16) edit.remove(old);
        edit.putString(brief(key), country).apply();
    }

    static void measured(String key, int ms) { speeds.put(key, ms); }

    private static SharedPreferences met(Context context) { return context.getSharedPreferences("met", Context.MODE_PRIVATE); }

    private static void note(Context context, String name, List<String> keys, int most) {
        if (keys.isEmpty()) return;
        synchronized (MET) { met(context).edit().putString(name, Pairs.remember(met(context).getString(name, ""), keys, most)).apply(); }
    }

    /** These servers of strangers hear from this phone now, also those whose answer nobody waits for. */
    static void contacted(Context context, List<String> keys) { note(context, "tested", keys, TESTED); }

    /** What a server of a stranger has learned about this phone, also before the last restart: see Pairs.quest. */
    static java.util.function.Function<OpenNodes.Node, Pairs.Met> met(Context context, OpenNodes saved) {
        Worked worked = worked(context);
        Set<String> used = Pairs.signs(met(context).getString("used", "")), tested = Pairs.signs(met(context).getString("tested", ""));
        return node -> worked.contains(node.key) || used.contains(Pairs.sign(node.key)) || node.key.equals(saved.picked) ? Pairs.Met.USED
            : tested.contains(Pairs.sign(node.key)) ? Pairs.Met.TESTED : Pairs.Met.NEVER;
    }

    /** Of the last test in this process, or 0. */
    static int speed(String key) { return Math.max(0, speeds.getOrDefault(key, 0)); }

    /** One row for every server that may be used now. */
    static List<Countries.Server> servers(Context context, OpenNodes saved, boolean others) {
        Map<String, Countries.Server> rows = new LinkedHashMap<>();
        Set<String> own = new HashSet<>();
        for (OpenNodes.Node node : saved.nodes) if (!saved.strangers.contains(node.key)) own.add(node.key);
        List<OpenNodes.Node> all = new ArrayList<>(saved.nodes);
        if (others) all.addAll(strangers());
        for (OpenNodes.Node node : all)
            if ((others || own.contains(node.key)) && !rows.containsKey(node.key))
                rows.put(node.key, new Countries.Server(place(context, node), own.contains(node.key), speed(node.key)));
        return new ArrayList<>(rows.values());
    }
}
