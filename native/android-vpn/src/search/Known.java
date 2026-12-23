// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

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
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.OpenStore;
import org.proxyworkbench.vpn.session.CoreSession;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.state.Lang;

/**
 * What this phone knows about servers of other people between two searches: the last public list, and for every server
 * the country that sites have seen through it. The list is sealed like the person's own servers. The countries stand
 * beside a part of a hash, so they name neither a server nor an address.
 */
public final class Known {
    private static final int PLACES = 800, OF_COUNTRY = 3, SAMPLE = 240;
    static final int PORTION = 200; // servers of one search in one country. The next search takes the next ones
    static final int FEW_COUNTRY = 20; // load servers/XX.txt when fewer servers are known for a chosen country
    private static final long DAY_MS = 86_400_000, TEST_MS = 40_000, TEST_AGAIN_MS = 30 * 60_000;
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    // On the main thread.
    private static boolean loading;
    private static long tested, next;
    private static int vain;    // downloads through the server in a row that have brought nothing
    private static volatile Look.Download download;
    private static volatile long cachedSeed;
    private static CoreSession test;
    private static Object turn; // of the test that is being prepared
    // The list and the reserve, or null before they are read. Read on any thread.
    private static volatile OpenNodes list, reserve;
    private static volatile Seeds seeds; // from the package of the app
    private static volatile Atlas atlas; // numbers of every country in all lists. The servers stay in the file
    private static volatile Finds finds; // servers that have shown their country
    private static Finds stored; // as the file has them. Only on the thread of FILES
    private static final Map<String, Long> taken = new ConcurrentHashMap<>(); // lists of this hour by their id
    private static final Map<String, List<OpenNodes.Node>> countryCache = new ConcurrentHashMap<>(); // from servers/XX.txt
    private static final long HOUR_MS = 60 * 60_000L;
    private static final int WORKED = 40; // servers that have carried a connection
    private static final Map<String, String> named = new ConcurrentHashMap<>(); // names of servers, which take long to read
    private static final Map<String, Integer> speeds = new ConcurrentHashMap<>(); // ms of a test in this process
    private static final int TESTED = 4000, USED = 1000; // servers of strangers that have heard from this phone, in a file of their own
    private static final Object MET = new Object();

    private Known() { }

    private static SharedPreferences memory(Context context) { return context.getSharedPreferences("servers", Context.MODE_PRIVATE); }

    private static SharedPreferences httpCache(Context context) { return context.getSharedPreferences("lists_http", Context.MODE_PRIVATE); }

    /** A random 53-bit seed made once on this device and kept locally. Never sent anywhere. */
    public static long seed(Context context) {
        long current = cachedSeed;
        if (current != 0L) return current;
        SharedPreferences prefs = memory(context);
        long saved = prefs.getLong("spread_seed", 0L);
        if (saved == 0L) {
            saved = Spread.newSeed();
            prefs.edit().putLong("spread_seed", saved).apply();
        }
        cachedSeed = saved;
        return saved;
    }

    private static String brief(String key) { return key.substring(0, 16); }

    // ---- The list ----

    /** Reads both files. Not on the main thread. */
    static synchronized OpenNodes load(Context context) {
        reserve = ReserveKeeper.load(context).list;
        if (list == null) list = OpenStore.list(context);
        if (seeds == null) try { seeds = Seeds.read(ReserveKeeper.asset(context, Seeds.FILE)); }
        catch (IOException | RuntimeException none) { seeds = Seeds.NONE; }
        if (finds == null) finds = OpenStore.found(context);
        if (atlas == null) atlas = OpenStore.atlas(context);
        for (OpenNodes.Node node : strangers()) place(context, node); // the main thread finds the names read
        return list;
    }

    static boolean loaded() { return list != null; }

    /** The last list, and behind it the servers that came with the app. Not on the main thread. */
    static OpenNodes all(Context context) {
        OpenNodes saved = load(context);
        List<OpenNodes.Node> proven = new ArrayList<>();
        for (Finds.Found row : finds.rows) proven.add(row.node);
        return merge(merge(OpenNodes.strangers(proven), saved), seeds.open());
    }

    static Seeds seeds(Context context) {
        load(context);
        return seeds;
    }

