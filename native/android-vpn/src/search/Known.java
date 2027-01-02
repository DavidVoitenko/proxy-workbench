// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import org.proxyworkbench.vpn.PhoneOptions;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicLong;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.OpenStore;
import org.proxyworkbench.vpn.session.CoreSession;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.update.AutoUpdate;
import org.proxyworkbench.vpn.state.Lang;

/**
 * What this phone knows about servers of other people between two searches: the last public list, and for every server
 * the country that sites have seen through it. The list is sealed like the person's own servers. The countries stand
 * beside a part of a hash, so they name neither a server nor an address.
 */
public final class Known {
    private static final int PLACES = 800, OF_COUNTRY = 3, SAMPLE = 240;
    private static final int MAX_NAMED = 2_048, MAX_SPEEDS = 2_048, MAX_TAKEN = 128;
    static final int PORTION = 200; // servers of one search in one country. The next search takes the next ones
    static final int FEW_COUNTRY = 20; // load servers/XX.txt when fewer servers are known for a chosen country
    private static final long DAY_MS = 86_400_000, TEST_MS = 40_000, TEST_AGAIN_MS = 30 * 60_000, WARM_RETRY_MS = 10 * 60_000L;
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    // On the main thread.
    private static boolean loading;
    private static String updateStatus;
    private static long tested, next, warmNext;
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
    private static final AtomicBoolean savePending = new AtomicBoolean();
    private static final AtomicBoolean seenSavePending = new AtomicBoolean();
    private static final AtomicLong version = new AtomicLong(1);
    private static final Map<String, Long> taken = new ConcurrentHashMap<>(); // lists of this hour by their id
    private static final String COUNTRY = "country:"; // the id of servers/XX.txt in it
    private static final Map<String, List<OpenNodes.Node>> countryCache = boundedLru(4); // from servers/XX.txt, up to 400 servers each
    private static final long HOUR_MS = 60 * 60_000L;
    private static final int WORKED = 40; // servers that have carried a connection
    private static final Map<String, String> named = boundedLru(MAX_NAMED); // names of servers, which take long to read
    private static final Map<String, Integer> speeds = boundedLru(MAX_SPEEDS); // ms of a test in this process
    private static final Map<String, String> seenPlaces = boundedLru(PLACES); // brief key -> country seen by sites
    private static volatile boolean seenLoaded;
    // Never the lock of the class: load() holds that one while it waits for OpenStore, and OpenStore.clear() calls cleared().
    private static final Object CACHES = new Object();
    private static List<String> bannedCache; // bounded MOST_BANNED, guarded by CACHES
    private static List<String> workedCache; // bounded WORKED, guarded by CACHES
    private static final int TESTED = 4000, USED = 1000; // servers of strangers that have heard from this phone, in a file of their own
    private static final Object MET = new Object();

    private static <V> Map<String, V> boundedLru(int limit) {
        return Collections.synchronizedMap(new LinkedHashMap<String, V>(64, 0.75f, true) {
            @Override protected boolean removeEldestEntry(Map.Entry<String, V> eldest) { return size() > limit; }
        });
    }

    public static long version() { return version.get(); }

    private static void bump() { version.incrementAndGet(); }

    private static boolean awake(Context context) {
        PowerManager power = context.getSystemService(PowerManager.class);
        return power == null || power.isInteractive();
    }

