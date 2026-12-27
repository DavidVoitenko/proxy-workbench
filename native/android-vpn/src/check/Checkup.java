// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.check;

import android.content.Context;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.RouteInfo;
import android.os.Handler;
import android.os.Looper;
import java.net.InetAddress;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.session.Exit;
import org.proxyworkbench.vpn.state.Json;
import org.proxyworkbench.vpn.state.Model;

/**
 * The three questions of the page "check the connection", one after the other, through the session that runs. The last
 * result stays on this phone. It has the country, the numbers and the time, and no address. Main thread only.
 */
public final class Checkup {
    public enum Stage { SPEED, CLEAN, LEAKS }

    /** The latest answers. A part is null until it is known. */
    public static final class Result {
        public SpeedTest speed;
        public AddressCheck.Clean clean;
        public AddressCheck.Leaks leaks;
        public long at;            // the clock of the phone, 0 while it is not finished
        public String country;     // of the server, or null
        private String key; // a part of the hash of the server
        private final Map<String, Object> raw = new LinkedHashMap<>();

        /** The answer about another server than the one in use says nothing about this connection. */
        public boolean here() {
            if (key == null || !possible()) return false;
            return TunnelService.alone() ? key.equals(ALONE) : TunnelService.lastKey() != null && TunnelService.lastKey().startsWith(key);
        }

        public boolean bad() {
            SpeedTest.Level level = speed == null ? null : speed.level();
            return level == SpeedTest.Level.SLOW || level == SpeedTest.Level.WEAK || clean != null && clean.verdict == AddressCheck.Clean.Verdict.LISTED
                || leaks != null && leaks.verdict == AddressCheck.Leaks.Verdict.OPEN;
        }

        private void put(Stage stage, Map<String, Object> answer) {
            switch (stage) {
                case SPEED: speed = new SpeedTest(answer); break;
                case CLEAN: clean = new AddressCheck.Clean(answer); break;
                default: leaks = new AddressCheck.Leaks(answer);
            }
            raw.put(stage.name(), answer);
        }
    }

    // A core that says nothing for so long is silent. It needs 10 and twice 14 seconds itself.
    private static final long[] PATIENCE_MS = {14_000, 16_000, 16_000};
    private static final int RATES = 60;
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static final ExecutorService FILES = Executors.newSingleThreadExecutor(work -> new Thread(work, "checkup-store"));
    private static final String ALONE = "alone", FILE = "checkup", LAST = "last", RATE = "rate:";
    private static final Map<String, Double> rateCache = Collections.synchronizedMap(new LinkedHashMap<String, Double>(16, 0.75f, true) {
        @Override protected boolean removeEldestEntry(Map.Entry<String, Double> eldest) { return size() > RATES; }
    });
    private static volatile boolean ratesLoaded;

    public static Runnable changed;            // of the page while it is open
    private static Result result;       // running or finished
    private static Stage stage;         // null at rest
    private static SpeedTest live;      // the latest step of the speed
    private static boolean broken;      // the connection has changed on the way
    private static int turn;
    private static Runnable limit;

    private Checkup() { }

    public static Stage stage() { return stage; }
    public static SpeedTest live() { return live; }
    public static boolean broken() { return broken; }
    /** The page has said it. */
    public static void seen() { broken = false; }

    private static SharedPreferences memory(Context context) { return context.getSharedPreferences(FILE, Context.MODE_PRIVATE); }

    /** The one that runs now, or the last one, or null. */
    public static Result result(Context context) {
        if (result != null) return result;
        String saved = memory(context).getString(LAST, null);
        if (saved == null) return null;
        try {
            Map<String, Object> document = Json.read(saved);
            Result old = new Result();
            for (Stage part : Stage.values()) if (document.get(part.name()) != null) old.put(part, Json.object(document.get(part.name())));
            old.at = Json.number(document, "at");
            old.key = Json.string(document, "server");
            old.country = document.get("country") == null ? null : Json.string(document, "country");
            return result = old;
        } catch (RuntimeException older) { // of another version of the app
            memory(context).edit().remove(LAST).apply();
            return null;
        }
    }

    /** Only while a server or the way without one works. */
    public static boolean possible() { return TunnelService.openSession() && TunnelService.health.good(); }

    public static void start(MainActivity app) {
        stop();
        broken = false;
        boolean alone = TunnelService.alone();
        if (!possible() || TunnelService.lastKey() == null && !alone) return;
        result = new Result();
        result.country = alone || TunnelService.exit == null ? null : TunnelService.exit.country; // seen through the server, never its title
        result.key = alone ? ALONE : TunnelService.lastKey().substring(0, 16);
        ask(app.getApplicationContext(), Model.everything(app), Stage.SPEED);
    }

    /** The person leaves the page or the connection ends. What has come so far is no result. */
    public static void stop() {
        turn++;
        if (limit != null) MAIN.removeCallbacks(limit);
        limit = null;
        live = null;
        if (stage == null) return;
        TunnelService.examine(turn, "stop", answer -> { });
        stage = null;
        result = null;  // the last finished one is in the file
    }

    private static void tell() { if (changed != null) changed.run(); }