    /** In the order to test them here and now. Stars stay strictly first in exact order. */
    static OpenNodes ordered(Context context, OpenNodes nodes, Queue.Sight sight, Queue.Kind passes) {
        Finds found = finds();
        Worked worked = worked(context);
        List<OpenNodes.Node> allowed = welcome(context, nodes.nodes);
        List<OpenNodes.Node> stars = new ArrayList<>(), rest = new ArrayList<>();
        for (OpenNodes.Node node : allowed) {
            Finds.Found row = found.of(node.key);
            if (row != null && row.star) stars.add(node);
            else rest.add(node);
        }
        List<OpenNodes.Node> ordered = new ArrayList<>(stars);
        ordered.addAll(Queue.order(rest, worked::contains, sight, passes, seed(context)));
        return OpenNodes.strangers(ordered);
    }

    // ---- The servers of one country ----

    /** On any thread. Empty until load() has read the file. */
    public static Finds finds() {
        Finds now = finds; // cleared() may take it away in between
        return now == null ? Finds.EMPTY : now;
    }

    /** Through this server sites have just seen this country. */
    static void found(Context context, OpenNodes.Node node, String country, int ms) {
        found(context, node, country, ms, true);
    }

    static void found(Context context, OpenNodes.Node node, String country, int ms, boolean recordSeen) {
        if (!Flag.country(country)) return;
        measured(node.key, ms);
        if (recordSeen) seen(context, node.key, country);
        change(context, old -> old.add(node, country, ms, System.currentTimeMillis()));
    }

    public static void star(Context context, String key, boolean on) { change(context, old -> old.star(key, on)); }

    // ---- Servers that the person never wants again. Like the countries they stand here as a part of a hash ----

    private static final String BANNED = "banned";
    private static final int MOST_BANNED = 500;

    public static void ban(Context context, String key) {
        List<String> all = banned(context);
        all.remove(brief(key));
        all.add(0, brief(key));
        memory(context).edit().putString(BANNED, String.join(" ", all.subList(0, Math.min(MOST_BANNED, all.size())))).apply();
        change(context, old -> old.without(key));
    }

    public static int bans(Context context) { return banned(context).size(); }

    /** All of them may serve again. */
    public static void pardon(Context context) { memory(context).edit().remove(BANNED).apply(); }

    private static List<String> banned(Context context) {
        String saved = memory(context).getString(BANNED, "");
        return saved.isEmpty() ? new ArrayList<>() : new ArrayList<>(java.util.Arrays.asList(saved.split(" ")));
    }

    /** Without the banned ones. Only servers of strangers can be banned, the person's own ones have a switch. */
    private static List<OpenNodes.Node> welcome(Context context, List<OpenNodes.Node> list) {
        Set<String> banned = new HashSet<>(banned(context));
        if (banned.isEmpty()) return list;
        List<OpenNodes.Node> result = new ArrayList<>(list);
        result.removeIf(node -> banned.contains(brief(node.key)));
        return result;
    }

    static OpenNodes welcome(Context context, OpenNodes nodes) {
        if (nodes.strangers.isEmpty()) return nodes;
        Set<String> banned = new HashSet<>(banned(context));
        return banned.isEmpty() ? nodes : nodes.only(node -> !nodes.strangers.contains(node.key) || !banned.contains(brief(node.key)));
    }

    /** Servers that were silent while others have answered. */
    static void silent(Context context, java.util.Collection<String> keys) { change(context, old -> old.silent(keys)); }

    private static final java.util.concurrent.ExecutorService FILES = java.util.concurrent.Executors.newSingleThreadExecutor(work -> new Thread(work, "found-servers"));

    private static void change(Context context, java.util.function.UnaryOperator<Finds> step) {
        Context app = context.getApplicationContext();
        if (finds != null) synchronized (FILES) { finds = step.apply(finds); }
        else FILES.execute(() -> { // the file was not read yet
            load(app);
            synchronized (FILES) { if (finds != null) finds = step.apply(finds); }
        });
        FILES.execute(() -> {
            Finds now = finds;
            if (now == null || now == stored) return; // the last write had it already: a check finds dozens at once
            try {
                OpenStore.save(app, now);
                stored = now;
            }
            catch (Exception full) { /* it still serves this process */ }
        });
    }

    /** When all lists were read, or 0. */
    public static long read() { return atlas == null ? 0 : atlas.at; }