    private static void loadPrefsCache(Context context) {
        SharedPreferences memory = memory(context);
        if (!seenLoaded) {
            Map<String, ?> all = memory.getAll();
            synchronized (seenPlaces) {
                if (!seenLoaded) {
                    for (Map.Entry<String, ?> entry : all.entrySet()) {
                        String key = entry.getKey();
                        if (key.length() == 16 && entry.getValue() instanceof String) {
                            seenPlaces.put(key, (String) entry.getValue());
                        }
                    }
                    seenLoaded = true;
                }
            }
        }
        synchronized (CACHES) {
            if (bannedCache == null) {
                String saved = memory.getString(BANNED, "");
                bannedCache = saved.isEmpty() ? new ArrayList<>() : new ArrayList<>(java.util.Arrays.asList(saved.split(" ")));
                bannedCache.remove("");
                if (bannedCache.size() > MOST_BANNED) bannedCache = new ArrayList<>(bannedCache.subList(0, MOST_BANNED));
            }
            if (workedCache == null) {
                String saved = memory.getString("worked", "");
                workedCache = saved.isEmpty() ? new ArrayList<>() : new ArrayList<>(java.util.Arrays.asList(saved.split(" ")));
                workedCache.remove("");
                if (workedCache.size() > WORKED) workedCache = new ArrayList<>(workedCache.subList(0, WORKED));
            }
        }
    }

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
        loadPrefsCache(context);
        reserve = ReserveKeeper.load(context).list;
        OpenNodes mine = list; // cleared() may take the field away while this thread waits for OpenStore
        if (mine == null) list = mine = OpenStore.list(context);
        seeds(context);
        if (finds == null) finds = OpenStore.found(context);
        if (atlas == null) atlas = OpenStore.atlas(context);
        for (OpenNodes.Node node : strangers()) place(context, node); // the main thread finds the names read
        bump();
        return mine;
    }

    /** Loads cached files on the background executor when not loaded yet. */
    public static void preload(Context context) {
        if (loaded() && seenLoaded) return;
        Context app = context.getApplicationContext();
        FILES.execute(() -> {
            load(app);
            MAIN.post(Known::tell);
        });
    }

    static boolean loaded() { return list != null; }

    /** The last list, and behind it the servers that came with the app. Not on the main thread. */
    static OpenNodes all(Context context) {
        OpenNodes saved = load(context);
        List<OpenNodes.Node> proven = new ArrayList<>();
        for (Finds.Found row : finds().rows) proven.add(row.node);
        return merge(merge(OpenNodes.strangers(proven), saved), seeds(context).open());
    }

    /** Never null, although trimMemory() may take the field away at any moment. Not on the main thread. */
    static Seeds seeds(Context context) {
        Seeds now = seeds;
        if (now == null) {
            try { now = Seeds.read(ReserveKeeper.asset(context, Seeds.FILE)); }
            catch (IOException | RuntimeException none) { now = Seeds.NONE; }
            seeds = now;
        }
        return now;
    }

    /** In the order to test them here and now. Stars stay strictly first in exact order. */
    static OpenNodes ordered(Context context, OpenNodes nodes, Queue.Sight sight, Queue.Kind passes) {
        return ordered(context, nodes, sight, passes, Task.Kind.ANY);
    }

    /** Same as above, reordering non-starred candidates for the chosen task without dropping any. */
    static OpenNodes ordered(Context context, OpenNodes nodes, Queue.Sight sight, Queue.Kind passes, Task.Kind task) {
        Finds found = finds();
        Worked worked = worked(context);
        List<OpenNodes.Node> allowed = welcome(context, nodes.nodes);
        List<OpenNodes.Node> stars = new ArrayList<>(), rest = new ArrayList<>();
        for (OpenNodes.Node node : allowed) {
            Finds.Found row = found.of(node.key);
            if (row != null && row.star) stars.add(node);
            else rest.add(node);
        }
        long now = System.currentTimeMillis() / 1000;
        List<OpenNodes.Node> orderedRest = Queue.order(rest, worked::contains, sight, passes, seed(context), Where.hosts(context, now), now);
        if (task != null && task.measured()) orderedRest = Task.order(orderedRest, task, sight);
        List<OpenNodes.Node> ordered = new ArrayList<>(stars);
        ordered.addAll(orderedRest);
        return OpenNodes.strangers(ordered);
    }

    // ---- The servers of one country ----

    /** On any thread. Empty until load() has read the file. */
    public static Finds finds() {
        Finds now = finds; // cleared() may take it away in between
        return now == null ? Finds.EMPTY : now;
    }

    /** Loads from disk when preload() has not finished yet. Not on the main thread. */
    public static Finds finds(Context context) {
        Finds now = finds;
        return now != null ? now : OpenStore.found(context);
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

    private static void foundBatch(Context context, List<OpenNodes.Node> nodes, List<String> countries, List<Integer> delays) {
        if (nodes.isEmpty()) return;
        long now = System.currentTimeMillis();
        change(context, old -> old.addBatch(nodes, countries, delays, now));
    }

    public static void star(Context context, String key, boolean on) { change(context, old -> old.star(key, on)); }

    // ---- Servers that the person never wants again. Like the countries they stand here as a part of a hash ----

    private static final String BANNED = "banned";
    private static final int MOST_BANNED = 500;

    public static void ban(Context context, String key) {
        String id = brief(key);
        String joined;
        synchronized (CACHES) {
            List<String> all = banned(context);
            all.remove(id);
            all.add(0, id);
            if (all.size() > MOST_BANNED) all = new ArrayList<>(all.subList(0, MOST_BANNED));
            bannedCache = all;
            joined = String.join(" ", all);
        }
        Context app = context.getApplicationContext();
        FILES.execute(() -> memory(app).edit().putString(BANNED, joined).apply());
        bump();
        change(context, old -> old.without(key));
    }

    public static int bans(Context context) { return banned(context).size(); }

    public static List<String> bannedIds(Context context) { return banned(context); }

    /** Replaces starred entries and banned ids atomically after a phone move. Not on the main thread. */
    public static void applyMove(Context context, Finds nextFinds, List<String> nextBanned) throws Exception {
        List<String> copy = new ArrayList<>();
        if (nextBanned != null) for (String id : nextBanned) {
            if (id != null && !id.isEmpty() && !copy.contains(id) && copy.size() < MOST_BANNED) copy.add(id);
        }
        SharedPreferences.Editor edit = memory(context).edit();
        if (copy.isEmpty()) edit.remove(BANNED);
        else edit.putString(BANNED, String.join(" ", copy));
        synchronized (CACHES) {
            bannedCache = copy;
            edit.commit();
        }
        synchronized (OpenStore.class) { // before FILES, as in OpenStore.clear()
            synchronized (FILES) {
                OpenStore.save(context, nextFinds);
                finds = nextFinds;
                stored = nextFinds;
            }
        }
        bump();
    }

    /** All of them may serve again. */
    public static void pardon(Context context) {
        synchronized (CACHES) { bannedCache = new ArrayList<>(); }
        Context app = context.getApplicationContext();
        FILES.execute(() -> memory(app).edit().remove(BANNED).apply());
        bump();
    }

    private static List<String> banned(Context context) {
        synchronized (CACHES) {
            if (bannedCache != null) return new ArrayList<>(bannedCache);
        }
        String saved = memory(context).getString(BANNED, "");
        List<String> list = saved.isEmpty() ? new ArrayList<>() : new ArrayList<>(java.util.Arrays.asList(saved.split(" ")));
        list.remove("");
        if (list.size() > MOST_BANNED) list = new ArrayList<>(list.subList(0, MOST_BANNED));
        synchronized (CACHES) {
            if (bannedCache == null) bannedCache = new ArrayList<>(list);
            return new ArrayList<>(bannedCache);
        }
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
        if (finds != null) synchronized (FILES) {
            finds = step.apply(finds);
            bump();
        } else FILES.execute(() -> { // the file was not read yet
            load(app);
            synchronized (FILES) {
                if (finds != null) {
                    finds = step.apply(finds);
                    bump();
                }
            }
        });
        if (!savePending.compareAndSet(false, true)) return;
        FILES.execute(() -> {
            savePending.set(false);
            Finds now = finds;
            if (now == null || now == stored) return; // the last write had it already: a check finds dozens at once
            try {
                OpenStore.save(app, now);
                stored = now;
            }
            catch (Exception full) { /* it still serves this process */ }
        });
    }

    /** Snapshot of the built-in catalog and saved public lists. */
    public static final class ListsStatus {
        public final boolean readable;
        public final int count;
        public final long updatedAtMs;
        public final String source;

        ListsStatus(boolean readable, int count, long updatedAtMs, String source) {
            this.readable = readable;
            this.count = count;
            this.updatedAtMs = updatedAtMs;
            this.source = source == null ? "" : source;
        }
    }

    /** Checks whether the built-in catalog and saved lists can be read and how old they are. Not on the main thread. */
    public static ListsStatus listsStatus(Context context) {
        boolean catalogReadable;
        try {
            catalogReadable = !PublicLists.all(ReserveKeeper.asset(context, "public_sources.json"),
                AutoUpdate.fallbackOn(context), AutoUpdate.mirror(context)).isEmpty();
        } catch (IOException | RuntimeException broken) {
            catalogReadable = false;
        }
        load(context);
        SharedPreferences prefs = memory(context);
        long listAt = prefs.getLong("at", 0);
        int listCount = prefs.getInt("count", 0);
        String source = prefs.getString("source", "");
        long atlasAt = read();
        int atlasCount = 0;
        Atlas now = atlas;
        if (now != null && !now.isEmpty()) {
            for (Integer count : now.counts().values()) atlasCount += count.intValue();
        }
        return new ListsStatus(catalogReadable, Math.max(listCount, atlasCount), Math.max(listAt, atlasAt), source);
    }

    /** When all lists were read, or 0. */
    public static long read() {
        Atlas now = atlas;
        return now == null ? 0 : now.at;
    }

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
            String seen = seenOf(memory, brief(node.key));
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
        if (!AutoRun.strangers(context) || PhoneOptions.defer(context)) return false;
        PublicLists.Source src = PublicLists.ofCountry(country, AutoUpdate.fallbackOn(context), AutoUpdate.mirror(context));
        if (src == null) return false;
        String mark = COUNTRY + country;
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
        if (!AutoRun.strangers(context)) return false;
        Atlas before = load(context, atlas -> atlas);
        Atlas.Maker maker = new Atlas.Maker();
        boolean metered = ReserveKeeper.metered(context);
        int[] came = {0};
        int all = 0;
        try {
            List<PublicLists.Source> lists = PublicLists.every(PublicLists.all(ReserveKeeper.asset(context, "public_sources.json"),
                AutoUpdate.fallbackOn(context), AutoUpdate.mirror(context)), Look.region(context), false);
            if (metered && lists.size() > 1) {
                PublicLists.Source small = lists.get(0);
                for (PublicLists.Source source : lists) {
                    if ("proxy-workbench-fresh".equals(source.id)) {
                        small = source;
                        break;
                    }
                }
                lists = Collections.singletonList(small);
            }
            all = lists.size();
            PublicLists.Network network = metered ? task : task.every();
            int limit = metered ? OpenNodes.MAX_BYTES : Atlas.LIST_BYTES;
            PublicLists.texts(lists, true, network, limit, (source, text) -> {
                came[0]++;
                maker.add(text);
                return wanted.getAsBoolean();
            });
        } catch (IOException | RuntimeException unavailable) { /* what has come is enough */ }
        if (came[0] == 0 || !wanted.getAsBoolean() || maker.size() == 0) return false;
        if (!metered && came[0] < all / 2 && !before.isEmpty()) { // the others may still live
            Atlas.Body body = OpenStore.body(context, before);
            for (String code : before.codes()) try { maker.add(String.join("\n", before.lines(code, body))); }
            catch (IOException damaged) { /* without them */ }
        }
        try {
            Atlas.Packed packed = maker.pack(System.currentTimeMillis());
            OpenStore.save(context, packed);
            atlas = Atlas.open(packed.head);
            bump();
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
    private static Worked worked(Context context) {
        synchronized (CACHES) {
            if (workedCache != null) return new Worked(new ArrayList<>(workedCache));
        }
        String saved = memory(context).getString("worked", "");
        List<String> keys = saved.isEmpty() ? new ArrayList<>() : new ArrayList<>(java.util.Arrays.asList(saved.split(" ")));
        keys.remove("");
        if (keys.size() > WORKED) keys = new ArrayList<>(keys.subList(0, WORKED));
        synchronized (CACHES) {
            if (workedCache == null) workedCache = new ArrayList<>(keys);
            return new Worked(new ArrayList<>(workedCache));
        }
    }

    /** Looks like a set of whole keys. */
    private static final class Worked {
        private final List<String> keys;
        Worked(List<String> keys) { this.keys = keys; }
        boolean contains(String key) { return keys.contains(brief(key)); }
    }

    /** This server has opened pages. From now on it is asked before the unknown ones. */
    public static void worked(Context context, String key) {
        next = vain = 0; // perhaps the lists can be reached through this one
        String id = brief(key);
        String joined;
        synchronized (CACHES) {
            List<String> keys = worked(context).keys;
            keys.remove(id);
            keys.remove("");
            keys.add(0, id);
            if (keys.size() > WORKED) keys = new ArrayList<>(keys.subList(0, WORKED));
            workedCache = keys;
            joined = String.join(" ", keys);
        }
        Context app = context.getApplicationContext();
        FILES.execute(() -> memory(app).edit().putString("worked", joined).apply());
        note(context, "used", java.util.Collections.singletonList(key), USED);
    }

    /** What load() has found, for the main thread. */
    static List<OpenNodes.Node> strangers() {
        List<OpenNodes.Node> all = new ArrayList<>();
        // Read once: trimMemory() on the main thread may take them away between two looks.
        OpenNodes mine = list, kept = reserve;
        Seeds packed = seeds;
        if (mine != null) all.addAll(mine.nodes);
        if (packed != null) all.addAll(packed.open().nodes);
        if (kept != null) all.addAll(kept.nodes);
        return all;
    }

    /** Whether the list was downloaded within this time. */
    static boolean fresh(Context context, long ms) {
        long age = System.currentTimeMillis() - memory(context).getLong("at", 0);
        return age >= 0 && age < ms && memory(context).getInt("count", 0) > 0;
    }

    /** Whether some list has not been downloaded in this hour. */
    static boolean more(Context context, boolean limited) {
        try { return !left(context, limited, false).isEmpty(); }
        catch (IOException | RuntimeException broken) { return false; }
    }

    private static List<PublicLists.Source> left(Context context, boolean limited, boolean manual) throws IOException {
        List<PublicLists.Source> rest = new ArrayList<>();
        long now = SystemClock.elapsedRealtime();
        for (PublicLists.Source source : PublicLists.suited(PublicLists.all(ReserveKeeper.asset(context, "public_sources.json"),
                AutoUpdate.fallbackOn(context), AutoUpdate.mirror(context)), Look.region(context), limited)) {
            Long at = taken.get(source.id);
            if (manual || at == null || now - at > HOUR_MS) rest.add(source);
        }
        return rest;
    }

    /**
     * Downloads several lists that are made for this country and network and were not read in this hour, until there are
     * servers of more than one kind. Not on the main thread. Returns what has come, or nothing, and then the old list stays,
     * whose servers may still work.
     */
    private static OpenNodes renew(Context context, boolean limited, Look.Download task,
                                   java.util.function.BooleanSupplier wanted, boolean manual) {
        OpenNodes before = load(context);
        Queue.Stock stock = new Queue.Stock();
        long deviceSeed = seed(context);
        SharedPreferences http = httpCache(context);
        List<PublicLists.Source> sources = new ArrayList<>();
        Map<String, SharedPreferences.Editor> tags = new java.util.concurrent.ConcurrentHashMap<>();
        Set<String> came = java.util.concurrent.ConcurrentHashMap.newKeySet();
        try {
            sources = left(context, limited, manual);
            Map<String, Map<String, String>> validators = new LinkedHashMap<>();
            if (!before.nodes.isEmpty()) {
                for (PublicLists.Source source : sources) {
                    for (String address : source.addresses()) {
                        // Old markers were shared across mirrors. Never forward them.
                        String etag = http.getString("etag:" + address, "");
                        String mod = http.getString("modified:" + address, "");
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
            task.withValidators(validators, (at, from, etag, modified, notModified) -> {
                if (at < 0 || at >= asked.size()) return;
                PublicLists.Source source = asked.get(at);
                if (from < 0 || from >= source.addresses().size()) return;
                if (notModified) {
                    anyNotModified[0] = true;
                    taken.put(source.id, SystemClock.elapsedRealtime());
                    String nmKind = PublicLists.sourceKind(source.addresses().get(from), AutoUpdate.mirror(context));
                    if (!nmKind.isEmpty()) memory(context).edit().putString("source", nmKind).apply();
                    return;
                }
                // Keep validators only for the address that supplied the saved bytes.
                SharedPreferences.Editor edit = http.edit();
                for (String address : source.addresses()) {
                    edit.remove("etag:" + address).remove("modified:" + address);
                }
                String address = source.addresses().get(from);
                String srcKind = PublicLists.sourceKind(address, AutoUpdate.mirror(context));
                if (!srcKind.isEmpty()) memory(context).edit().putString("source", srcKind).apply();
                if (!etag.isEmpty()) edit.putString("etag:" + address, etag);
                if (!modified.isEmpty()) edit.putString("modified:" + address, modified);
                tags.put(source.id, edit);
            });
            PublicLists.load(sources, true, task, deviceSeed, (source, nodes) -> {
                if (!wanted.getAsBoolean()) return false;
                long now = SystemClock.elapsedRealtime();
                if (taken.size() >= MAX_TAKEN) taken.entrySet().removeIf(entry -> now - entry.getValue() > HOUR_MS);
                if (taken.size() < MAX_TAKEN) taken.put(source.id, now);
                stock.add(nodes);
                came.add(source.id);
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
        for (String id : came) if (tags.containsKey(id)) tags.get(id).apply();
        return fresh;
    }

    static OpenNodes renew(Context context, boolean limited, Look.Download task, java.util.function.BooleanSupplier wanted) {
        return renew(context, limited, task, wanted, false);
    }

    /**
     * After the first connection through a server that came with the app, or that is old: a fresh list through that very
     * server, because the usual way to the lists may be closed. Called often on the main thread.
     */
    public static void consider(Context context, OpenNodes state) {
        long now = SystemClock.elapsedRealtime();
        long jitter = Spread.jitter(seed(context), "list", Spread.JITTER_MS);
        if (now < next || loading || test != null || download != null || !state.strangers.contains(String.valueOf(state.picked))
            || !AutoRun.strangers(context) || AutoRun.view().running() || AutoRun.limited(context) || !awake(context)
            || fresh(context, (ReserveKeeper.metered(context) ? 3 * DAY_MS : DAY_MS) + jitter)) return;
        if (PhoneOptions.defer(context) || ReserveKeeper.roaming(context)) return; // a list is not worth what that may cost
        next = now + (HOUR_MS / 4 << Math.min(vain++, 5)); // up to eight hours: the screen may be off, and this wakes the radio
        Context app = context.getApplicationContext();
        Look.Download task = download = new Look.Download(app, state, 60_000, null).automatic().through(state.nodes.get(state.index()), true);
        new Thread(() -> {
            boolean came = !renew(app, false, task, () -> download == task && AutoRun.strangers(app) && awake(app)).nodes.isEmpty();
            MAIN.post(() -> {
                if (came) vain = 0;
                if (download == task) download = null;
            });
        }, "public-lists").start();
    }

    private static synchronized void keep(Context context, OpenNodes found) {
        for (OpenNodes.Node node : found.nodes) place(context, node);
        list = found;
        bump();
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

    /** Releases cached lists and display maps under memory pressure. Reloaded lazily on demand. On the main thread. */
    public static void trimMemory(boolean severe) {
        named.clear();
        // No file has the servers of one country. A search still needs them, and later the mark would keep them from being read again.
        if (!AutoRun.view().running()) {
            countryCache.clear();
            taken.keySet().removeIf(id -> id.startsWith(COUNTRY));
        }
        if (severe) {
            speeds.clear(); // the next test may be half an hour away, so leaving the app does not cost them
            list = null;
            reserve = null;
            seeds = null;
            atlas = null;
        }
        bump();
    }

    /** "Delete all keys" leaves nothing behind. Called by OpenStore, so it must not wait for a thread that waits for the files. */
    public static void cleared(Context context) {
        updateStatus = null;
        list = reserve = null;
        atlas = null;
        warmNext = tested = next = 0;
        synchronized (FILES) { finds = null; stored = null; }
        named.clear();
        speeds.clear();
        taken.clear();
        countryCache.clear();
        cachedSeed = 0L;
        seenPlaces.clear();
        seenLoaded = false;
        synchronized (CACHES) {
            bannedCache = null;
            workedCache = null;
        }
        bump();
        memory(context).edit().clear().apply();
        httpCache(context).edit().clear().apply();
        met(context).edit().clear().apply();
    }

    // ---- For the page Countries, on the main thread ----

    public static boolean loading() { return loading || test != null || turn != null; }

    /** Allows background warm-up to run immediately after consent is granted or a search ends. */
    static void armWarm() { warmNext = 0; }

    private static void tell() { if (TunnelService.changed != null) TunnelService.changed.run(); }

    /** A search needs the network for itself, and the consent may be withdrawn. */
    static void stop() {
        loading = false;
        if ("closed_progress_lists".equals(updateStatus)) updateStatus = null;
        if (download != null) download.cancel();
        if (test != null) test.cancel();
        download = null;
        test = null;
        turn = null;
    }

    /**
     * Background preparation after consent: reads lists (only the small one on mobile data) and tests a small sample on
     * Wi-Fi while the phone is awake and no search runs. Never blocks the first connection.
     */
    public static void warm(Context context, OpenNodes state) {
        if (loading || test != null || turn != null) return;
        if (!AutoRun.strangers(context) || AutoRun.view().running()) return;
        if (!awake(context) || ReserveKeeper.roaming(context) || PhoneOptions.defer(context)) return;
        long now = SystemClock.elapsedRealtime();
        if (now < warmNext) return;
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        Network network = networks == null ? null : networks.getActiveNetwork();
        NetworkCapabilities caps = network == null ? null : networks.getNetworkCapabilities(network);
        if (!CoreSession.eligible(caps, false)) return;
        boolean connected = TunnelService.openSession() && TunnelService.health.state == Health.State.CONNECTED && state.index() >= 0;
        if ((state.hide || Shield.doubled(context) || state.tor()) && !connected) return;
        warmNext = now + WARM_RETRY_MS;
        startOpen(context.getApplicationContext(), state, true, false);
    }

    /** Reads what is here, then all lists when there are none of today, and then asks some servers of every country. */
    public static void open(MainActivity app) {
        if (loading || test != null) return;
        startOpen(app.getApplicationContext(), app.state(), false, false);
    }

    public static void updateNow(MainActivity app) {
        if (loading() || AutoRun.view().running() || !AutoRun.strangers(app)) return;
        if (download != null) download.cancel();
        updateStatus = "closed_progress_lists";
        startOpen(app.getApplicationContext(), app.state(), false, true);
    }

    public static String updateStatus() { return updateStatus; }

    private static void startOpen(Context context, OpenNodes state, boolean background, boolean manual) {
        loading = true;
        Look.Download task = download = new Look.Download(context, state, 40_000, null);
        if (!manual) task.automatic();
        else if (TunnelService.openSession()) task.sessionOnly();
        if (TunnelService.openSession() && TunnelService.health.state == Health.State.CONNECTED && state.index() >= 0)
            task.through(state.nodes.get(state.index()), state.hide);
        new Thread(() -> {
            boolean old = manual || old(context) && !PhoneOptions.defer(context);
            MAIN.post(() -> {
                if (download != task) return;
                if (!AutoRun.strangers(context) || AutoRun.view().running() || (background && !awake(context)) || !old) {
                    ready(context, state);
                    return;
                }
                tell(); // the old lists until the new ones come
                new Thread(() -> {
                    java.util.function.BooleanSupplier wanted = () -> download == task && AutoRun.strangers(context)
                        && !AutoRun.view().running() && (!background || awake(context));
                    long previous = memory(context).getLong("at", 0);
                    if (manual && wanted.getAsBoolean()) {
                        renew(context, AutoRun.limited(context), task, wanted, true);
                        task.withValidators(null, null); // the atlas has different sources and ordering
                    }
                    boolean gathered = wanted.getAsBoolean() && gather(context, task, wanted);
                    boolean refreshed = gathered || memory(context).getLong("at", 0) != previous;
                    MAIN.post(() -> {
                        if (download != task) return;
                        if (manual) updateStatus = refreshed ? "phone_lists_done" : "proxies_no_lists";
                        if (gathered) warmNext = 0;
                        if (manual) {
                            // Updating lists does not authorize direct probes of their servers.
                            stop();
                            tell();
                        } else ready(context, state);
                    });
                }, "public-lists").start();
            });
        }, "public-lists").start();
    }

    private static void ready(Context context, OpenNodes saved) {
        stop();
        tell();
        // Hundreds of short connections are too much for a data limit, and a new test says the same.
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        Network network = networks == null ? null : networks.getActiveNetwork();
        NetworkCapabilities caps = network == null ? null : networks.getNetworkCapabilities(network);
        long now = SystemClock.elapsedRealtime();
        if (!AutoRun.strangers(context) || !awake(context) || PhoneOptions.defer(context) || saved.hide || saved.tor() || Shield.doubled(context) || AutoRun.view().running()
            || tested != 0 && now - tested < TEST_AGAIN_MS
            || !CoreSession.eligible(caps, false)
            || !caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED)) return;
        tested = now;
        Object mine = turn = new Object();
        boolean others = AutoRun.strangers(context);
        new Thread(() -> {
            OpenNodes some = Look.Download.avoidDirect(context) ? OpenNodes.EMPTY : sample(context, saved, others);
            MAIN.post(() -> {
                if (turn != mine) return;
                if (some.nodes.isEmpty() || !awake(context) || AutoRun.view().running() || !AutoRun.strangers(context)
                        || saved.hide || saved.tor() || Shield.doubled(context) || PhoneOptions.defer(context)) {
                    turn = null;
                    tell();
                    return;
                }
                test(context, network, some);
            });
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
            turn = null;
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
        private final String network;   // in which this look began
        private Map<Long, Hosting.Row> before; // what was known about the hosting companies of the servers at its beginning
        private int counted = -1;
        private OpenNodes.Report lastReport;
        private boolean alive, whole, ended;

        Shown(Context context, OpenNodes tested) {
            this.context = context;
            this.tested = tested;
            network = Where.here(context);
        }

        /** For a check with whole(): it tells an answer from a page, so it says something about the hosting companies too. */
        Shown whole() {
            whole = true;
            return this;
        }

        /** The whole look so far, counted again from its beginning: a server may answer first and stop halfway later. */
        private void hosts(OpenNodes.Report report, boolean flush) {
            if (!whole || !alive || network == null || !network.equals(Where.here(context))) return;
            int size = report.delays.size() / 8 * 1000 + report.cuts.size(); // not after every single answer
            if (!flush && size == counted) return;
            counted = size;
            List<Long> numbers = new ArrayList<>();
            List<Hosting.Outcome> outcomes = new ArrayList<>();
            boolean some = false;
            for (Map.Entry<Integer, Integer> row : report.delays.entrySet()) {
                if (row.getKey() < 0 || row.getKey() >= tested.nodes.size()) continue;
                OpenNodes.Node node = tested.nodes.get(row.getKey());
                if (!tested.strangers.contains(node.key)) continue;
                numbers.add(Hosting.number(node.name));
                some |= numbers.get(numbers.size() - 1) != 0;
                outcomes.add(row.getValue() <= 0 ? Hosting.Outcome.SILENT
                    : report.cuts.contains(row.getKey()) ? Hosting.Outcome.FROZEN : Hosting.Outcome.OPENED);
            }
            if (!some) return;
            long now = System.currentTimeMillis() / 1000;
            if (before == null) before = Where.hosts(context, network, now);
            Where.hosts(context, network, Hosting.learn(before, numbers, outcomes, now));
        }

        void look(OpenNodes.Report report) {
            Map<String, String> batch = new LinkedHashMap<>();
            List<OpenNodes.Node> foundNodes = new ArrayList<>();
            List<String> foundCountries = new ArrayList<>();
            List<Integer> foundDelays = new ArrayList<>();
            for (Map.Entry<Integer, Integer> row : report.delays.entrySet()) {
                int at = row.getKey();
                if (at < 0 || at >= tested.nodes.size() || !told.add(at)) continue;
                OpenNodes.Node node = tested.nodes.get(at);
                int ms = row.getValue();
                if (ms > 0) alive = true;
                else silent.add(node.key);
                String place = report.places.get(at);
                if (ms > 0 && place != null && Flag.country(place) && tested.strangers.contains(node.key)) {
                    measured(node.key, ms);
                    foundNodes.add(node);
                    foundCountries.add(place);
                    foundDelays.add(ms);
                    batch.put(node.key, place);
                }
            }
            if (!foundNodes.isEmpty()) foundBatch(context, foundNodes, foundCountries, foundDelays);
            if (!batch.isEmpty()) seen(context, batch);
            lastReport = report;
            hosts(report, false);
        }

        /** Where nothing has answered, the network is to blame and not the servers. */
        void end() {
            if (ended) return;
            ended = true;
            if (lastReport != null) hosts(lastReport, true);
            if (alive && !silent.isEmpty()) Known.silent(context, silent);
        }
    }

    /** What the person has, what has worked before, and a few servers of every other country. */
    private static OpenNodes sample(Context context, OpenNodes saved, boolean others) {
        List<OpenNodes.Node> all = new ArrayList<>();
        Map<String, Integer> count = new HashMap<>();
        for (String code : AwayStore.of(context)) count.put(code, OF_COUNTRY); // nobody there is contacted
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
        OpenNodes own = AwayStore.left(context, AutoWay.candidates(saved, false)), strange = OpenNodes.strangers(all);
        return strange.nodes.isEmpty() ? own : merge(own, strange);
    }

    // ---- What was learned about the servers ----

    private static String seenOf(SharedPreferences memory, String id) {
        if (seenLoaded) return seenPlaces.get(id);
        String cached = seenPlaces.get(id);
        if (cached != null) return cached;
        String stored = memory.getString(id, null);
        if (stored != null) seenPlaces.put(id, stored);
        return stored;
    }

    /** The country that sites see through this server, or what its name says about it. Null when nobody knows. */
    public static String place(Context context, OpenNodes.Node node) {
        String seen = seenOf(memory(context), brief(node.key));
        if (seen != null) return seen;
        String key = Lang.t("language_code") + node.name;
        String code = named.get(key);
        if (code == null) {
            code = String.valueOf(Flag.code(node.name));
            named.put(key, code);
        }
        return code.equals("null") ? null : code;
    }

    public static void seen(Context context, String key, String country) {
        if (country != null) seen(context, java.util.Collections.singletonMap(key, country));
    }

    static void seen(Context context, Map<String, String> batch) {
        if (batch.isEmpty()) return;
        boolean changed = false;
        synchronized (seenPlaces) {
            for (Map.Entry<String, String> entry : batch.entrySet()) {
                String country = entry.getValue();
                if (country == null) continue;
                String id = brief(entry.getKey());
                if (!country.equals(seenPlaces.get(id))) {
                    seenPlaces.put(id, country);
                    changed = true;
                }
            }
        }
        if (!changed) return;
        bump();
        if (!seenSavePending.compareAndSet(false, true)) return;
        Context app = context.getApplicationContext();
        FILES.execute(() -> {
            seenSavePending.set(false);
            Map<String, String> snapshot;
            synchronized (seenPlaces) { snapshot = new LinkedHashMap<>(seenPlaces); }
            SharedPreferences memory = memory(app);
            SharedPreferences.Editor edit = memory.edit();
            for (String old : memory.getAll().keySet()) {
                if (old.length() == 16 && !snapshot.containsKey(old)) edit.remove(old);
            }
            for (Map.Entry<String, String> entry : snapshot.entrySet()) {
                edit.putString(entry.getKey(), entry.getValue());
            }
            edit.apply();
        });
    }

    public static void measured(String key, int ms) {
        Integer old = speeds.put(key, ms);
        if (old == null || old.intValue() != ms) bump();
    }

    private static SharedPreferences met(Context context) { return context.getSharedPreferences("met", Context.MODE_PRIVATE); }

    private static void note(Context context, String name, List<String> keys, int most) {
        if (keys.isEmpty()) return;
        Context app = context.getApplicationContext();
        List<String> copy = new ArrayList<>(keys);
        FILES.execute(() -> {
            synchronized (MET) {
                met(app).edit().putString(name, Pairs.remember(met(app).getString(name, ""), copy, most)).apply();
            }
        });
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