    private static void ask(Context context, boolean everything, Stage next) {
        int mine = ++turn;
        stage = next;
        live = null;
        limit = () -> { if (mine == turn) answered(context, everything, next, new LinkedHashMap<>()); };
        MAIN.postDelayed(limit, PATIENCE_MS[next.ordinal()]);
        Map<String, Object> own = new LinkedHashMap<>();
        own.put("own", true);
        if (next == Stage.CLEAN && bare()) { // the address of the person goes to no service
            MAIN.post(() -> { if (mine == turn) answered(context, everything, next, own); });
        } else if (!TunnelService.examine(mine, next == Stage.SPEED ? "speed" : next == Stage.CLEAN ? "clean" : "leaks", text -> {
            if (mine != turn) return;
            Map<String, Object> answer;
            try { answer = Json.read(text); }
            catch (RuntimeException invalid) { return; }
            if (!Long.valueOf(mine).equals(answer.get("id"))) return;
            if (next == Stage.SPEED) {
                live = new SpeedTest(answer);
                if (!live.done()) {
                    tell();
                    return;
                }
            }
            answered(context, everything, next, answer);
        })) interrupted(context);
        else tell();
    }

    /** Sites see the phone itself: there is no server, or it shares the address of the phone. */
    private static boolean bare() {
        Exit exit = TunnelService.exit;
        return TunnelService.alone() || exit != null && Boolean.FALSE.equals(exit.hidden);
    }

    /** The connection has ended or has moved to another server, so the parts would describe two of them. */
    static void interrupted(Context context) {
        stop();
        broken = true;
        result(context);
        tell();
    }

    /** Called with every change of the session. */
    public static void watch(MainActivity app) {
        if (stage != null && !result.here()) interrupted(app);
    }

    private static void answered(Context context, boolean everything, Stage part, Map<String, Object> answer) {
        MAIN.removeCallbacks(limit);
        Map<String, Object> known = new LinkedHashMap<>(answer);
        known.remove("id");
        known.remove("kind");
        if (part == Stage.LEAKS) {
            known.put("everything", everything);
            known.put(TunnelService.onlyApps() ? "inside" : "apart", (long) TunnelService.apart());
            if (bare()) known.put("own", true); // the address is no secret, so seeing it is no leak
            Boolean routes = routes(context, false);
            if (routes != null) known.put("routes", routes);
        }
        result.put(part, known);
        if (part == Stage.SPEED && result.speed.down > 0 && !TunnelService.alone()) rate(context, result.key, result.speed.down);
        if (part != Stage.LEAKS) {
            ask(context, everything, Stage.values()[part.ordinal() + 1]);
            return;
        }
        stage = null;
        live = null;
        turn++;
        if (result.clean != null && result.clean.country != null) result.country = result.clean.country;
        result.at = System.currentTimeMillis();
        Map<String, Object> document = new LinkedHashMap<>(result.raw);
        document.put("at", result.at);
        document.put("server", result.key);
        if (result.country != null) document.put("country", result.country);
        String saved = Json.text(document);
        Context appCtx = context.getApplicationContext();
        FILES.execute(() -> memory(appCtx).edit().putString(LAST, saved).apply());
        tell();
    }

    /**
     * Whether Android itself sends every public address into this VPN, of both kinds. It is what no request can prove. Null
     * when Android does not tell.
     */
    public static Boolean routes(Context context, boolean requireReady) {
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        try {
            for (Network network : networks.getAllNetworks()) {
                if (requireReady) {
                    NetworkCapabilities caps = networks.getNetworkCapabilities(network);
                    if (caps == null || !caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)
                            || !caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)) continue;
                }
                LinkProperties link = networks.getLinkProperties(network);
                boolean ours = false;
                if (link != null) for (LinkAddress address : link.getLinkAddresses()) ours |= address.getAddress().getHostAddress().equals("198.18.0.1");
                if (!ours) continue;
                for (String some : new String[]{"1.1.1.1", "8.8.8.8", "203.0.113.1", "2606:4700:4700::1111", "2001:4860:4860::8888"}) {
                    boolean inside = false;
                    for (RouteInfo route : link.getRoutes()) inside |= route.matches(InetAddress.getByName(some)); // no name, so nothing is asked
                    if (!inside) return false;
                }
                return true;
            }
        } catch (java.io.IOException | RuntimeException silent) { /* not known */ }
        return null;
    }

    // ---- The measured speed of a server, for the list of servers ----

    private static void rate(Context context, String brief, double megabits) {
        rateCache.put(brief, megabits);
        Context appCtx = context.getApplicationContext();
        FILES.execute(() -> {
            SharedPreferences memory = memory(appCtx);
            SharedPreferences.Editor edit = memory.edit();
            Map<String, ?> all = memory.getAll();
            if (all.size() > RATES) for (String old : all.keySet()) if (old.startsWith(RATE)) edit.remove(old);
            edit.putFloat(RATE + brief, (float) megabits).apply();
        });
    }

    /** Megabits per second that this phone has got through a server, or 0. */
    public static double rate(Context context, String key) {
        String brief = key.substring(0, 16);
        Double cached = rateCache.get(brief);
        if (cached != null) return cached;
        if (!ratesLoaded) {
            ratesLoaded = true;
            Map<String, ?> all = memory(context).getAll();
            for (Map.Entry<String, ?> entry : all.entrySet()) {
                if (entry.getKey().startsWith(RATE) && entry.getValue() instanceof Float) {
                    rateCache.put(entry.getKey().substring(RATE.length()), ((Float) entry.getValue()).doubleValue());
                }
            }
            cached = rateCache.get(brief);
            if (cached != null) return cached;
        }
        return 0;
    }

    /** "Delete all keys" leaves nothing behind. */
    public static void cleared(Context context) {
        rateCache.clear();
        ratesLoaded = false;
        MAIN.post(() -> {
            stop();
            result = null;
        });
        Context appCtx = context.getApplicationContext();
        FILES.execute(() -> memory(appCtx).edit().clear().apply());
    }
}