    /** Whether the lists are too old to begin a search in one country with them. Mobile data is not spent every day. */
    static boolean old(Context context) {
        long age = System.currentTimeMillis() - load(context, atlas -> atlas.at);
        long jitter = Spread.jitter(seed(context), "atlas", Spread.JITTER_MS);
        return age < 0 || age > (ReserveKeeper.metered(context) ? 3 * DAY_MS : DAY_MS) + jitter;
    }

    private static <T> T load(Context context, java.util.function.Function<Atlas, T> then) {
        load(context);
        Atlas now = atlas;
        return then.apply(now == null ? Atlas.EMPTY : now);
    }

    /**
     * Servers of one country in the order to ask them: those that have shown it, then those whose titles claim it, then
     * those whose titles say nothing. Not the ones through which another country was seen, nor those that `skip` takes.
     * Only a check with CoreSession.places() tells where one really is. Not on the main thread. Nothing is downloaded: see gather().
     */
    static List<OpenNodes.Node> there(Context context, String country, int most, java.util.function.Predicate<OpenNodes.Node> skip, Queue.Sight sight) {
        return there(context, country, most, skip, sight, true, true);
    }

    /** The same for one step of a search. `named`: those that have shown the country or claim it. `others`: those that name none. */
    static List<OpenNodes.Node> there(Context context, String country, int most, java.util.function.Predicate<OpenNodes.Node> skip, Queue.Sight sight, boolean named, boolean rest) {
        List<OpenNodes.Node> result = named ? proven(context, country) : new ArrayList<>();
        result.removeIf(skip);
        Set<String> keys = new HashSet<>();
        for (OpenNodes.Node node : result) keys.add(node.key);
        SharedPreferences memory = memory(context);
        Set<String> banned = new HashSet<>(banned(context));
        java.util.function.Predicate<OpenNodes.Node> fits = node -> {
            String seen = memory.getString(brief(node.key), null);
            return (seen == null || seen.equals(country)) && !banned.contains(brief(node.key)) && !skip.test(node) && keys.add(node.key);
        };
        Atlas now = load(context, atlas -> atlas);
        long deviceSeed = seed(context);
        List<OpenNodes.Node> claimed = new ArrayList<>(), others = new ArrayList<>();
        if (named) {
            for (OpenNodes.Node node : countryCache.getOrDefault(country, java.util.Collections.emptyList())) if (fits.test(node)) claimed.add(node);
            for (OpenNodes.Node node : strangers()) if (country.equals(place(context, node)) && fits.test(node)) claimed.add(node);
        }
        try {
            Atlas.Body body = OpenStore.body(context, now);
            if (named) claimed.addAll(now.servers(country, body, Math.max(0, most - result.size() - claimed.size()), fits, deviceSeed));
            if (rest) others = now.servers(Atlas.NOWHERE, body, Math.max(0, most - result.size() - claimed.size()), fits, deviceSeed);
        } catch (IOException damaged) { /* what is here is enough */ }
        result.addAll(Queue.order(claimed, key -> false, sight, null, deviceSeed));
        result.addAll(Queue.order(others, key -> false, sight, null, deviceSeed));
        return result.size() > most ? new ArrayList<>(result.subList(0, most)) : result;
    }

    /** The same for whoever only wants servers of a country, such as a search for one service. Never on the main thread. */
    static OpenNodes there(Context context, String country) {
        return OpenNodes.strangers(there(context, country, PORTION, node -> false, Queue.Sight.NOTHING));
    }

    /** Servers through which this country was seen, those with a star first. */
    static List<OpenNodes.Node> proven(Context context, String country) {
        load(context);
        List<OpenNodes.Node> result = new ArrayList<>();
        for (Finds.Found row : finds().in(country, System.currentTimeMillis(), seed(context))) result.add(row.node);
        return result;
    }

    /** Number of distinct non-banned servers currently known for `country`, capped at `FEW_COUNTRY`. */
    static int knownCount(Context context, String country) {
        load(context);
        Set<String> banned = new HashSet<>(banned(context));
        Set<String> keys = new HashSet<>();
        for (Finds.Found row : finds().in(country, System.currentTimeMillis(), 0L))
            if (!banned.contains(brief(row.node.key)) && keys.add(row.node.key) && keys.size() >= FEW_COUNTRY) return keys.size();
        for (OpenNodes.Node node : countryCache.getOrDefault(country, java.util.Collections.emptyList()))
            if (!banned.contains(brief(node.key)) && keys.add(node.key) && keys.size() >= FEW_COUNTRY) return keys.size();
        for (OpenNodes.Node node : strangers())
            if (country.equals(place(context, node)) && !banned.contains(brief(node.key)) && keys.add(node.key) && keys.size() >= FEW_COUNTRY) return keys.size();
        Atlas now = atlas;
        return Math.max(keys.size(), now == null ? 0 : now.count(country));
    }

    /** Loads `servers/XX.txt` for one country using the same mirrors and stranger checks. Not on the main thread. */
    static boolean fetchCountry(Context context, String country, Look.Download task, java.util.function.BooleanSupplier wanted) {
        if (!AutoRun.strangers(context)) return false;
        PublicLists.Source src = PublicLists.ofCountry(country);
        if (src == null) return false;
        String mark = "country:" + country;
        long now = SystemClock.elapsedRealtime();
        Long last = taken.get(mark);
        if (last != null && now - last <= HOUR_MS) return false;
        List<OpenNodes.Node> collected = new ArrayList<>();
        try {
            PublicLists.load(java.util.Collections.singletonList(src), true, task, seed(context), (source, nodes) -> {
                if (!wanted.getAsBoolean()) return false;
                collected.addAll(nodes.nodes);
                return false;
            });
        } catch (IOException | RuntimeException unavailable) { /* keep what is already known */ }
        taken.put(mark, now);
        if (collected.isEmpty() || !wanted.getAsBoolean()) return false;
        countryCache.put(country, java.util.Collections.unmodifiableList(collected));
        for (OpenNodes.Node node : collected) place(context, node);
        return true;
    }

    /** Reads all lists once and puts their servers in order by country. Not on the main thread. False when nothing has come. */
    static boolean gather(Context context, Look.Download task, java.util.function.BooleanSupplier wanted) {
        Atlas before = load(context, atlas -> atlas);
        Atlas.Maker maker = new Atlas.Maker();
        int[] came = {0};
        int all = 0;
        try {
            List<PublicLists.Source> lists = PublicLists.every(PublicLists.all(ReserveKeeper.asset(context, "public_sources.json")), Look.region(context), false);
            all = lists.size();
            PublicLists.texts(lists, true, task.every(), Atlas.LIST_BYTES, (source, text) -> {
                came[0]++;
                maker.add(text);
                return wanted.getAsBoolean();
            });
        } catch (IOException | RuntimeException unavailable) { /* what has come is enough */ }
        if (came[0] == 0 || !wanted.getAsBoolean() || maker.size() == 0) return false;
        if (came[0] < all / 2 && !before.isEmpty()) { // the others may still live
            Atlas.Body body = OpenStore.body(context, before);
            for (String code : before.codes()) try { maker.add(String.join("\n", before.lines(code, body))); }
            catch (IOException damaged) { /* without them */ }
        }
        try {
            Atlas.Packed packed = maker.pack(System.currentTimeMillis());
            OpenStore.save(context, packed);
            atlas = Atlas.open(packed.head);
        } catch (Exception full) { return false; }
        return true;
    }

    /** For the page Countries: how many servers claim every country. On the main thread. */
    public static Map<String, Integer> claimed(Context context, boolean others) {
        if (!others) return java.util.Collections.emptyMap();
        if (atlas != null && !atlas.isEmpty()) return atlas.counts();
        Map<String, Integer> result = new HashMap<>(); // the lists have not come yet
        Set<String> once = new HashSet<>(); // the reserve holds servers of the last list too
        for (OpenNodes.Node node : strangers()) if (once.add(node.key)) {
            String place = place(context, node);
            if (place != null) result.merge(place, 1, Integer::sum);
        }
        return result;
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
    public static void worked(Context context, String key) {
        next = vain = 0; // perhaps the lists can be reached through this one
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
        for (PublicLists.Source source : PublicLists.suited(PublicLists.all(ReserveKeeper.asset(context, "public_sources.json")), Look.region(context), limited)) {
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
        long deviceSeed = seed(context);
        SharedPreferences http = httpCache(context);
        List<PublicLists.Source> sources = new ArrayList<>();
        try {
            sources = left(context, limited);
            Map<String, Map<String, String>> validators = new LinkedHashMap<>();
            if (!before.nodes.isEmpty()) {
                for (PublicLists.Source source : sources) {
                    for (String address : source.addresses()) {
                        String etag = http.getString("e:" + address, "");
                        String mod = http.getString("m:" + address, "");
                        if (!etag.isEmpty() || !mod.isEmpty()) {
                            Map<String, String> entry = new LinkedHashMap<>();
                            if (!etag.isEmpty()) entry.put("etag", etag);
                            if (!mod.isEmpty()) entry.put("modified", mod);
                            validators.put(address, entry);
                        }
                    }
                }
            }
            List<PublicLists.Source> asked = sources;
            boolean[] anyNotModified = {false};
            task.withValidators(validators, (at, etag, modified, notModified) -> {
                if (at < 0 || at >= asked.size()) return;
                PublicLists.Source source = asked.get(at);
                if (notModified) {
                    anyNotModified[0] = true;
                    taken.put(source.id, SystemClock.elapsedRealtime());
                }
                if (!etag.isEmpty() || !modified.isEmpty()) {
                    SharedPreferences.Editor edit = http.edit();
                    for (String address : source.addresses()) {
                        if (!etag.isEmpty()) edit.putString("e:" + address, etag);
                        if (!modified.isEmpty()) edit.putString("m:" + address, modified);
                    }
                    edit.apply();
                }
            });
            PublicLists.load(sources, true, task, deviceSeed, (source, nodes) -> {
                if (!wanted.getAsBoolean()) return false;
                taken.put(source.id, SystemClock.elapsedRealtime());
                stock.add(nodes);
                return !stock.enough();
            });
            if (stock.nodes.isEmpty() && anyNotModified[0] && !before.nodes.isEmpty() && wanted.getAsBoolean()) {
                memory(context).edit().putLong("at", System.currentTimeMillis()).putInt("count", before.nodes.size()).apply();
                return OpenNodes.EMPTY;
            }
        } catch (IOException | RuntimeException unavailable) { /* what has come, or the old list, may still work */ }
        if (stock.nodes.isEmpty() || !wanted.getAsBoolean()) return OpenNodes.EMPTY;
        // What has worked stays, or a long list would push it out.
        Worked worked = worked(context);
        OpenNodes fresh = OpenNodes.strangers(Queue.order(stock.nodes, key -> false, Queue.Sight.NOTHING, null, deviceSeed));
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
    public static void consider(Context context, OpenNodes state) {
        long now = SystemClock.elapsedRealtime();
        long jitter = Spread.jitter(seed(context), "list", Spread.JITTER_MS);
        if (now < next || loading || test != null || download != null || !state.strangers.contains(String.valueOf(state.picked))
            || !AutoRun.strangers(context) || AutoRun.view().running() || AutoRun.limited(context)
            || fresh(context, (ReserveKeeper.metered(context) ? 3 * DAY_MS : DAY_MS) + jitter)) return;
        if (ReserveKeeper.roaming(context)) return; // a list is not worth what that may cost
        next = now + (HOUR_MS / 4 << Math.min(vain++, 5)); // up to eight hours: the screen may be off, and this wakes the radio
        Context app = context.getApplicationContext();
        Look.Download task = download = new Look.Download(app, state, 60_000, null).through(state.nodes.get(state.index()), true);
        new Thread(() -> {
            boolean came = !renew(app, false, task, () -> download == task && AutoRun.strangers(app)).nodes.isEmpty();
            MAIN.post(() -> {
                if (came) vain = 0;
                if (download == task) download = null;
            });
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
        List<OpenNodes.Node> closed = new ArrayList<>();
        for (OpenNodes.Node node : second.nodes) if (!node.proxy() && node.closed()) closed.add(node);
        return closed.isEmpty() ? first : first.add(OpenNodes.own(closed).ofStrangers());
    }

    /** "Delete all keys" leaves nothing behind. Called by OpenStore, so it must not wait for a thread that waits for the files. */
    public static void cleared(Context context) {
        list = reserve = null;
        atlas = null;
        cachedSeed = 0L;
        synchronized (FILES) { finds = null; }
        named.clear();
        speeds.clear();
        taken.clear();
        countryCache.clear();
        memory(context).edit().clear().apply();
        httpCache(context).edit().clear().apply();
        met(context).edit().clear().apply();
    }

    // ---- For the page Countries, on the main thread ----

    public static boolean loading() { return loading; }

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

    /** Reads what is here, then all lists when there are none of today, and then asks some servers of every country. */
    public static void open(MainActivity app) {
        if (loading || test != null) return;
        loading = true;
        Context context = app.getApplicationContext();
        OpenNodes state = app.state();
        Look.Download task = download = new Look.Download(context, state, 40_000, null);
        if (TunnelService.openSession() && TunnelService.health.state == Health.State.CONNECTED && state.index() >= 0) task.through(state.nodes.get(state.index()), state.hide);
        new Thread(() -> {
            boolean old = old(context);
            MAIN.post(() -> {
                if (download != task) return;
                if (!AutoRun.strangers(context) || AutoRun.view().running() || !old) {
                    ready(context, app.state());
                    return;
                }
                tell(); // the old lists until the new ones come
                new Thread(() -> {
                    gather(context, task, () -> download == task && AutoRun.strangers(context));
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
        NetworkCapabilities caps = network == null ? null : networks.getNetworkCapabilities(network);
        long now = SystemClock.elapsedRealtime();
        if (Shield.doubled(context) || AutoRun.view().running() || tested != 0 && now - tested < TEST_AGAIN_MS
            || !CoreSession.eligible(caps, false)
            || !caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED)) return;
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
        Shown shown = new Shown(context, some);
        CoreSession run = test = new CoreSession(context, some, null, network, now + TEST_MS, report -> {
            for (Map.Entry<Integer, Integer> row : report.delays.entrySet())
                if (row.getKey() < some.nodes.size()) measured(some.nodes.get(row.getKey()).key, row.getValue());
            shown.look(report);
            if (SystemClock.elapsedRealtime() - told[0] < 1_000) return;
            told[0] = SystemClock.elapsedRealtime();
            tell();
        }, null, result -> {
            test = null;
            shown.end();
            tell();
        }).places();
        new Thread(run, "test-countries").start();
    }

    /** Remembers what a check with places() shows, every server once. On the main thread. */
    static final class Shown {
        private final Context context;
        private final OpenNodes tested;
        private final Set<Integer> told = new HashSet<>();
        private final Set<String> silent = new HashSet<>();
        private boolean alive;

        Shown(Context context, OpenNodes tested) {
            this.context = context;
            this.tested = tested;
        }

        void look(OpenNodes.Report report) {
            Map<String, String> batch = new LinkedHashMap<>();
            for (Map.Entry<Integer, Integer> row : report.delays.entrySet()) {
                int at = row.getKey();
                if (at < 0 || at >= tested.nodes.size() || !told.add(at)) continue;
                OpenNodes.Node node = tested.nodes.get(at);
                if (row.getValue() > 0) alive = true;
                else silent.add(node.key);
                String place = report.places.get(at);
                if (row.getValue() > 0 && place != null && tested.strangers.contains(node.key)) {
                    found(context, node, place, row.getValue(), false);
                    batch.put(node.key, place);
                }
            }
            if (!batch.isEmpty()) seen(context, batch);
        }

        /** Where nothing has answered, the network is to blame and not the servers. */
        void end() {
            if (alive && !silent.isEmpty()) Known.silent(context, silent);
        }
    }

    /** What the person has, what has worked before, and a few servers of every other country. */
    private static OpenNodes sample(Context context, OpenNodes saved, boolean others) {
        List<OpenNodes.Node> all = new ArrayList<>();
        Map<String, Integer> count = new HashMap<>();
        for (Finds.Found row : finds().rows) if (others && count.merge(row.country, 1, Integer::sum) <= OF_COUNTRY) all.add(row.node);
        for (OpenNodes.Node node : strangers()) {
            String place = place(context, node);
            if (others && place != null && count.merge(place, 1, Integer::sum) <= OF_COUNTRY) all.add(node);
        }
        Atlas now = load(context, atlas -> atlas);
        Atlas.Body body = OpenStore.body(context, now);
        long deviceSeed = seed(context);
        if (others) for (String code : now.counts().keySet()) {
            int rest = Math.min(OF_COUNTRY - count.getOrDefault(code, 0), SAMPLE - all.size());
            if (rest > 0) try { all.addAll(now.servers(code, body, rest, node -> true, deviceSeed)); }
            catch (IOException damaged) { /* the others are enough */ }
        }
        OpenNodes own = AutoWay.candidates(saved, false), strange = OpenNodes.strangers(all);
        return strange.nodes.isEmpty() ? own : merge(own, strange);
    }

    // ---- What was learned about the servers ----

    /** The country that sites see through this server, or what its name says about it. Null when nobody knows. */
    public static String place(Context context, OpenNodes.Node node) {
        String seen = memory(context).getString(brief(node.key), null);
        if (seen != null) return seen;
        String key = Lang.t("language_code") + node.name;
        String code = named.get(key);
        if (code == null) {
            if (named.size() >= 4096) named.clear();
            named.put(key, code = String.valueOf(Flag.code(node.name)));
        }
        return code.equals("null") ? null : code;
    }

    public static void seen(Context context, String key, String country) {
        if (country != null) seen(context, java.util.Collections.singletonMap(key, country));
    }

    static void seen(Context context, Map<String, String> batch) {
        if (batch.isEmpty()) return;
        SharedPreferences memory = memory(context);
        Map<String, ?> all = memory.getAll();
        boolean changed = false;
        for (Map.Entry<String, String> entry : batch.entrySet()) {
            String country = entry.getValue();
            if (country != null && !country.equals(all.get(brief(entry.getKey())))) {
                changed = true;
                break;
            }
        }
        if (!changed) return;
        SharedPreferences.Editor edit = memory.edit();
        boolean evicted = all.size() > PLACES;
        if (evicted) for (String old : all.keySet()) if (old.length() == 16) edit.remove(old);
        for (Map.Entry<String, String> entry : batch.entrySet()) {
            String country = entry.getValue();
            String id = brief(entry.getKey());
            if (country != null && (evicted || !country.equals(all.get(id)))) edit.putString(id, country);
        }
        edit.apply();
    }

    public static void measured(String key, int ms) {
        if (speeds.size() >= 4096) speeds.clear();
        speeds.put(key, ms);
    }

    private static SharedPreferences met(Context context) { return context.getSharedPreferences("met", Context.MODE_PRIVATE); }

    private static void note(Context context, String name, List<String> keys, int most) {
        if (keys.isEmpty()) return;
        synchronized (MET) { met(context).edit().putString(name, Pairs.remember(met(context).getString(name, ""), keys, most)).apply(); }
    }

    /** These servers of strangers hear from this phone now, also those whose answer nobody waits for. */
    public static void contacted(Context context, List<String> keys) { note(context, "tested", keys, TESTED); }

    /** What a server of a stranger has learned about this phone, also before the last restart: see Pairs.quest. */
    static java.util.function.Function<OpenNodes.Node, Pairs.Met> met(Context context, OpenNodes saved) {
        Worked worked = worked(context);
        Set<String> used = Pairs.signs(met(context).getString("used", "")), tested = Pairs.signs(met(context).getString("tested", ""));
        return node -> worked.contains(node.key) || used.contains(Pairs.sign(node.key)) || node.key.equals(saved.picked) ? Pairs.Met.USED
            : tested.contains(Pairs.sign(node.key)) ? Pairs.Met.TESTED : Pairs.Met.NEVER;
    }

    /** Of the last test in this process, or 0. */
    public static int speed(String key) { return Math.max(0, speeds.getOrDefault(key, 0)); }

    /** Servers of the person, and those of strangers that have shown their country lately. */
    public static List<Countries.Server> servers(Context context, OpenNodes saved, boolean others) {
        Map<String, Countries.Server> rows = new LinkedHashMap<>();
        for (OpenNodes.Node node : saved.nodes)
            if (!saved.strangers.contains(node.key)) rows.put(node.key, new Countries.Server(place(context, node), true, speed(node.key)));
        long now = System.currentTimeMillis();
        if (others) for (Finds.Found row : finds().rows)
            if (row.fresh(now) && !rows.containsKey(row.node.key)) rows.put(row.node.key, new Countries.Server(row.country, false, row.ms));
        return new ArrayList<>(rows.values());
    }
}
