// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import org.proxyworkbench.vpn.PhoneOptions;

import android.app.Activity;
import android.app.Application;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import java.lang.ref.WeakReference;
import java.security.MessageDigest;
import java.util.HashSet;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import org.proxyworkbench.vpn.search.AutoWay.Way;
import org.proxyworkbench.vpn.AutoNetWatch;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.PauseAlarm;
import org.proxyworkbench.vpn.QuickTile;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.Widget;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.check.Safety;
import org.proxyworkbench.vpn.check.ServiceDesk;
import org.proxyworkbench.vpn.check.Services;
import org.proxyworkbench.vpn.check.SiteCheck;
import org.proxyworkbench.vpn.screens.WhyScreen;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.OpenStore;
import org.proxyworkbench.vpn.servers.Pool;
import org.proxyworkbench.vpn.session.Beside;
import org.proxyworkbench.vpn.session.CoreSession;
import org.proxyworkbench.vpn.session.Exit;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.session.PowerBudget;
import org.proxyworkbench.vpn.session.Recovery;
import org.proxyworkbench.vpn.state.Calls;
import org.proxyworkbench.vpn.state.Events;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Progress;
import org.proxyworkbench.vpn.state.Rotate;
import org.proxyworkbench.vpn.state.Trouble;
import org.proxyworkbench.vpn.ui.Ui;

/** The process owns the search. Only the current window can save a choice or ask for VPN permission. */
public final class AutoRun implements AutoWay.Phone, Application.ActivityLifecycleCallbacks {
    private static final AutoRun RUN = new AutoRun();
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Runnable pulse = this::update;
    private WeakReference<MainActivity> window = new WeakReference<>(null);
    private Application context;
    private AutoWay search = new AutoWay(this);
    private OpenStore saved;
    private Way applied, pendingWay;
    private OpenNodes pending, candidates;
    private volatile Look.Download downloading, warping;
    private Way firstWay;           // that the person has asked for, for the search that begins now
    private Learned.Memory learned = Learned.Memory.NONE; // of this network
    private boolean hungry;         // every server that is here has been tested, and the search waits for the lists on their way
    private boolean furthest;       // no list is left that could bring others
    private boolean heard;          // a server of the present test has answered
    private static final long LISTS_LATER_MS = 3_000; // so long the servers that are here have the line for themselves
    private Runnable listsLater = () -> { };
    private int wave;               // zero for the first public wave, incremented after a silent wave
    private Queue.Sight sight = Queue.Sight.NOTHING; // what this network was seen to close
    private CoreSession checking;
    private Object sorting;         // of the test whose servers are being put in order
    private int done, total;
    private boolean refreshing, ownsSession, stopOnGrant;
    private boolean disconnectOnStop = true;
    private long paused, waited;
    private OpenNodes origin;       // the choice before a search that has found nothing yet
    private static final int MAX_TRACKED = 2_048, MAX_SMALL = 256, MAX_ASKED_COUNTRIES = 32, MAX_ASKED_KEYS = 1_000;
    private final Set<String> tried = new HashSet<>(); // strangers' servers of this search, so that a dead one is not taken again
    private final Set<String> worn = new HashSet<>(); // halves of pairs that the person did not want to keep
    private final Set<String> silent = new HashSet<>(); // and those that have not answered in a test of this round
    private boolean sought;         // this search looks for a server with which the ticked services work
    private String site;            // one that the wanted server has to open, for this search alone
    private Trouble.Reason unmet;   // that search was in vain, and the connection before goes on
    private final Set<String> dead = new HashSet<>();   // strangers' servers that have not answered in this search at all
    private String previous, previousPick, missed; // the country and the pin before a move, and the country of a move in vain
    private boolean doubt;          // a server was refused in this search, because the address always has to be hidden
    private Events.Why cause = Events.Why.SILENT; // why the next server is another one, for the list "What happened"
    private boolean barred;         // sites have seen a country behind a server of this search that the person has left out, see Away
    private boolean leaving;        // the connection has turned out to lead through such a country, and this search looks for another
    private String carrier;         // the key of the server in use when this search began
    private boolean choosing;       // the page with the countries is open, and the next switch may change everything
    private String awayAsked;       // the connection for which that was in vain, so nobody asks again and again
    private String awayNotice;      // the server about which a notice says so, or null
    private Previous former, last;  // the server in use when a change by hand began, and the one that the button returns to
    private Previous returning;     // that button was pressed: nothing but this server is tried
    private boolean returnAsked;    // and it has had its one turn
    private boolean alone;          // before this change the person wanted one own server only. A country said since then hides that
    private long silentAt;          // when the previous server was found silent
    private static final Set<String> WAITS = java.util.Collections.synchronizedSet(new HashSet<>()); // own servers in doubt about which the person has said "Wait"
    private boolean mute;           // two servers are wanted, and none of the person answers as one of them
    private boolean pressed, kept;  // the person has asked for this search, and it has left the pair of servers as it was
    private final Progress progress = new Progress();
    private static final long EXIT_MS = 6_000, PROOF_MS = 8_000; // so long a chosen country and a hidden address wait for the proof
    private boolean told;           // a notice says that no server answers and the traffic is closed
    private boolean hid;            // sites see a server, or did until it was lost
    private String hider;           // key of the server that was proven to hide the address
    private boolean denied;         // the server in use now works and leads elsewhere, or shows the address
    private boolean wished, calls, callsMissed; // a server for calls is looked for: from the button, now, and in vain
    private long callsEnd;
    private static final long CALLS_MS = 7_000, CALLS_LIMIT_MS = 60_000; // for the answer of one server, and for the whole search
    private boolean gamesWished, games, gamesMissed; // a server with the lowest UDP answer time for games
    private boolean taskWished, taskSearch, taskMissed; // a server chosen for the person's selected task
    private boolean autoRotating, rotateAborted, upgrading;
    private Network upgradedNet;
    private final Runnable upgradeTick = this::beginUpgrade;
    private static final long UPGRADE_MS = 10_000L, UNCHECKED_WAIT_MS = 1_500L;
    private java.util.function.Consumer<Rotate.Outcome> rotateFinish;
    private String gamesOriginKey;
    private int gamesOriginUdp, gamesOriginLoss = -1, gamesSampled;
    private long gamesEnd;
    private final Set<String> bare = new HashSet<>(); // servers of this search through which sites see the phone itself
    // The network that has been asked whether only approved sites open in it.
    private static final long JUDGED_MS = 30 * 60_000L, FRESH_MS = 60_000; // for ReserveKeeper, and for a search
    private static final long CUT_MS = 10_000; // for a server with whole connections, when only others have answered
    private static final int WAVE = 256, SMALL = 64; // servers of one test. More would only wait in it, and with a data limit fewer go first
    // While a detour around such limits carries the traffic: looks whether they have ended, the second one that has to
    // agree, the pause after a return in vain, and how long the screen may be off before nobody looks any more.
    private static final long PEEK_MS = PowerBudget.PEEK_AWAKE_MS, TWICE_MS = 15_000, NO_RETURN_MS = 900_000, ASLEEP_MS = PowerBudget.PEEK_ASLEEP_MS;
    private static final long AGAIN_MS = 90 * 60_000L; // covers an hourly shutdown plus margin before stopping automatic retries
    private static final long SETTLED_MS = 6_000; // so long Android may need to find the sign-in page of a new network
    private final Runnable peek = this::peek;
    private long awake;             // when the screen was last seen on
    private boolean agreed;         // the last look has said that the limits are over
    private Way originWay;          // the way of `origin`
    private Health present;         // of the connection that goes on while a better way is tried, for the pages
    private Exit presentExit;
    private Look looking;
    private long failedAt;          // when the last search has ended in vain, or 0
    private long wrong;             // offset() when the date was found wrong, or before
    private Network judged;
    private Network signIn;         // the last one whose own page the person has been told about
    private ConnectivityManager.NetworkCallback watcher; // after a search in vain
    private Runnable settleNetwork;
    private boolean visible, chance; // a page of the app is open, and the network has changed since the failure
    private boolean over;           // the session of that search has ended, so any other one is of the person's making
    private long judgedAt;
    private boolean closed;
    // ---- One country: servers that have shown it before, then a portion of those that claim it or say nothing ----
    private String hunted;          // the country, or null while the fastest server of all is looked for
    private int stage;              // of that hunt
    private boolean widened;        // nobody who names the country has answered, so those that name none are asked
    private int counted, all;       // the last numbers of that hunt. They stay while the next servers are being prepared
    private boolean reading;        // the lists are on their way, and nothing can be tested before
    private String tapped, avoid;   // keys: the server that the person has tapped, and the one that has to be replaced
    private String vain, ended;     // the country of a hunt in vain, after which the connection before goes on, and why it was
    private String shown;           // the last server whose country was remembered
    private static final long ASKED_MS = 30 * 60_000L, READ_MS = 20_000, MORE_MS = 1_500;
    private static final java.util.Map<String, Set<String>> ASKED = new java.util.LinkedHashMap<String, Set<String>>(16, 0.75f, true) {
        @Override protected boolean removeEldestEntry(Map.Entry<String, Set<String>> eldest) { return size() > MAX_ASKED_COUNTRIES; }
    }; // by country: silent or elsewhere, so the next search goes on behind them
    private static Network askedIn;
    private static long askedAt;

    private static void addBounded(Set<String> target, String value, int limit) {
        if (value == null) return;
        if (target.size() >= limit && !target.contains(value)) target.clear();
        target.add(value);
    }

    private AutoRun() { }

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences("screen", Context.MODE_PRIVATE);
    }

    public static boolean asked(Context context) { return prefs(context).contains("strangers"); }

    public static boolean strangers(Context context) { return prefs(context).getBoolean("strangers", false); }

    public static void strangers(Context context, boolean allowed) {
        prefs(context).edit().putBoolean("strangers", allowed).apply();
        if (allowed) {
            Known.armWarm();
            MainActivity app = RUN.activity();
            if (app != null && !RUN.active() && !RUN.search.running()) {
                Context appCtx = app.getApplicationContext();
                OpenNodes state = app.state();
                RUN.main.post(() -> Known.warm(appCtx, state));
            }
        } else {
            Safety.revoked(context);
            ReserveKeeper.stop();
            Known.stop();
        }
        if (!allowed && RUN.active()) {
            RUN.cancelDownload();
            RUN.candidates = null;
            RUN.search.refused();
            RUN.refresh();
        }
    }

    /** WARP or Tor is not wanted any more. A session or a search that uses it ends, and it does not start again by itself. */
    public static void withdrawn(MainActivity app) {
        RUN.window = new WeakReference<>(app);
        if (RUN.active()) RUN.search.refused();
        OpenNodes state = app.state();
        if (Shield.level(app) == Shield.Level.SEALED && !Warp.accepted(app)) {
            if (TunnelService.openSession()) app.disconnect();
            Shield.resetToOne(app, state);
        }
        if (state.service != null && !(state.tor() ? Tor.on(app) : Warp.accepted(app))) {
            // The service closes the session, and must not go on with the next choice meanwhile.
            if (TunnelService.openSession()) app.disconnect();
            try {
                app.store = OpenStore.save(app, app.store, state.choose(state.nodes.isEmpty() ? OpenNodes.Mode.ALONE : OpenNodes.Mode.AUTO, null));
                if (RUN.saved != null) RUN.saved = app.store;
            } catch (Exception full) { /* TunnelService.again() does not start it either */ }
        }
        RUN.refresh();
    }

    /** Why the server in use is another one than before. Without a search the last one has fallen silent. */
    public static Events.Why cause() { return RUN.cause; }

    /** The list has the new server with its reason. The next change is another matter, unless a search still looks. */
    public static void told() { if (!RUN.search.running()) RUN.cause = Events.Why.SILENT; }

    /** The search looks for something that not every server can do. */
    public static boolean wished() { return RUN.saved != null && RUN.wish() != null; }

    public static AutoWay view() { return RUN.search; }
    static int done() { return RUN.done; }
    static int total() { return RUN.total; }
    public static Progress progress() { return RUN.progress; }

    /** The detour that still carries the traffic, or null. Trying a better way is not the business of the person. */
    public static Health present() { return RUN.search.quiet() ? RUN.present : null; }
    public static Exit presentExit() { return RUN.presentExit == TunnelService.exit ? RUN.presentExit : null; }

    // ---- The country ----

    /** Two letters, or null for the fastest server of all. */
    public static String country(Context context) { return prefs(context).getString("country", null); }

    /** A country that was chosen in vain while the connection before goes on. The choice is the previous one again. */
    public static String missed() { return RUN.missed; }

    /** Another pair of servers was looked for in vain, and the one before goes on. */
    public static boolean kept() { return RUN.kept; }

    /** Remembered. What runs moves there at once, otherwise the next search uses it. */
    public static void choose(MainActivity app, String code) {
        RUN.tapped = RUN.avoid = null;
        choose(app, code, false);
    }

    /**
     * Looks for a server of this country now, whatever runs. What works goes on until the new one has shown its country.
     * `first`: the key of a server to try before all others, or null. `other`: any server but the present one.
     */
    public static void hunt(MainActivity app, String code, String first, boolean other) {
        OpenNodes state = app.state();
        RUN.tapped = first;
        if (first != null && strangers(app)) Safety.agree(); // the tap on that server is the answer to the question before one of a stranger
        RUN.avoid = other ? (state.mode == OpenNodes.Mode.PICKED ? state.picked : TunnelService.lastKey()) : null;
        if (RUN.avoid != null) RUN.wear(state, RUN.avoid);
        choose(app, code, true);
    }

    /** The country whose lists are being read for a search, or null. */
    public static String reading() { return RUN.reading && RUN.search.running() ? RUN.hunted : null; }

    /** Why the last search in this country has ended without a server, whether another connection goes on or not. Null when it has not. */
    public static String vain(Context context, String code) {
        if (RUN.search.running()) return null;
        if (code.equals(RUN.vain)) return RUN.ended;
        return code.equals(country(context)) && !RUN.search.reason().isEmpty() ? RUN.search.reason() : null;
    }

    /** The connection leads there already: the country becomes the choice, and nothing moves. */
    public static void stay(MainActivity app, String code) {
        OpenNodes state = app.state();
        if (state.mode != OpenNodes.Mode.PICKED) { // the core may go on to an own server in another country
            hunt(app, code, null, false);
            return;
        }
        prefs(app).edit().putString("country", code).putString("auto_pick", brief(state.picked)).apply();
        RUN.missed = RUN.vain = null;
        RUN.refresh();
    }

    /** How many servers the search in a country has asked in this step, and of how many. */
    public static int counted() { return RUN.counted; }
    public static int all() { return RUN.all; }

    /** Whether that search has gone on to servers that name no country. */
    public static boolean widened() { return RUN.widened; }

    // ---- More servers of a country beside a connection ----

    private Object extending;       // the present look, or null
    private CoreSession extra;
    private volatile Look.Download extraDownload;
    private String extraOf;         // the last country with such a look
    private int extraDone, extraTotal;
    private boolean extraEnded;     // everybody who names this country has been asked

    /** Whether the page may ask further servers of a country beside the connection. Two servers in a row are found by their own search. */
    public static boolean more(Context context, String code) {
        return strangers(context) && !Shield.doubled(context) && !RUN.search.running() && !(RUN.extraEnded && code.equals(RUN.extraOf));
    }

    /** The numbers of that look, or null while there is none in this country. */
    public static int[] extra(String code) { return RUN.extending != null && code.equals(RUN.extraOf) ? new int[]{RUN.extraDone, RUN.extraTotal} : null; }

    /** Asks further servers that name this country. The connection goes on and does not move: who answers stands on the page then. */
    public static void extend(Context context, String code) { RUN.extend(code, context.getApplicationContext()); }

    /** Nobody looks at that page any more. */
    public static void enough() {
        RUN.extending = null;
        if (RUN.extraDownload != null) RUN.extraDownload.cancel();
        RUN.extraDownload = null;
        if (RUN.extra != null) RUN.extra.cancel();
        RUN.extra = null;
    }

    private void extend(String code, Context context) {
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        Network network = networks.getActiveNetwork();
        if (extending != null || !more(context, code) || !CoreSession.current(networks, network, false)) return;
        Object mine = extending = new Object();
        extraOf = code;
        extraEnded = false;
        extraDone = extraTotal = 0;
        Set<String> skip = new HashSet<>(ASKED.getOrDefault(code, java.util.Collections.emptySet()));
        skip.addAll(silent);
        Queue.Sight seen = sight;
        int most = ReserveKeeper.metered(context) ? SMALL : Known.PORTION;
        OpenNodes state = saved == null ? OpenNodes.EMPTY : saved.state;
        new Thread(() -> {
            if (Known.knownCount(context, code) < Known.FEW_COUNTRY && strangers(context)) {
                Look.Download task = extraDownload = new Look.Download(context, state, READ_MS, null).automatic();
                if (TunnelService.openSession() && TunnelService.health.state == Health.State.CONNECTED && state.index() >= 0)
                    task.through(state.nodes.get(state.index()), state.hide);
                try {
                    Known.fetchCountry(context, code, task, () -> extending == mine && strangers(context));
                } finally {
                    if (extraDownload == task) extraDownload = null;
                }
            }
            for (OpenNodes.Node node : Known.proven(context, code)) skip.add(node.key);
            OpenNodes list = OpenNodes.strangers(Known.there(context, code, most, node -> skip.contains(node.key), seen, true, false));
            main.post(() -> {
                if (extending != mine) return;
                if (list.nodes.isEmpty() || search.running()) {
                    extraEnded = list.nodes.isEmpty();
                    extending = null;
                } else ask(context, code, list, network, mine);
                refresh();
            });
        }, "more-servers").start();
        refresh();
    }

    private void ask(Context context, String code, OpenNodes list, Network network, Object mine) {
        extraTotal = list.nodes.size();
        Known.Shown shown = new Known.Shown(context, list);
        Set<String> gone = ASKED.computeIfAbsent(code, key -> new HashSet<>());
        CoreSession run = extra = new CoreSession(context, list, null, network, SystemClock.elapsedRealtime() + 110_000, report -> {
            if (extending != mine) return;
            extraDone = report.delays.size();
            shown.look(report);
            for (int at : report.delays.keySet()) if (at < list.nodes.size() && !report.stands(at, code)) addBounded(gone, list.nodes.get(at).key, MAX_ASKED_KEYS);
            if (Known.finds().in(code, System.currentTimeMillis()).size() >= Finds.OF_COUNTRY) enough(); // the page shows no more
            refresh();
        }, null, result -> {
            if (extending != mine) return;
            shown.end();
            extending = null;
            extra = null;
            refresh();
        });
        Map<String, Object> question = ServiceDesk.catalog(context).question(java.util.Collections.emptySet());
        question.put("Proof", true);
        run.needs(question);
        run.places();
        new Thread(run, "more-servers").start();
    }

    /** The country that a search looks for now, or null. */
    static String hunted() { return RUN.search.running() ? RUN.hunted : null; }

    /** Servers that were asked for this country in the last searches and are silent or stand elsewhere. */
    public static int asked(String code) { return ASKED.containsKey(code) ? ASKED.get(code).size() : 0; }

    private static void choose(MainActivity app, String code, boolean now) {
        if (RUN.active()) RUN.adopt(app);
        if (RUN.search.moving()) RUN.back(); // the last country had no time to answer
        RUN.site = null;
        RUN.unmet = null;
        String before = country(app);
        SharedPreferences.Editor edit = prefs(app).edit().putString("country", code);
        // "Only this server" was said before, and the country is said now.
        OpenNodes state = app.state();
        RUN.alone = pinnedByHand(app, state);
        if (state.mode == OpenNodes.Mode.PICKED && !state.strangers.contains(state.picked)) edit.putString("auto_pick", brief(state.picked));
        edit.apply();
        RUN.missed = null;
        if (now || RUN.search.running() || TunnelService.openSession()) RUN.begin(app, strangers(app), before, false);
        else RUN.refresh();
        RUN.alone = false;
    }

    // ---- AI services ----

    /** The ticked ones, which the next server has to serve. A search for them in vain, or a tick alone, asks nothing of a later one. */
    static Set<String> needed(Context context, OpenNodes state) {
        if (RUN.returning != null) return java.util.Collections.emptySet(); // it only has to work as it did a moment ago
        Set<String> wanted = pinnedByHand(context, state) || prefs(context).getBoolean("services_rest", false) ? java.util.Collections.emptySet() : ServiceDesk.wanted(context);
        if (wanted.isEmpty() && TaskStore.get(context) == Task.Kind.AI && !pinnedByHand(context, state) && !prefs(context).getBoolean("services_rest", false)) {
            wanted = new java.util.LinkedHashSet<>(ServiceDesk.catalog(context).ids());
        }
        if (!wanted.isEmpty()) wanted.removeIf(state::past); // goes past every server, so none has to open it
        if (RUN.site == null) return wanted;
        wanted = new java.util.LinkedHashSet<>(wanted);
        wanted.add(RUN.site);
        return wanted;
    }

    /** What no server could do, while the connection before goes on, or null. */
    public static Trouble.Reason unmet() {
        // This one is only an answer to a button, so it does not stay for the whole connection.
        if (RUN.unmet == Trouble.Reason.PREVIOUS_SILENT && SystemClock.elapsedRealtime() - RUN.silentAt >= Previous.LIMIT_MS) RUN.unmet = null;
        return RUN.unmet;
    }

    /** The site of the last search for one. */
    public static String site() { return RUN.site; }

    /** Only a tick. It counts from the next search that the person starts. */
    public static void need(MainActivity app, String id, boolean on) {
        ServiceDesk.tick(app, id, on);
        RUN.unmet = null;
        if (TunnelService.openSession() || RUN.search.running()) prefs(app).edit().putBoolean("services_rest", true).apply();
        RUN.refresh();
    }

    /** Looks for a server with which all ticked ones work. What runs goes on until one is found. */
    public static void seek(MainActivity app) {
        prefs(app).edit().remove("services_rest").apply();
        seek(app, null);
    }

    /** With `site`: for a server through which it opens. */
    public static void seek(MainActivity app, String site) {
        if (RUN.active()) RUN.adopt(app);
        if (RUN.search.moving()) RUN.back();
        SharedPreferences.Editor edit = prefs(app).edit();
        OpenNodes state = app.state(); // as with a country, this says more than "only this server" before
        RUN.alone = pinnedByHand(app, state);
        if (state.mode == OpenNodes.Mode.PICKED && !state.strangers.contains(state.picked)) edit.putString("auto_pick", brief(state.picked));
        edit.apply();
        RUN.missed = null;
        RUN.unmet = null;
        RUN.site = site;
        RUN.begin(app, strangers(app), country(app), true);
    }

    /** The person wants just one own server, which says more than a country. choose() ends that. */
    public static boolean pinnedByHand(Context context, OpenNodes state) {
        return state.mode == OpenNodes.Mode.PICKED && !state.strangers.contains(state.picked)
            && !brief(state.picked).equals(prefs(context).getString("auto_pick", null));
    }

    public static String wanted(Context context, OpenNodes state) { return pinnedByHand(context, state) ? null : country(context); }

    /**
     * Another server, one through which datagrams come back, as calls and games need them. When none of those tested in a minute
     * does, the present connection goes on and callsMissed() is true.
     */
    public static void forCalls(MainActivity app) {
        if (!TunnelService.openSession() || !TunnelService.health.good() || app.starting()) return;
        RUN.wished = true;
        RUN.begin(app, strangers(app), country(app), false);
        RUN.wished = false;
    }

    public static boolean callsMissed() { return RUN.callsMissed; }

    /**
     * Looks for a server with the lowest UDP answer time, comparing several good servers before switching.
     * The present connection goes on until a better one is found, and stays when none is better.
     */
    public static void forGames(MainActivity app) {
        if (!TunnelService.openSession() || !TunnelService.health.good() || app.starting()) return;
        if (Shield.doubled(app)) {
            app.say(Lang.t(Shield.sealed(app) ? "seal_games" : "games_two_servers"), Ui.WAIT);
            return;
        }
        RUN.gamesWished = true;
        RUN.begin(app, strangers(app), country(app), false);
        RUN.gamesWished = false;
    }

    public static boolean gamesRunning() { return RUN.games && RUN.search.running(); }
    public static boolean gamesMissed() { return RUN.gamesMissed; }
    public static int gamesSampled() { return RUN.gamesSampled; }

    /** Saves the chosen task and, when connected, looks for a better server without breaking the present connection. */
    public static void forTask(MainActivity app, Task.Kind kind) {
        Task.Kind next = kind == null ? Task.Kind.ANY : kind;
        TaskStore.set(app, next);
        RUN.taskMissed = false;
        if (next == Task.Kind.ANY || !TunnelService.openSession() || !TunnelService.health.good() || app.starting() || TunnelService.alone()) {
            RUN.refresh();
            return;
        }
        if (next == Task.Kind.AI) {
            seek(app);
            return;
        }
        RUN.taskWished = true;
        RUN.begin(app, strangers(app), country(app), false);
        RUN.taskWished = false;
    }

    public static boolean taskRunning() { return RUN.taskSearch && RUN.search.running(); }

    /** No server fits the chosen task: the search has found none, or the present connection had to do without one. */
    public static boolean taskMissed(Context context) {
        return TaskStore.get(context).measured() && !taskRunning()
            && (RUN.taskMissed || TunnelService.openSession() && TunnelService.health.taskMissed);
    }

    /** The servers of the chosen country, or all of them without a choice. */
    private OpenNodes there(OpenNodes list) {
        OpenNodes allowed = Away.without(Known.welcome(context, list), away(), node -> Known.place(context, node));
        if (Safety.checkedOnly(context) || upgrading) allowed = Verify.filterChecked(allowed, true);
        String wanted = Shield.doubled(context) ? null : wanted(context, saved.state); // a pair has a first server elsewhere
        return wanted == null && bare.isEmpty() && avoid == null && !Safety.any(context) ? allowed
            : allowed.only(node -> !bare.contains(node.key) && !node.key.equals(avoid) && !(list.strangers.contains(node.key) && Safety.bad(context, node)) && (wanted == null || wanted.equals(Known.place(context, node))));
    }

    // ---- Back to the server before a change by hand ----

    /** Milliseconds for which the page and the notification still offer the previous server, or 0. */
    public static long previousLeft(Context context) {
        Previous last = RUN.last;
        long now = SystemClock.elapsedRealtime();
        if (last == null) return 0;
        if (last.left(now) == 0) {
            RUN.last = null;
            return 0;
        }
        return !RUN.search.running() && TunnelService.health.state == Health.State.CONNECTED && last.offered(TunnelService.lastKey(), now) && RUN.fits(context, last) ? last.left(now) : 0;
    }

    /** What the person has chosen meanwhile counts more than a way back: the protection, the consent and the countries. */
    private boolean fits(Context context, Previous last) {
        if (!last.stranger() && (saved == null || saved.state.nodes.stream().noneMatch(node -> node.key.equals(last.node.key)))) return false; // deleted since then
        return !Shield.doubled(context) && !AwayStore.closed(context, Known.place(context, last.node))
            && !Safety.bad(context, last.node) && (!last.stranger() || strangers(context)) && !Known.welcome(context, last.list).nodes.isEmpty() && (!Safety.checkedOnly(context) || Verify.checked(last.node));
    }

    /** The button. The server is asked first, and the connection of now goes on until it has opened a page. From the page and from the notification. */
    public static void goBack(Context context) {
        if (previousLeft(context) == 0 || !TunnelService.openSession() || TunnelService.starting()) return;
        MainActivity app = RUN.activity();
        OpenStore store = app == null ? null : app.store;
        if (store == null) try { store = OpenStore.load(context); }
        catch (Exception unreadable) { return; }
        RUN.goBack((Application) context.getApplicationContext(), store);
    }

    private void goBack(Application owner, OpenStore store) {
        Previous wanted = last;
        beside(owner, store);
        avoid = null;
        worn.clear();
        returning = wanted;
        returnAsked = false;
        last = null;
        cause = Events.Why.HAND;
        if (wanted.stranger()) Safety.agree(); // the tap is the answer to the question before a server of a stranger
        pressed = true;
        prefs(owner).edit().putString("country", wanted.country).apply(); // back() restores the choice of now
        search.first(wanted.stranger() ? Way.PUBLIC : Way.OWN).move();
        refresh();
    }

    // ---- Countries that the person does not want ----

    /** The countries that no search may take by itself. One that the person has chosen since then is not among them. */
    private Set<String> away() {
        if (context == null) return java.util.Collections.emptySet();
        Set<String> all = AwayStore.of(context);
        if (all.isEmpty()) return all;
        all = Away.chosen(all, country(context));
        return Shield.doubled(context) ? Away.chosen(all, Shield.first(context)) : all; // with one server nobody asks for a first one
    }

    private boolean closed(Set<String> away, OpenNodes.Node node) { return !away.isEmpty() && Away.closed(away, Known.place(context, node)); }

    /** Whether servers were left out because of these countries. Only then the person can do something about it. */
    @Override public boolean barred() {
        Set<String> away = away();
        if (away.isEmpty() || saved == null) return false;
        if (barred) return true;
        for (OpenNodes.Node node : own()) if (closed(away, node)) return true;
        if (candidates != null) for (OpenNodes.Node node : candidates.nodes) if (closed(away, node)) return true;
        return false;
    }

    /** The person has left the page with these countries, and the list is another one. */
    public static void awayChanged(MainActivity app) {
        RUN.choosing = false;
        if (RUN.active()) RUN.adopt(app);
        // A search beside a connection ends, and its connection is looked at with the new list. Only one without a connection begins anew.
        boolean runs = RUN.search.running() && !RUN.search.quiet() && !RUN.search.giveUp();
        Set<String> all = AwayStore.of(app);
        String code = country(app);
        if (code != null && Away.left(all, code) == null) prefs(app).edit().remove("country").apply();
        Shield.forget(app, all);
        RUN.awayAsked = null;
        RUN.awayTold(null);
        RUN.missed = null;
        if (RUN.unmet == Trouble.Reason.AVOIDED) RUN.unmet = null;
        // A search that runs may be about to take a server there. Without one, update() looks at the connection of now. The pages
        // are drawn before that: refresh() takes the next look away when a connection works, and nobody would leave the country.
        if (runs) {
            boolean asked = asked(app); // the question about strangers' servers is another one, and this is no answer to it
            RUN.begin(app, strangers(app), country(app), false);
            if (!asked) prefs(app).edit().remove("strangers").apply();
        } else {
            RUN.refresh();
            changed(app);
        }
    }

    /** The page with the countries is open. What is half chosen moves nobody, see awayChanged(). */
    public static void choosing() { RUN.choosing = true; }

    /** It was closed without a change. */
    public static void chosen() {
        RUN.choosing = false;
        changed();
    }

    /** "Try again" after a search in vain for a server outside of these countries. */
    public static void leaveAgain(MainActivity app) {
        RUN.awayAsked = null;
        RUN.unmet = null;
        RUN.refresh(); // before the look at the connection, see awayChanged()
        changed(app);
    }

    /** The notice about such a connection. It comes once for a server, and goes when it is no longer true or the page says it. */
    private void awayTold(String server) {
        if (server == null) {
            if (awayNotice != null) TunnelService.awayOver(context);
        } else if (!server.equals(awayNotice)) TunnelService.away(context);
        awayNotice = server;
    }

    /** Where the server in use stands: what sites have just seen, or else what was seen earlier or its name says. */
    private String placeNow() {
        Exit exit = TunnelService.exit;
        if (exit != null && exit.country != null) return exit.country;
        String key = TunnelService.lastKey();
        for (OpenNodes.Node node : saved.state.nodes) if (node.key.equals(key)) return Pairs.pair(node) ? null : Known.place(context, node);
        return null;
    }

    /**
     * Sites see a country behind the connection that the person has left out, and nobody knew it before. Another server is looked
     * for at once. The connection goes on until one has opened a page, and stays when there is none: then the page says so.
     */
    private void leaveAway() {
        if (choosing || saved == null || search.running() || TunnelService.health.state != Health.State.CONNECTED || saved.state.tor() || TunnelService.starting()) return;
        Set<String> away = away();
        String[] route = Shield.activePlaces();
        String place = away.isEmpty() ? null : placeNow();
        if (Away.seen(away, route, place) != Away.Seen.CLOSED || pinnedByHand(context, saved.state)) return;
        String asked = TunnelService.lastKey() + ' ' + (route == null ? "" : route[0] + ' ') + place + ' ' + AwayStore.version(context) + ' '
            + context.getSystemService(ConnectivityManager.class).getActiveNetwork();
        if (asked.equals(awayAsked)) return;
        beside(context, saved);
        awayAsked = asked;
        leaving = true;
        cause = Events.Why.AWAY;
        search.move();
        refresh();
    }

    private void finishRotate(Rotate.Outcome outcome) {
        if (!autoRotating && rotateFinish == null) return;
        java.util.function.Consumer<Rotate.Outcome> cb = rotateFinish;
        autoRotating = false;
        rotateAborted = false;
        rotateFinish = null;
        if (cb != null) cb.accept(outcome);
    }

    public static boolean userSearching() { return RUN.search.running() && !RUN.autoRotating; }

    public static boolean rotating() { return RUN.autoRotating && RUN.search.running(); }

    public static void abortRotate() {
        if (!RUN.autoRotating) return;
        RUN.rotateAborted = true;
        if (!RUN.search.giveUp()) RUN.finishRotate(Rotate.Outcome.CANCELLED);
        RUN.refresh();
    }

    /** Quietly looks for another server beside the running connection without opening the window. */
    public static boolean rotateBackground(Application owner, java.util.function.Consumer<Rotate.Outcome> onDone) {
        if (!TunnelService.openSession() || TunnelService.health.state != Health.State.CONNECTED
                || TunnelService.alone() || TunnelService.starting()) return false;
        if (RUN.search.running()) return false;
        Beside.Snapshot shared = TunnelService.beside();
        if (shared.phase != Beside.Phase.OFF || shared.waiting) return false;
        OpenStore store;
        try { store = OpenStore.load(owner); }
        catch (Exception unreadable) { return false; }
        if (pinnedByHand(owner, store.state)) return false;
        RUN.beginRotate(owner, store, onDone);
        return true;
    }

    private void beginRotate(Application owner, OpenStore store, java.util.function.Consumer<Rotate.Outcome> onDone) {
        beginRotate(owner, store, onDone, false);
    }

    private void beginRotate(Application owner, OpenStore store, java.util.function.Consumer<Rotate.Outcome> onDone, boolean forUpgrade) {
        if (TunnelService.health.pair) {
            wear(store.state, TunnelService.lastKey());
            tapped = avoid = null;
        } else {
            String last = TunnelService.lastKey();
            avoid = store.state.mode == OpenNodes.Mode.PICKED ? store.state.picked : last;
            if (avoid != null) wear(store.state, avoid);
            tapped = null;
        }
        String before = country(owner);
        boolean unwatched = !active();
        Way currentWay = search.chosen();
        prepare(owner, store);
        upgrading = forUpgrade;
        cause = forUpgrade ? Events.Why.BETTER : Events.Why.ROTATE;
        originWay = currentWay != null ? currentWay : AutoWay.of(store.state);
        pressed = kept = false;
        if (ownsSession && unwatched) hid = covers(saved.state);
        sought = false;
        origin = saved.state;
        previous = before;
        previousPick = prefs(owner).getString("auto_pick", null);
        present = TunnelService.health;
        presentExit = TunnelService.exit;
        hides(TunnelService.health);
        shown(false);
        remember("watch");
        autoRotating = true;
        rotateAborted = false;
        rotateFinish = onDone;
        search.rotate();
        refresh();
    }

    /** Two other servers in the place of the pair in use, which goes on until they have opened a page. */
    public static void otherPair(MainActivity app) {
        RUN.wear(app.state(), TunnelService.lastKey());
        start(app, strangers(app));
    }

    /** Switches to another server from the notification action without opening the window. */
    public static void otherBackground(Application owner) {
        if (!TunnelService.openSession() || !TunnelService.health.good() || TunnelService.starting()) return;
        OpenStore store;
        try { store = OpenStore.load(owner); }
        catch (Exception unreadable) { return; }
        RUN.beginBackground(owner, store);
    }

    private void beginBackground(Application owner, OpenStore store) {
        beside(owner, store);
        pressed = true;
        cause = Events.Why.HAND;
        leaves();
        search.move();
        refresh();
    }

    /** The person changes the server of now by hand, and may want it back in a moment. */
    private void leaves() {
        former = TunnelService.health.state != Health.State.CONNECTED ? null
            : Previous.of(origin, TunnelService.lastKey(), previous, alone || pinnedByHand(context, origin), SystemClock.elapsedRealtime());
        alone = false;
    }

    /** Another server carries the traffic since a moment ago. Only after a change by hand the one before is offered again. */
    private void offerPrevious() {
        last = pressed && former != null && returning == null ? former.from(SystemClock.elapsedRealtime()) : null;
        former = returning = null;
        if (last != null) main.postDelayed(TunnelService::renotify, Previous.LIMIT_MS + 250);
        TunnelService.renotify();
    }

    /** Everything before a search for another server beside the connection of now, without the window. */
    private void beside(Application owner, OpenStore store) {
        if (TunnelService.health.pair) {
            wear(store.state, TunnelService.lastKey());
            tapped = avoid = null;
        } else {
            String last = TunnelService.lastKey();
            avoid = store.state.mode == OpenNodes.Mode.PICKED ? store.state.picked : last;
            if (avoid != null) wear(store.state, avoid);
            tapped = null;
        }
        String before = country(owner);
        boolean unwatched = !active();
        Way now = search.chosen();
        prepare(owner, store);
        originWay = now;
        if (ownsSession && unwatched) hid = covers(saved.state);
        sought = false;
        origin = saved.state;
        previous = before;
        previousPick = prefs(owner).getString("auto_pick", null);
        hides(TunnelService.health);
        shown(false);
        remember("watch");
    }

    /**
     * This server is not what was wanted. Of a pair that is said about the second one, which sites see: its first one may still
     * stand in front of another, and a server of the person leaves only this pair, because it is always half of one.
     */
    private void wear(OpenNodes state, String key) {
        for (OpenNodes.Node node : state.nodes) if (Pairs.pair(node) && node.key.equals(key)) {
            addBounded(worn, key, MAX_SMALL);
            if (Pairs.warp(node)) addBounded(worn, Pairs.halves(node).get(0).key, MAX_SMALL);
            else if (!Pairs.ownLater(state, node)) addBounded(worn, Pairs.halves(node).get(1).key, MAX_SMALL);
            else if (Pairs.publicContact(state, node) != null) addBounded(worn, Pairs.halves(node).get(0).key, MAX_SMALL);
        }
    }

    public static void start(MainActivity app, boolean strangers) {
        prefs(app).edit().remove("services_rest").apply();
        RUN.site = null;
        RUN.tapped = RUN.avoid = null;
        RUN.begin(app, strangers, country(app), false);
    }

    /** The person has chosen this way on its page. The others follow only when it does not work. */
    public static void first(MainActivity app, Way way) {
        if (Shield.doubled(app)) { // nothing but a pair or sealed route carries the traffic until the person says otherwise
            app.say(Lang.t(Shield.sealed(app) ? "seal_only_sealed" : "guard_only_two"), Ui.WAIT);
            return;
        }
        String before = country(app);
        // Neither WARP nor Tor lets anybody choose a country or a server that some service likes.
        prefs(app).edit().remove("country").putBoolean("services_rest", true).apply();
        RUN.site = null;
        RUN.firstWay = way;
        // The question about strangers' servers is another one, and this is no answer to it.
        boolean asked = asked(app);
        RUN.begin(app, strangers(app), before, false);
        if (!asked) prefs(app).edit().remove("strangers").apply();
        RUN.firstWay = null;
    }

    private void prepare(Application owner, OpenStore store) {
        finishRotate(Rotate.Outcome.CANCELLED);
        upgrading = false;
        main.removeCallbacks(upgradeTick);
        if (context == null) {
            context = owner;
            context.registerActivityLifecycleCallbacks(this);
        }
        ReserveKeeper.stop();
        Known.stop();
        ServiceDesk.stop();
        clearWork();
        hunted = vain = null;
        tried.clear();
        silent.clear();
        dead.clear();
        bare.clear();
        calls = wished;
        wished = callsMissed = false;
        callsEnd = SystemClock.elapsedRealtime() + CALLS_LIMIT_MS;
        games = gamesWished;
        gamesWished = gamesMissed = false;
        taskSearch = taskWished;
        taskWished = taskMissed = false;
        gamesSampled = 0;
        gamesEnd = 0;
        gamesOriginKey = games ? TunnelService.lastKey() : null;
        gamesOriginUdp = games && TunnelService.health.state == Health.State.CONNECTED ? TunnelService.health.calls : 0;
        gamesOriginLoss = games ? org.proxyworkbench.vpn.state.PacketLoss.known(gamesOriginKey) : -1;
        if (calls && TunnelService.lastKey() != null) { // the one that does not carry them
            addBounded(bare, TunnelService.lastKey(), MAX_TRACKED);
            wear(store.state, TunnelService.lastKey());
        } else if (games && gamesOriginKey != null && gamesOriginUdp != 0) {
            addBounded(bare, gamesOriginKey, MAX_TRACKED);
        }
        mute = doubt = barred = leaving = false;
        carrier = TunnelService.openSession() && TunnelService.health.state == Health.State.CONNECTED ? TunnelService.lastKey() : null;
        cause = Events.Why.SILENT;
        former = returning = last = null;
        WAITS.clear();
        denied = false;
        hider = null;
        saved = store;
        // What has worked in this very network, or else the last way of all.
        learned = Where.learned(context, saved.state.hide, limited(context));
        Way last = learned.way;
        if (last == null) try { last = Way.valueOf(prefs(context).getString("last_way", "")); }
        catch (IllegalArgumentException unknown) { /* first search */ }
        // In a network that nobody here knows these two are no better than any other way, and Tor is slow.
        if (learned.way == null && (last == Way.TOR || last == Way.WARP)) last = null;
        search = new AutoWay(this, last).first(firstWay);
        origin = null;
        missed = null;
        sought = false;
        unmet = null;
        pressed = kept = false;
        hungry = furthest = false;
        wave = 0;
        sight = Queue.Sight.NOTHING;
        unwatch();
        failedAt = 0;
        progress.begin();
        ownsSession = TunnelService.openSession();
        stopOnGrant = false;
        paused = waited = 0;
    }

    private void begin(MainActivity app, boolean allowed, String before, boolean services) {
        if (app.starting() || TunnelService.active >= 0 && !TunnelService.openSession() || !app.readable()) return;
        // A failed search must never take ownership of the interface that blocks traffic.
        if (TunnelService.phase() == Recovery.Phase.HALTED) {
            app.say(Lang.t("note_blocked"), Ui.WAIT);
            return;
        }
        window = new WeakReference<>(app);
        visible = true; // somebody has pressed a button of it
        Way now = search.chosen();
        boolean unwatched = !active();
        prepare(app.getApplication(), app.store);
        originWay = now;
        pressed = true;
        // Android or a page has started this session, and it may be lost already. Its traffic is closed then, and stays so.
        if (ownsSession && unwatched) hid = covers(saved.state);
        if (!services) strangers(context, allowed); // that question is not answered by a search for services
        sought = services;
        origin = saved.state;
        previous = before;
        previousPick = prefs(context).getString("auto_pick", null);
        boolean good = ownsSession && TunnelService.health.good();
        if (good) {
            leaves();
            cause = Events.Why.HAND;
        }
        alone = false;
        if (good) hides(TunnelService.health);
        hid &= ownsSession; // without a session nothing was hidden, and the person looks at the page now
        shown(false);
        remember(good ? "watch" : "search"); // after a restart in between the connection that works goes on
        if (good) search.move();
        else if (ownsSession && (origin.hide || hid)) search.resume(); // another try in vain must not open the traffic
        else if (Look.link(context) == null) search.finish("no_network");
        else if (portal()) search.finish("sign_in");
        else search.start();
        refresh();
    }

    /** The network wants a sign-in on its own page, and the person has not been told yet. The next press searches in it anyway. */
    private boolean portal() {
        Network here = context.getSystemService(ConnectivityManager.class).getActiveNetwork();
        if (here == null || here.equals(signIn) || !Look.portal(context)) return false;
        signIn = here;
        return true;
    }

    /**
     * Android has started the saved choice without the window: after it had ended the app, as an always-on VPN, or by the
     * button of a notice. A search or a watch of that time goes on, or nobody would look for another way later.
     */
    public static void resume(Application owner, OpenStore store) {
        if (TunnelService.phase() == Recovery.Phase.HALTED) return;
        String mode = prefs(owner).getString("auto", null);
        if (RUN.active()) return; // a search in this process takes the session over in update()
        OpenNodes state = store.state;
        // "Disconnect", a pause or another VPN has ended every watch, and there may be no window to begin a new one. A stranger's
        // server that still waits for an answer of the person is left out: the watch would end the session over it at once, and
        // everything would go out directly. The core keeps that one closed. Tor may need minutes for its start.
        if (mode == null && state.mode != OpenNodes.Mode.ALONE && !state.tor() && !(AutoWay.strange(AutoWay.of(state)) && asks(owner, state))) mode = "watch";
        // The phone has gone on without a server by itself, and nobody has pressed anything since. The notification of that
        // moment is gone with the restart.
        if (state.mode == OpenNodes.Mode.ALONE && prefs(owner).getBoolean("shown", false)) TunnelService.visible(owner);
        String wanted = wanted(owner, state);
        boolean elsewhere = wanted != null && (state.index() < 0 || !wanted.equals(Known.place(owner, state.nodes.get(state.index()))))
            || Shield.doubled(owner) && (!Pairs.chosen(state) || Pairs.chosenWarp(state) != Shield.sealed(owner))
            || wanted == null && leadsAway(owner, state); // the person has left these countries out since then
        boolean refused = !strangers(owner) && AutoWay.strange(AutoWay.of(state));
        if (mode == null && !elsewhere && !refused) return;
        RUN.prepare(owner, store);
        if (!RUN.ownsSession) return;
        RUN.hid = !"search".equals(mode) && covers(state);
        if (refused || Shield.doubled(owner) && (!Pairs.chosen(state) || Pairs.chosenWarp(state) != Shield.sealed(owner))) {
            RUN.search.resume(); // never restore a forbidden choice after an unsuccessful search
        } else if (elsewhere) { // the choice came after the last connection
            RUN.origin = state;
            RUN.originWay = null;
            RUN.previous = null;
            RUN.previousPick = prefs(owner).getString("auto_pick", null);
            RUN.cause = wanted == null && leadsAway(owner, state) ? Events.Why.AWAY : Events.Why.HAND;
            RUN.search.move();
        } else if (mode.equals("search")) RUN.search.resume();
        else {
            Way last = AutoWay.of(state);
            boolean reserve = last == Way.PUBLIC && "RESERVE".equals(prefs(owner).getString("last_way", null));
            RUN.applied = reserve ? Way.RESERVE : last;
            RUN.search.watch(RUN.applied);
            RUN.watchLimits(PEEK_MS);
        }
        RUN.refresh();
    }

    /** The saved choice is known to stand in a country that the person has left out. */
    private static boolean leadsAway(Context context, OpenNodes state) {
        if (state.index() < 0 || pinnedByHand(context, state)) return false;
        Set<String> away = AwayStore.of(context);
        if (Shield.doubled(context)) away = Away.chosen(away, Shield.first(context));
        OpenNodes.Node node = state.nodes.get(state.index());
        return Away.seen(away, Shield.pairPlaces(node), Known.place(context, node)) == Away.Seen.CLOSED;
    }

    /** With this choice sites see a server and not the phone, once it works. */
    private static boolean covers(OpenNodes state) { return state.mode != OpenNodes.Mode.ALONE && !state.warp() && state.everything; }

    /** The same choice of what carries the traffic. */
    private static boolean same(OpenNodes one, OpenNodes other) {
        return one.mode == other.mode && Objects.equals(one.picked, other.picked)
            && (one.service == null ? other.service == null : other.service != null && one.service.key.equals(other.service.key));
    }

    private void remember(String mode) {
        if (mode == null) prefs(context).edit().remove("auto").apply();
        else prefs(context).edit().putString("auto", mode).apply();
    }

    public static void cancel(MainActivity app) {
        RUN.window = new WeakReference<>(app);
        if (RUN.active()) RUN.adopt(app);
        if (!RUN.search.giveUp()) RUN.search.cancel();
        RUN.finishRotate(Rotate.Outcome.CANCELLED);
        RUN.missed = RUN.vain = RUN.tapped = RUN.avoid = null;
        RUN.callsMissed = false; // nobody has waited for the end
        RUN.gamesMissed = false;
        RUN.taskMissed = false;
        RUN.taskSearch = false;
        RUN.unmet = null;
        RUN.site = null;
        RUN.refresh();
    }

    /** The button of the quick settings switches off: whatever was being looked for, nothing goes on. */
    public static void halt() { halt(true); }

    /** Stops any active search or watch. Pass false when the caller stops the service with STOP_PAUSED. */
    public static void halt(boolean disconnect) {
        if (!RUN.active()) return;
        boolean before = RUN.disconnectOnStop;
        RUN.disconnectOnStop = disconnect;
        try { RUN.search.cancel(); }
        finally { RUN.disconnectOnStop = before; }
        RUN.finishRotate(Rotate.Outcome.CANCELLED);
        RUN.missed = null;
        RUN.kept = false;
        RUN.refresh();
    }

    /** The next session starts without the window. When its server is silent, another one is looked for, as after a press in the app. */
    public static void searchNext(Context context) {
        SharedPreferences.Editor edit = prefs(context).edit().remove("services_rest"); // as start() does
        if (!prefs(context).contains("auto")) edit.putString("auto", "search");
        edit.apply();
    }

    /** From the window, which may show a session that no search has started. */
    public static void changed(MainActivity app) {
        RUN.window = new WeakReference<>(app);
        RUN.follow(app);
        changed();
    }

    /** "Check and connect", the button of a notice and an always-on VPN start a server directly. Once it works, it is watched like any other. */
    private void follow(MainActivity app) {
        if (active() || refreshing || stopOnGrant || app.store == null || app.starting() || app.state().mode == OpenNodes.Mode.ALONE
            || !TunnelService.openSession() || TunnelService.health.state != Health.State.CONNECTED) return;
        prepare(app.getApplication(), app.store);
        hid = false;
        hides(TunnelService.health);
        search.watch(AutoWay.of(saved.state));
        applied = search.chosen();
        remember("watch");
        watchLimits(PEEK_MS);
    }

    /** Called with every message of the service. Never switch the core inside its own status callback. */
    public static void changed() {
        MainActivity app = RUN.activity();
        RUN.overtaken();
        if (app != null && !RUN.active()) {
            ReserveKeeper.consider(app);
            Known.warm(app, app.state());
        }
        if (!RUN.refreshing && (RUN.active() || RUN.stopOnGrant)) {
            RUN.main.removeCallbacks(RUN.pulse);
            RUN.main.post(RUN.pulse);
        }
    }

    private boolean active() { return search.running() || search.chosen() != null; }

    private MainActivity activity() {
        MainActivity app = window.get();
        return app == null || app.isDestroyed() || app.isFinishing() ? null : app;
    }

    @Override public void onActivityStarted(Activity activity) {
        if (activity instanceof MainActivity) {
            window = new WeakReference<>((MainActivity) activity);
            visible = true;
            if (told) TunnelService.hidden(context); // the page says it now
            told = false;
            awayTold(null);
            if (search.reason().equals("clock") && Math.abs(offset() - wrong) > 60_000) chance = true; // it was put right
            changed();
            if (chance) main.post(this::again);
        }
    }
    @Override public void onActivityDestroyed(Activity activity) {
        if (window.get() == activity) window.clear();
    }
    @Override public void onActivityCreated(Activity activity, Bundle state) { }
    @Override public void onActivityResumed(Activity activity) { }
    @Override public void onActivityPaused(Activity activity) { }
    @Override public void onActivityStopped(Activity activity) { if (window.get() == activity) visible = false; }
    @Override public void onActivitySaveInstanceState(Activity activity, Bundle state) { }

    @Override public boolean ownKeys() {
        if (returning != null) return !returning.stranger();
        if (tapped != null) return false; // the person has tapped a server
        Set<String> away = away();
        if (Shield.sealed(context)) return own().stream().anyMatch(node -> Pairs.canCarryWarp(node) && !bare.contains(node.key) && !closed(away, node) && (!Safety.checkedOnly(context) || Verify.checked(node)));
        // Two servers in a row: one of the person and one of a stranger are looked for among the public ones.
        if (Shield.doubled(context)) return own().stream().filter(node -> !bare.contains(node.key) && !closed(away, node)).count() > 1;
        String wanted = wanted(context, saved.state);
        for (OpenNodes.Node node : saved.state.nodes)
            if (!saved.state.strangers.contains(node.key) && !bare.contains(node.key) && !node.key.equals(avoid) && (wanted == null || wanted.equals(Known.place(context, node)))
                && (!closed(away, node) || node.key.equals(saved.state.picked) && pinnedByHand(context, saved.state))) return true;
        return false;
    }
    /** The person has a server and wants to be asked before one of a stranger, or none at all, takes its place. */
    private boolean asks() { return asks(context, saved.state); }

    public static boolean asks(Context context, OpenNodes state) { return asks(context, state, wanted(context, state)); }

    /** `wanted` is a country or null. */
    public static boolean asks(Context context, OpenNodes state, String wanted) {
        if (!strangers(context) || !Safety.asks(context, state)) return false;
        // Of two servers in a row one always belongs to the person. The question comes when none of those answers.
        if (Shield.doubled(context) && !RUN.mute) return false;
        for (OpenNodes.Node node : state.nodes)
            if (!state.strangers.contains(node.key) && (wanted == null || wanted.equals(Known.place(context, node)))) return true;
        return false; // the wanted country has no server of the person
    }

    /** The server in use has shown false certificates and is closed. The search for another one begins at once. */
    public static void betrayed() {
        RUN.main.post(() -> {
            if (RUN.saved == null || RUN.saved.state.mode != OpenNodes.Mode.PICKED || !RUN.active()) return;
            RUN.cause = Events.Why.UNSAFE;
            RUN.search.betrayed();
            RUN.refresh();
        });
    }

    @Override public String wish() {
        return site != null ? AutoWay.SITE : !needed(context, saved.state).isEmpty() ? AutoWay.SERVICES : calls || games || wanted(context, saved.state) != null ? "country_silent" : null; // or one for calls/games
    }
    @Override public boolean strangersAllowed() { return strangers(context) && !asks(); }
    @Override public boolean limited() { return limited(context); }
    /** Without a server sites see this phone, and whoever wants two of them has agreed to one at most. That never begins by itself while nobody looks: closed() asks then. */
    @Override public boolean hide() {
        // Nobody has asked for these two changes of a way, only of a server. So nothing that shows the address may come out of them.
        if (leaving || returning != null) return true;
        if (asks()) return true;
        if (Shield.level(context) == Shield.Level.SEALED) return true;
        return saved.state.hide || Shield.level(context) == Shield.Level.TWO || hid && TunnelService.changed == null;
    }
    @Override public boolean hides() { return hid; }
    /** An empty one is filled with the servers that came with the app as soon as its turn comes, see use(). */
    @Override public boolean reserve() { return true; }
    @Override public boolean warp() { return Warp.accepted(context) && !Shield.doubled(context); } // each of these two is one server
    @Override public boolean tor() { return Tor.on(context) && !Shield.doubled(context) && !leaving; } // Tor may end in the very same country
    /** Whoever wants to be asked before a stranger's server gets their own one tried first in every search, although it was silent in the last. */
    @Override public boolean freshKeys() { return Safety.asking(context) || prefs(context).getInt("tired_keys", 0) != ownKeysHash(); }
    @Override public Way session() {
        if (!ownsSession || !TunnelService.openSession() || saved == null) return null;
        // The person is being asked about their own silent half of the pair. That is no withdrawn consent, and the tunnel stays closed.
        return mute ? Way.OWN : AutoWay.of(saved.state);
    }

    private int ownKeysHash() {
        Set<String> keys = new HashSet<>();
        for (OpenNodes.Node node : saved.state.nodes) if (!saved.state.strangers.contains(node.key)) keys.add(node.key);
        return keys.hashCode();
    }

    static boolean limited(Context context) {
        return WhyScreen.limited(context) || RUN.closed && RUN.judged != null && SystemClock.elapsedRealtime() - RUN.judgedAt < JUDGED_MS
            && RUN.judged.equals(context.getSystemService(ConnectivityManager.class).getActiveNetwork());
    }

    @Override public void look() {
        silent.clear(); // a new round
        mute = false; // the own half of a pair gets its turn again in every round, and pairs() asks again when it is still silent
        if (doubt) bare.clear(); // the network may let the addresses be compared by now
        doubt = false;
        if (SystemClock.elapsedRealtime() - judgedAt >= FRESH_MS) closed = false; // the limits come and go within minutes
        judge();
    }

    /**
     * Asks beside a way that may take long whether only approved sites open here. Then the reserve comes next, instead of
     * downloads that cannot succeed, and without one the person hears the reason after some seconds.
     */
    private void judge() {
        Network network = context.getSystemService(ConnectivityManager.class).getActiveNetwork();
        if (looking != null || network == null || limited()
            || network.equals(judged) && SystemClock.elapsedRealtime() - judgedAt < FRESH_MS) return;
        ask(network, active -> changed());
    }

    private void ask(Network network, java.util.function.Consumer<Boolean> then) {
        looking = Look.allowed(context, new Look.Answer<SiteCheck.Allowed>() {
            @Override public void done(SiteCheck.Allowed result) {
                sight = new Queue.Sight(result.noDatagrams, sight.cuts);
                // A wrong date is no word about the network, which is asked again at the next try.
                seen(result.clock ? null : network, result.active, then);
                if (result.clock && search.running() && !search.moving()) {
                    search.finish("clock");
                    refresh();
                }
            }
            @Override public void failed(String code) { seen(null, null, then); }
        });
    }

    /** `active`: only approved sites open. Null when nobody can tell. */
    private void seen(Network network, Boolean active, java.util.function.Consumer<Boolean> then) {
        looking = null;
        if (network != null) {
            judged = network;
            judgedAt = SystemClock.elapsedRealtime();
            closed = Boolean.TRUE.equals(active);
        }
        then.accept(active);
    }

    // ---- The way back when the limits end ----

    private void watchLimits(long delay) {
        main.removeCallbacks(peek);
        agreed &= delay == TWICE_MS;
        if (search.detour() && !search.running()) main.postDelayed(peek, delay);
    }

    /** Only while a detour works. Its end is another matter: then the search looks at the network itself. */
    private void peek() {
        if (!search.detour() || search.running()) return;
        long now = SystemClock.elapsedRealtime();
        boolean interactive = context.getSystemService(PowerManager.class).isInteractive();
        if (awake == 0 || interactive) awake = now;
        if (!interactive && now - awake > ASLEEP_MS) return;
        Network network = context.getSystemService(ConnectivityManager.class).getActiveNetwork();
        if (looking != null || network == null || !TunnelService.health.good()) watchLimits(PEEK_MS);
        else ask(network, this::peeked);
    }

    /** Stops background limit peeks immediately when the screen goes off. */
    public static void screenOff() {
        RUN.main.post(() -> {
            RUN.awake = SystemClock.elapsedRealtime();
            RUN.main.removeCallbacks(RUN.peek);
        });
    }

    /** Resumes limit checks once the screen wakes up. */
    public static void screenOn() {
        RUN.main.post(() -> {
            RUN.awake = SystemClock.elapsedRealtime();
            if (RUN.active() && RUN.search.due() >= 0) RUN.schedule(); // the timer has slept with the phone
            if (RUN.search.detour() && !RUN.search.running() && RUN.looking == null) RUN.watchLimits(PEEK_MS);
        });
    }

    private void peeked(Boolean active) {
        if (!search.detour() || search.running()) return;
        boolean open = Boolean.FALSE.equals(active);
        if (!open || !agreed) {
            agreed = open;
            watchLimits(open ? TWICE_MS : PEEK_MS);
            return;
        }
        origin = saved.state;
        originWay = search.chosen();
        previous = country(context);
        previousPick = prefs(context).getString("auto_pick", null);
        pressed = kept = false; // nobody waits for this one
        present = TunnelService.health;
        presentExit = TunnelService.exit;
        tried.clear();
        silent.clear();
        cause = Events.Why.BETTER;
        search.better();
        if (!search.running()) {
            origin = null;
            watchLimits(NO_RETURN_MS);
        }
        refresh();
    }

    /** Nothing of the better way may cost the present one. */
    private boolean returned() {
        Health health = TunnelService.health;
        boolean lost = applied == null ? !health.good() : !health.good() && !health.busy() && health.state != Health.State.OFF || search.share() >= 1;
        return lost && search.giveUp();
    }
    @Override public long now() { return (paused == 0 ? SystemClock.elapsedRealtime() : paused) - waited; }

    // An Android permission window can outlast the entire search. It is not a network test.
    private boolean asking(MainActivity app) {
        return app != null && app.starting() && !TunnelService.starting();
    }

    private void update() {
        MainActivity app = activity();
        if (asking(app)) {
            if (paused == 0) paused = SystemClock.elapsedRealtime();
            schedule();
            return;
        }
        if (paused != 0) {
            waited += SystemClock.elapsedRealtime() - paused;
            paused = 0;
        }
        if (stopOnGrant) {
            stopOnGrant = false;
            disconnect();
            return;
        }
        if (!active()) return;
        adopt(app);
        // Android may start the always-on VPN while the search has no session yet. It is the same choice, so both go on together.
        if (search.running() && TunnelService.openSession()) ownsSession = true;
        Way before = search.current(), chosen = search.chosen();
        boolean quiet = search.quiet();
        boolean peeking = search.peeking();
        if (app != null && (app.store == null || !MessageDigest.isEqual(saved.identity(), app.store.identity()))) {
            // A manual change owns the session now.
            ownsSession = false;
            search.cancel();
        } else if (ownsSession && !TunnelService.openSession()) {
            ownsSession = false;
            if (TunnelService.health.state == Health.State.STOPPED || app != null && !app.failure.isEmpty())
                search.finish("stopped");
            else search.cancel(); // Disconnect from the notification must not start another VPN.
        } else if (search.running() && !search.moving() && portal()) {
            search.finish("sign_in"); // Android finds such a page some seconds after the network
        } else if (!quiet || !returned()) {
            if (applied == null && !denied && !quiet && !search.hopping() && search.recovering() && TunnelService.health.state == Health.State.CONNECTED) {
                cancelDownload();
                cancelCheck();
                search.returned();
                applied = search.chosen();
            } else if (TunnelService.active >= 0 && (applied != null || TunnelService.health.state == Health.State.NO_NETWORK)) {
                Health health = TunnelService.health;
                if (TunnelService.proving()) search.patient(); // the comparison takes some seconds more
                if (search.running() && applied != null && (health.state == Health.State.UNPROVEN || health.state == Health.State.VISIBLE)) refuse();
                else if (there(health)) search.health(health);
            }
            else if (search.running() && TunnelService.active < 0 && Look.link(context) == null)
                search.finish("no_network");
            search.tick();
            if (pending != null && pendingWay == search.current()) apply(pending);
        }
        if (chosen != search.chosen() && search.chosen() != null) {
            // Another one has answered in this network, so these are not quick any more, whatever a test has said before.
            if (AutoWay.strange(search.chosen()) && search.given().isEmpty()) Known.silent(context, new HashSet<>(dead));
            dead.clear();
            worn.clear();
            if (search.chosen() == Way.OWN) Safety.over();
            if (search.chosen() == Way.OWN && saved != null) settle(app);
            if (saved != null) {
                OpenNodes state = saved.state;
                if (state.warp()) Warp.worked(context, state.service);
                else if (state.index() >= 0 && Pairs.warp(state.nodes.get(state.index()))) Warp.worked(context, Pairs.halves(state.nodes.get(state.index())).get(1));
                Where.worked(context, state.hide, limited(context), search.chosen(), state.index() < 0 ? null : front(state.nodes.get(state.index())));
            }
            SharedPreferences.Editor edit = prefs(context).edit().putString("last_way", search.chosen().name()).putString("auto", "watch");
            if (search.mark(Way.OWN) == AutoWay.Mark.FAILED) edit.putInt("tired_keys", ownKeysHash());
            edit.apply();
            offerPrevious();
            if (unmet != Trouble.Reason.AVOIDED) awayTold(null); // another server has taken over
            cause = Events.Why.SILENT; // unless somebody asks for a change
            origin = null;
            calls = false; // whatever replaces this server later only has to work
            games = false;
            taskSearch = false;
            gamesSampled = 0;
            gamesEnd = 0;
            sought = false;
            site = null; // the next loss asks for any server again
            tapped = avoid = null; // later any of them may serve again
            cancelDownload(); // the candidates stay for the day when this server stops
            done = total = 0;
            finishRotate(Rotate.Outcome.SWITCHED);
            watchLimits(peeking ? NO_RETURN_MS : PEEK_MS);
        }
        if (autoRotating && !search.running()) finishRotate(Rotate.Outcome.CANCELLED);
        if (search.chosen() != null && TunnelService.health.good()) {
            hides(TunnelService.health);
            proven(TunnelService.health);
            leaveAway();
            scheduleUpgrade();
        }
        if (search.running()) {
            OpenNodes state = saved.state;
            boolean many = applied == Way.OWN && state.mode == OpenNodes.Mode.AUTO; // the core itself looks for the best one
            progress.look(search, applied != null && !many, many ? TunnelService.tested() : done, many ? state.nodes.size() : total);
        }
        if (search.running() && !quiet || before != search.current() || chosen != search.chosen()) refresh(); // the ring moves
        else schedule();
    }

    /**
     * Whether a new connection leads to the chosen country. Its name can say so while sites see another one. Then the
     * next server gets its turn, and this one has shown where it is.
     */
    private boolean there(Health health) {
        if (calls && search.running() && health.state == Health.State.CONNECTED && health.calls <= 0) {
            if (health.calls == 0 && SystemClock.elapsedRealtime() - health.since < CALLS_MS) return false; // the answer is on its way
            if (saved.state.picked != null) addBounded(bare, saved.state.picked, MAX_TRACKED);
            wear(saved.state, saved.state.picked);
            denied = true;
            if (SystemClock.elapsedRealtime() < callsEnd || !search.giveUp()) use(search.current());
            return false;
        }
        String wanted = saved == null ? null : wanted(context, saved.state);
        Set<String> away = wanted != null || saved == null || pinnedByHand(context, saved.state) ? java.util.Collections.emptySet() : away();
        if (wanted == null && !hid && away.isEmpty() || !search.running() || health.state != Health.State.CONNECTED) return true;
        Exit exit = TunnelService.exit;
        long passed = SystemClock.elapsedRealtime() - health.since;
        if (wanted != null) {
            if (exit == null) return passed >= EXIT_MS && hidden(null, passed);
            if (exit.country != null && !exit.country.equals(wanted)) {
                denied = true;
                if (hunted != null && saved.state.picked != null) addBounded(asked(), saved.state.picked, MAX_ASKED_KEYS);
                wear(saved.state, saved.state.picked);
                use(search.current());
                return false;
            }
        }
        if (!away.isEmpty() && !saved.state.tor()) switch (Away.seen(away, exit == null ? null : exit.country)) {
            case CLOSED:
                barred = true;
                if (saved.state.service != null) { // another try would end in the same country
                    denied = true;
                    search.fail(AutoWay.AWAY);
                } else {
                    pass(java.util.Collections.emptySet());
                    use(search.current());
                }
                return false;
            case UNKNOWN: // the check has often seen it already, so only a server without any word about it waits here
                if (passed < EXIT_MS && (saved.state.index() < 0 || Known.place(context, saved.state.nodes.get(saved.state.index())) == null)) return false;
                break;
            default:
        }
        return hidden(exit, passed);
    }

    /**
     * A server in the place of one that hid the address has to hide it too. One at home does not while the phone is there. With
     * "always hide my address" the core itself lets nothing through before that is known, see engine/hide.go and refuse().
     */
    private boolean hidden(Exit exit, long passed) {
        if (!hid || exit != null && Boolean.TRUE.equals(exit.hidden)) return true;
        boolean visible = exit != null && Boolean.FALSE.equals(exit.hidden);
        if (!visible) {
            if ((exit == null || !exit.settled) && passed < PROOF_MS) return false;
            // Nobody can tell, and nothing else works, or the person has chosen what sites see behind the first of two servers.
            if (saved.state.hide || exit != null && exit.apart || !search.quiet() || TunnelService.health.pair) return true;
        }
        pass(java.util.Collections.emptySet());
        if (!search.quiet() || !search.giveUp()) use(search.current());
        return false;
    }

    /** The core has closed itself: sites would see the phone behind this server, or nobody can tell. The next one gets its turn. */
    private void refuse() {
        search.hold(); // however the others fail: without the tunnel everything would go out directly
        doubt = true;
        Set<String> all = new HashSet<>();
        if (saved.state.picked == null) for (OpenNodes.Node node : saved.state.nodes) all.add(node.key); // it has tried every one of them
        pass(all);
        if (!search.quiet() || !search.giveUp()) use(search.current());
    }

    /** Not this server, and none of these. */
    private void pass(Set<String> all) {
        wear(saved.state, saved.state.picked);
        for (String key : all) addBounded(bare, key, MAX_TRACKED);
        if (saved.state.picked != null) addBounded(bare, saved.state.picked, MAX_TRACKED);
        else for (OpenNodes.Node node : saved.state.nodes) if (node.name.equals(TunnelService.health.server)) addBounded(bare, node.key, MAX_TRACKED);
        denied = true;
    }

    /** Servers of the person of which nobody could tell here whether they hide the address, and who has not been asked yet. */
    public static Set<String> question(Context context) {
        Set<String> keys = new HashSet<>(TunnelService.doubted());
        synchronized (WAITS) { keys.removeAll(WAITS); }
        return keys;
    }

    /** "Connect": this server is used in this network although the addresses cannot be compared. A visible one still is not. */
    public static void trust(Context context) {
        for (String key : TunnelService.doubted()) Where.trust(context, key);
        try { if (TunnelService.openSession()) TunnelService.update(OpenStore.load(context).state); }
        catch (Exception unreadable) { /* the page says what is wrong with the saved servers */ }
    }

    /** "Wait": everything stays closed, and the question does not come again before the next press. */
    public static void waits() {
        synchronized (WAITS) {
            for (String key : TunnelService.doubted()) addBounded(WAITS, key, MAX_SMALL);
        }
        RUN.refresh();
    }

    /** No server, or none that the person can use: those that have answered and were refused say more than the silent ones. */
    private void none(String code) {
        if (returning != null && search.giveUp()) return; // no other server was asked for
        search.fail(doubt ? AutoWay.UNPROVEN : code);
    }


    /** The server of a stranger that works now has shown its country, so the next search there begins with it. */
    private void proven(Health health) {
        Exit exit = TunnelService.exit;
        if (exit == null || exit.country == null || !health.stranger || health.ms <= 0 || saved.state.index() < 0
            || !saved.state.picked.equals(TunnelService.lastKey())) return;
        if (Pairs.pair(saved.state.nodes.get(saved.state.index()))) return; // it stands in no list, and its second server is asked by nobody but its first
        String now = saved.state.picked + exit.country;
        if (now.equals(shown)) return;
        shown = now;
        Known.found(context, saved.state.nodes.get(saved.state.index()), exit.country, health.ms);
    }

    /** What this network has let through: of two servers that is the first one. */
    private static OpenNodes.Node front(OpenNodes.Node node) { return Pairs.pair(node) ? Pairs.halves(node).get(0) : node; }

    /** The proxy that works has shown its kind. The session keeps its list, so nothing starts again. */
    private void settle(MainActivity app) {
        String key = TunnelService.lastKey();
        OpenNodes less = key == null ? saved.state : saved.state.settled(key);
        if (less == saved.state) return;
        try {
            saved = OpenStore.save(context, saved, less);
            if (app != null) app.store = saved;
        } catch (Exception later) { /* both readings stay, and the core tests them again */ }
    }

    /** What sites see through the connection that works now. Only blocked sites on a server hide nothing. */
    private void hides(Health health) {
        Exit exit = TunnelService.exit;
        boolean now = health.state == Health.State.CONNECTED && covers(saved.state) && (exit == null || !Boolean.FALSE.equals(exit.hidden));
        if (now && (!hid || told)) {
            shown(false);
            told = false;
            TunnelService.hidden(context);
        }
        // Among several own servers the core moves by itself. The same server has only come home together with the phone.
        String key = TunnelService.lastKey();
        if (hid && !now && covers(saved.state) && health.state == Health.State.CONNECTED && hider != null && !hider.equals(key)) TunnelService.home(context);
        if (now && exit != null && Boolean.TRUE.equals(exit.hidden)) hider = key;
        hid = now;
    }

    /** A way that works needs no clock: the service tells every change of its state. */
    private void schedule() {
        if (!search.reason().equals("clock")) wrong = offset();
        if (search.failed() || search.resting()) awaitNetwork();
        else unwatch();
        long due = stopOnGrant ? 250 : search.due();
        main.removeCallbacks(pulse);
        if (due >= 0) main.postDelayed(pulse, due);
    }

    private void refresh() {
        schedule();
        TunnelService.syncRotate();
        refreshing = true;
        try { if (TunnelService.changed != null) TunnelService.changed.run(); }
        finally { refreshing = false; }
        QuickTile.changed();
        if (context != null) Widget.changed(context);
    }

    // ---- After a search in vain ----

    private static final Set<String> NETWORK = new HashSet<>(java.util.Arrays.asList("no_network", "no_internet", "allowed_only", "no_key",
        "subscription_unreachable", "bypass_fails", "unclear", "country_silent", "sign_in", "no_pair", AutoWay.AWAY));

    /**
     * Another network, or the end of a sign-in, is a new chance that needs no press. A session whose traffic is closed takes
     * it at once, and a new one starts only for a page that is open.
     */
    private static boolean hasValidated(ConnectivityManager networks, Network network) {
        if (network == null) return false;
        NetworkCapabilities caps = networks.getNetworkCapabilities(network);
        return caps != null && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
    }

    private void awaitNetwork() {
        if (watcher != null || context == null || late() || !NETWORK.contains(search.reason())) return;
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        Network before = networks.getActiveNetwork();
        if (failedAt == 0) failedAt = SystemClock.elapsedRealtime();
        ConnectivityManager.NetworkCallback mine = new ConnectivityManager.NetworkCallback() {
            private boolean portal = Look.portal(context);
            private boolean wasOpen = hasValidated(networks, before);

            @Override public void onCapabilitiesChanged(Network network, NetworkCapabilities caps) {
                if (caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) return;
                boolean open = caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
                if (!open && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_CAPTIVE_PORTAL)) {
                    if (portal) return;
                    portal = true;
                    wasOpen = false;
                    if (TunnelService.changed != null) TunnelService.changed.run(); // the page offers the sign-in
                    return;
                }
                if (network.equals(before)) {
                    boolean recovered = open && (!wasOpen || portal);
                    wasOpen = open;
                    if (!recovered) return;
                }
                // Not in the first moment: Android needs some seconds to find such a page. But where its own test address is
                // blocked, it never calls a network open, so nothing waits for that word alone.
                if (settleNetwork != null) main.removeCallbacks(settleNetwork);
                Runnable pendingSettle = () -> {
                    if (watcher != this || Look.portal(context)) return;
                    settleNetwork = null;
                    chance = true;
                    again();
                };
                settleNetwork = pendingSettle;
                main.postDelayed(pendingSettle, open ? 0 : SETTLED_MS);
            }
        };
        try { networks.registerDefaultNetworkCallback(mine, main); }
        catch (RuntimeException full) { return; }
        watcher = mine;
        over = TunnelService.active < 0;
    }

    /** Somebody has started another connection since the search in vain. When that one ends, nothing may begin by itself. */
    private void overtaken() {
        if (watcher == null) return;
        if (TunnelService.active < 0) over = true;
        else if (over) {
            unwatch();
            if (!active()) search.cancel(); // the failure is an old one
        }
    }

    /** The clock on the wall against the one that nobody can change. */
    private static long offset() { return System.currentTimeMillis() - SystemClock.elapsedRealtime(); }

    private boolean late() { return search.failed() && failedAt != 0 && SystemClock.elapsedRealtime() - failedAt > AGAIN_MS; }

    private void unwatch() {
        chance = false;
        if (settleNetwork != null) {
            main.removeCallbacks(settleNetwork);
            settleNetwork = null;
        }
        if (watcher == null) return;
        try { context.getSystemService(ConnectivityManager.class).unregisterNetworkCallback(watcher); }
        catch (IllegalArgumentException gone) { /* already over */ }
        watcher = null;
    }

    private void again() {
        if (chance && search.resting()) {
            unwatch();
            search.nudge();
            refresh();
            return;
        }
        MainActivity app = activity();
        if (late()) unwatch(); // the person has long forgotten the press
        if (!chance || !visible || app == null || !search.failed() || !app.idle() || app.starting()) return;
        unwatch();
        begin(app, strangers(app), country(app), sought);
    }

    private void cancelDownload() {
        main.removeCallbacks(listsLater);
        if (downloading != null) downloading.cancel();
        downloading = null;
        hungry = reading = false;
    }

    private void cancelCheck() {
        if (checking != null) checking.cancel();
        if (warping != null) warping.cancel();
        checking = null;
        warping = null;
        sorting = null;
        main.removeCallbacks(settleFor);
        done = total = 0;
    }

    private void clearWork() {
        cancelDownload();
        cancelCheck();
        if (looking != null) looking.cancel();
        looking = null;
        pending = candidates = null;
        applied = null;
    }

    @Override public void rest() {
        cancelDownload();
        cancelCheck();
        pending = null;
        applied = search.chosen();
        // The network itself is at fault otherwise, and no answer of a person would open anything.
        if (asks() && Trouble.servers(search.reason()) && Trouble.of(search.reason()) != Trouble.Reason.UNPROVEN) Safety.silent(context, saved.state.everything); // one notice is enough
        else if (hid && TunnelService.changed == null && Trouble.servers(search.reason()) && !search.reason().equals(AutoWay.UNPROVEN) && !Look.portal(context)) {
            told = true;
            TunnelService.closed(context, !saved.state.hide && wish() == null && !limited(context));
        }
    }

    /** "Open without a server" in the notice of closed(). It is the choice of the person, like the same one on a page. */
    public static void bare() {
        if (!RUN.active() || !RUN.ownsSession || RUN.saved.state.hide) return;
        MainActivity app = RUN.activity();
        RUN.adopt(app);
        OpenNodes choice = RUN.saved.state.choose(OpenNodes.Mode.ALONE, null);
        if (app == null || app.store == null) {
            if (RUN.save(choice)) RUN.taken(choice);
        } else if (app.save(choice)) RUN.adopt(app);
        RUN.refresh();
    }

    /** Whatever starts later by itself, such as an always-on VPN, must not use the last attempt of a search in vain. */
    private void restore() {
        if (origin == null || saved == null || same(saved.state, origin)) return;
        MainActivity app = activity();
        try {
            OpenStore back = OpenStore.save(context, saved, origin); // a pin of the search has taken the place of the last one
            if (app != null && app.store != null) app.store = back;
            prefs(context).edit().putString("auto_pick", previousPick).apply();
        } catch (Exception changed) { /* the person has made another choice */ }
    }

    /**
     * The connection before a search was the free choice among several servers, and its server stands in a country that is left out
     * since then. The same choice begins again without that server now, and the core would take any other one, or none. So the
     * server itself is taken back, as one that a search has found and not one that the person has pinned.
     */
    private OpenNodes itself(OpenNodes before) {
        if (carrier == null || before.mode != OpenNodes.Mode.AUTO || !AwayStore.refused(context, before).contains(carrier)) return before;
        previousPick = brief(carrier);
        return before.choose(OpenNodes.Mode.PICKED, carrier);
    }

    @Override public Way back() {
        MainActivity app = activity();
        if (!ownsSession || !TunnelService.openSession() || origin == null || asking(app)
            || origin.broken()) return null;
        cancelDownload();
        cancelCheck();
        worn.clear();
        pending = null;
        denied = false;
        mute = false; // the connection from before goes on. When it is lost too, the next round asks
        String asked = country(context);
        boolean switched = !saved.state.save().equals(origin.save());
        if (switched) {
            origin = itself(origin);
            if (app == null ? !save(origin) : !app.save(origin)) return null;
            if (app != null) saved = app.store;
        }
        prefs(context).edit().putString("country", previous).putString("auto_pick", previousPick).apply();
        // Without a network nobody knows whether a server of that country lives.
        missed = Objects.equals(asked, previous) || !Trouble.servers(search.given()) ? null : asked;
        callsMissed = calls && Look.link(context) != null; // a network that has gone says nothing about the servers
        calls = false;
        gamesMissed = games && Look.link(context) != null;
        games = false;
        gamesSampled = 0;
        gamesEnd = 0;
        if (sought) { // the ticks stay on the page, and a lost connection must not wait for them
            unmet = site != null ? Trouble.Reason.SITE_SILENT : Trouble.Reason.SERVICES_SILENT;
            if (site == null) prefs(context).edit().putBoolean("services_rest", true).apply();
        }
        sought = false;
        cause = switched ? Events.Why.BACK : Events.Why.SILENT; // only if another server carried traffic for a moment
        if (returning != null) {
            missed = null; // the country was part of the way back, and nobody has asked for it
            if (Trouble.servers(search.given())) {
                unmet = Trouble.Reason.PREVIOUS_SILENT;
                silentAt = SystemClock.elapsedRealtime();
                main.postDelayed(this::refresh, Previous.LIMIT_MS + 250);
            }
        }
        former = returning = null;
        if (leaving) {
            if (Trouble.servers(search.given())) {
                unmet = Trouble.Reason.AVOIDED;
                if (TunnelService.changed == null) awayTold(TunnelService.lastKey());
            } else awayAsked = null; // the network was at fault, and the next look tries again
        }
        leaving = false;
        kept = pressed && Shield.doubled(context) && Pairs.chosen(saved.state);
        if (pressed) {
            vain = hunted;
            ended = search.given();
        }
        applied = originWay == null ? AutoWay.of(origin) : originWay;
        origin = null;
        remember("watch");
        if (applied == Way.OWN) Safety.over();
        finishRotate(!rotateAborted && TunnelService.health.good() ? Rotate.Outcome.NONE_FOUND : Rotate.Outcome.CANCELLED);
        upgrading = false;
        return applied;
    }

    @Override public void stop() {
        former = returning = last = null;
        awayTold(null);
        main.removeCallbacks(peek);
        main.removeCallbacks(upgradeTick);
        upgrading = false;
        finishRotate(Rotate.Outcome.CANCELLED);
        Safety.over();
        clearWork();
        worn.clear();
        Shield.again(); // even a failed attempt must not lend its consent to an automatic retry
        restore();
        origin = null;
        hid = false;
        games = gamesMissed = false;
        taskSearch = false;
        gamesSampled = 0;
        gamesEnd = 0;
        remember(null);
        stopOnGrant = ownsSession && asking(activity());
        if (ownsSession && !stopOnGrant && disconnectOnStop) disconnect();
        ownsSession = false;
        saved = null;
        Known.armWarm();
    }

    private void disconnect() {
        if (!TunnelService.openSession() || TunnelService.phase() == Recovery.Phase.HALTED) return;
        MainActivity app = activity();
        if (app != null) app.disconnect();
        else {
            try { context.startService(new Intent(context, TunnelService.class).setAction(TunnelService.STOP)); }
            catch (RuntimeException refused) {
                try {
                    context.stopService(new Intent(context, TunnelService.class));
                    PauseAlarm.cancel(context);
                    AutoNetWatch.manualOff(context);
                } catch (RuntimeException ignored) { }
            }
        }
    }

    @Override public void use(Way way) {
        if (AutoWay.strange(way) && !partner()) Safety.agree(); // it was allowed when it began, and a change on a page must not end the session
        cancelCheck();
        gamesEnd = 0;
        gamesSampled = 0;
        pending = null;
        applied = null;
        OpenNodes state = saved.state;
        if (returning != null) { // once, whatever way the search would try next
            if (returnAsked) none("no_key");
            else {
                returnAsked = true;
                check(returning.list, false);
            }
            return;
        }
        if (way == Way.WITHOUT_SERVER && hid) trial(state.choose(OpenNodes.Mode.ALONE, null));
        else if (way == Way.WITHOUT_SERVER) {
            judge();
            apply(state.choose(OpenNodes.Mode.ALONE, null));
        } else if (way == Way.OWN && !Shield.doubled(context) && !games && pinnedByHand(context, state) && !bare.contains(state.picked) && !state.picked.equals(avoid)) apply(state);
        else if (way == Way.OWN && away().isEmpty() && !Shield.doubled(context) && state.strangers.isEmpty() && bare.isEmpty() && avoid == null && wish() == null && !search.quiet()) apply(Pairs.without(state).choose(OpenNodes.Mode.AUTO, null));
        else if (way == Way.WARP) warping();
        else if (way == Way.TOR) tor(state.through(OpenNodes.TOR));
        else if (way == Way.PUBLIC) check(untried(ready()), true);
        else if (way == Way.RESERVE) {
            AutoWay run = search;
            new Thread(() -> {
                ReserveKeeper.sow(context);
                OpenNodes reserve = ReserveKeeper.load(context).list;
                main.post(() -> { if (run == search && run.current() == Way.RESERVE) check(untried(there(reserve)), false); });
            }, "reserve").start();
        } else {
            // AUTO would let the core try strangers too. Find a live personal key and pin just that one.
            AutoWay run = search;
            Task.Kind activeTask = TaskStore.get(context);
            new Thread(() -> {
                OpenNodes own = AutoWay.candidates(state, false);
                OpenNodes ordered = activeTask.measured() ? OpenNodes.of(Task.order(own.nodes, activeTask, sight)) : own;
                main.post(() -> {
                    if (run == search && run.current() == Way.OWN) check(there(ordered), false);
                });
            }, "own-keys").start();
        }
    }

    private OpenNodes untried(OpenNodes list) {
        OpenNodes answered = list.only(node -> !silent.contains(node.key)), rest = answered.only(node -> !tried.contains(node.key));
        if (!rest.nodes.isEmpty() || answered.nodes.isEmpty()) return rest;
        tried.clear(); // all of them had their turn, so the first one gets another
        return answered;
    }

    /** What the search has at hand. A hunt has chosen it by country already, and only what was seen elsewhere since then leaves. */
    private OpenNodes ready() {
        return hunted == null ? there(candidates) : candidates.only(node -> !bare.contains(node.key) && !asked().contains(node.key));
    }

    private Set<String> asked() { return ASKED.computeIfAbsent(hunted, code -> new HashSet<>()); }

    private boolean waits(OpenNodes.Node node) { return !tried.contains(node.key) && !silent.contains(node.key); }

    /** Tells a key that a search has pinned from the one that the person wants alone. Not the key itself. */
    private static String brief(String key) { return key.substring(0, 16); }

    /** The found server in place of the previous one that a search had added, or the list would grow with every loss. */
    private OpenNodes pinned(OpenNodes list, int index) {
        String key = list.nodes.get(index).key, before = prefs(context).getString("auto_pick", null);
        OpenNodes state = Pairs.without(saved.state);
        for (OpenNodes.Node node : state.nodes)
            if (saved.state.strangers.contains(node.key) && !node.key.equals(key) && brief(node.key).equals(before)) state = state.remove(node.key);
        if (list.strangers.contains(key)) addBounded(tried, key, MAX_TRACKED);
        prefs(context).edit().putString("auto_pick", brief(key)).apply();
        return AutoWay.pick(state, list, index);
    }

    private boolean save(OpenNodes choice) {
        try { saved = OpenStore.save(context, saved, choice); }
        catch (Exception failed) { return false; }
        return TunnelService.update(saved.state);
    }

    /**
     * The person has changed something on a page, and the session has taken it over. That ends neither the search nor the
     * watch, or a server that is lost later would not be replaced. Only another server, or none, is a choice of its own,
     * and from now on it is the one to watch.
     */
    private void adopt(MainActivity app) { adopted(app); }

    /** The same, and whether it was another choice. */
    private boolean adopted(MainActivity app) {
        if (app == null || app.store == null || MessageDigest.isEqual(saved.identity(), app.store.identity())) return false;
        OpenNodes next = app.store.state;
        boolean same = same(next, saved.state);
        if (!same && !TunnelService.openSession()) return false; // update() ends the search
        OpenNodes old = saved.state;
        saved = app.store;
        if (same) {
            // Whatever a search in vain puts back must not take the new settings away.
            try {
                if (origin != null) origin = origin.mode == OpenNodes.Mode.PICKED ? AutoWay.pick(next, origin, origin.index())
                    : origin.service != null ? next.through(origin.service) : next.choose(origin.mode, null);
            } catch (OpenNodes.Failure gone) { origin = next; }
            return false;
        }
        String key = TunnelService.lastKey();
        boolean kept = key != null && next.nodes.stream().anyMatch(node -> node.key.equals(key)); // and not just deleted
        Previous before = kept ? Previous.of(old, key, country(context), pinnedByHand(context, old), SystemClock.elapsedRealtime()) : null;
        taken(next);
        last = before;
        if (last != null) main.postDelayed(TunnelService::renotify, Previous.LIMIT_MS + 250);
        // One server alone, where two or sealed are wanted: the core has refused it already, so a pair is looked for at once.
        if (Shield.doubled(context) && !Pairs.chosen(next)) {
            applied = null;
            search.resume();
        } else if (Shield.doubled(context) && Pairs.chosenWarp(next) != Shield.sealed(context)) {
            applied = null;
            search.resume();
        }
        return true;
    }

    /** This choice of the person runs from now on. */
    private void taken(OpenNodes next) {
        finishRotate(Rotate.Outcome.CANCELLED);
        cause = Events.Why.HAND;
        former = returning = last = null;
        leaving = false;
        awayTold(null);
        upgrading = false;
        main.removeCallbacks(upgradeTick);
        clearWork();
        origin = null;
        games = gamesMissed = false;
        taskSearch = taskMissed = false;
        gamesSampled = 0;
        gamesEnd = 0;
        shown(false);
        TunnelService.hidden(context);
        hid = covers(next);
        ownsSession = true;
        search.watch(AutoWay.of(next));
        applied = search.chosen();
        remember("watch");
        watchLimits(PEEK_MS);
    }

    /** Remembers that sites see the phone after a change that nobody has asked for, also for the next start of the phone. */
    private void shown(boolean silently) { prefs(context).edit().putBoolean("shown", silently).apply(); }

    /** A running session takes the choice over also without the window. Only the first start needs it, for the permission. */
    private void apply(OpenNodes choice) {
        MainActivity app = activity();
        if (adopted(app) || !search.running()) return; // the person has chosen meanwhile
        if (search.rotating() && (TunnelService.sharing() || pinnedByHand(context, saved.state))) {
            rotateAborted = true;
            search.giveUp();
            return;
        }
        if (app == null ? !TunnelService.openSession() : app.starting()) {
            pending = choice;
            pendingWay = search.current();
            return;
        }
        pending = null;
        if (app != null && (app.store == null || !MessageDigest.isEqual(saved.identity(), app.store.identity()))
                || ownsSession && !TunnelService.openSession() || !ownsSession && app != null && !app.idle()) {
            ownsSession = false;
            search.cancel();
            return;
        }
        if (AutoWay.strange(search.current()) && !strangersAllowed()) {
            search.finish("consent_required");
            return;
        }
        // The person may have edited both lists while this candidate was being tested.
        choice = choice.apps(saved.state.only, saved.state.outside, saved.state.inside);
        if (app == null ? !save(choice) : !app.save(choice)) {
            search.finish("not_saved");
            return;
        }
        if (app != null) saved = app.store;
        if (ownsSession && !TunnelService.openSession()) { // update() has ended it rather than go on without a key
            ownsSession = false;
            search.finish("stopped");
            return;
        }
        applied = search.current();
        ownsSession = true;
        denied = false;
        if (hid && choice.mode == OpenNodes.Mode.ALONE) {
            hid = false;
            shown(true);
            TunnelService.visible(context);
        } else if (hid && choice.warp()) {
            hid = false;
            TunnelService.warp(context);
        }
        if (app == null) return;
        if (app.idle()) app.connect(); // save() already handed a running session the new choice
        if (asking(app)) paused = SystemClock.elapsedRealtime();
        else if (app.idle()) search.finish("stopped");
    }

    /**
     * What is here is tested at once, while fresh lists are on their way: the last list, the servers that came with the app
     * and those of an earlier search. The person waits for a download only when all of them are silent.
     */
    @Override public void collect() {
        if (!partner()) Safety.agree();
        cancelDownload();
        if (search.current() == Way.PUBLIC) {
            cancelCheck();
            pending = null;
            applied = null;
        }
        judge();
        candidates = null;
        furthest = false;
        wave = 0;
        widened = false;
        counted = all = 0;
        enough();
        Known.stop(); // its download asks for the same lists
        OpenNodes state = saved.state;
        if (returning != null) { // nothing has to be downloaded for it
            hunted = null;
            search.collected(1); // use() follows
            return;
        }
        hunted = wanted(context, state);
        stage = 0;
        if (hunted != null) {
            portion(true);
            return;
        }
        AutoWay run = search;
        Look.Download task = downloading = new Look.Download(context, state, 30_000, null).automatic();
        new Thread(() -> {
            ReserveKeeper.sow(context);
            OpenNodes old = Known.merge(Known.all(context), AutoWay.candidates(state, true, Known.seed(context)));
            main.post(() -> {
                if (downloading != task || run != search) return;
                boolean some = there(old).nodes.stream().anyMatch(this::waits);
                // A detour gives way to a fresh server only. An old list says that nothing can be downloaded yet.
                if (some && (!run.peeking() || Known.fresh(context, 60 * 60_000L))) {
                    downloading = null;
                    found(old);
                    // The lists are a megabyte, and on a slow line they took the time of the very test that makes them needless.
                    // When everybody here is silent further() asks for them at once.
                    if (!PhoneOptions.defer(context) && !Known.fresh(context, 60 * 60_000L) && search == run && search.current() == Way.PUBLIC)
                        main.postDelayed(listsLater = () -> {
                            if (search == run && run.current() == Way.PUBLIC && applied == null && pending == null && downloading == null && !furthest) download(false);
                        }, LISTS_LATER_MS);
                } else download(true);
            });
        }, "public-lists").start();
    }

    /**
     * The next servers of the chosen country. A tapped one comes first, then those that have shown this country, then a
     * portion of those that claim it in the lists, which are read before when they are old. Only when all of them are in
     * vain, a portion of those that name no country. A later search goes on behind these portions.
     */
    private void portion(boolean first) {
        String code = hunted, only = tapped;
        tapped = null;
        int step = only != null ? -1 : stage++;
        if (step > 2) {
            none("no_key");
            return;
        }
        Network network = context.getSystemService(ConnectivityManager.class).getActiveNetwork();
        long now = SystemClock.elapsedRealtime();
        if (!Objects.equals(askedIn, network) || now - askedAt > ASKED_MS) ASKED.clear(); // another network may let others through
        askedIn = network;
        askedAt = now;
        Set<String> skip = new HashSet<>(asked());
        skip.addAll(silent);
        skip.addAll(tried);
        if (avoid != null) skip.add(avoid);
        AutoWay run = search;
        Queue.Sight seen = sight;
        OpenNodes state = saved.state;
        // While a server carries the traffic it may bring the lists too, and for a hidden address nothing else may.
        Look.Download task = downloading = new Look.Download(context, state, READ_MS, null).automatic();
        if (ownsSession && TunnelService.health.state == Health.State.CONNECTED && state.index() >= 0) task.through(state.nodes.get(state.index()), state.hide);
        new Thread(() -> {
            java.util.List<OpenNodes.Node> found = Known.proven(context, code);
            int portion = ReserveKeeper.metered(context) ? SMALL : Known.PORTION;
            if (step < 0) found.removeIf(node -> !node.key.equals(only));
            else if (step == 0) found.removeIf(node -> skip.contains(node.key));
            else if (step == 2) {
                found = Known.there(context, code, portion, node -> skip.contains(node.key), seen, false, true);
                // Every one has had its turn, so the first ones get another.
                if (found.isEmpty()) found = Known.there(context, code, portion, node -> silent.contains(node.key) || node.key.equals(avoid), seen);
            } else {
                if (!PhoneOptions.defer(context) && Known.knownCount(context, code) < Known.FEW_COUNTRY) {
                    main.post(() -> {
                        if (downloading != task) return;
                        reading = true;
                        refresh();
                    });
                    Known.fetchCountry(context, code, task, () -> downloading == task && strangers(context));
                }
                if (!PhoneOptions.defer(context) && Known.old(context)) {
                    main.post(() -> {
                        if (downloading != task) return;
                        reading = true;
                        refresh();
                    });
                    Known.gather(context, task, () -> downloading == task && strangers(context));
                }
                found = Known.there(context, code, portion, node -> skip.contains(node.key), seen, true, false);
            }
            if (Safety.checkedOnly(context) || upgrading) found.removeIf(node -> !Verify.checked(node));
            Task.Kind activeTask = TaskStore.get(context);
            if (activeTask.measured()) found = Task.order(found, activeTask, seen);
            OpenNodes some = OpenNodes.strangers(found);
            main.post(() -> {
                if (downloading != task || run != search || !strangersAllowed()) return;
                downloading = null;
                reading = false;
                if (step > 0) for (OpenNodes.Node node : some.nodes) asked().remove(node.key);
                if (some.nodes.isEmpty() && step < 2) portion(first);
                else {
                    if (step == 2 && !widened) {
                        widened = true;
                        counted = all = 0;
                    }
                    candidates = some;
                    if (first) search.collected(some.nodes.size());
                    else if (search.current() == Way.PUBLIC && applied == null && pending == null) check(some, true);
                }
                refresh();
            });
        }, "public-lists").start();
    }

    /** Lists that have not been read in this hour. `first`: nothing is here, so the search has not begun to test yet. */
    private void download(boolean first) {
        OpenNodes state = saved.state;
        boolean restricted = limited();
        AutoWay run = search;
        Network before = context.getSystemService(ConnectivityManager.class).getActiveNetwork();
        // Under limits a list seldom arrives, and the person waits for the reason.
        Look.Download task = downloading = new Look.Download(context, state, restricted ? 12_000 : 25_000, null).automatic();
        new Thread(() -> {
            boolean more = Known.more(context, restricted);
            OpenNodes fresh = Known.renew(context, restricted, task, () -> downloading == task && strangers(context));
            OpenNodes all = Known.merge(Known.all(context), AutoWay.candidates(state, true, Known.seed(context)));
            main.post(() -> {
                if (downloading != task || run != search || !strangersAllowed()) return;
                // The lists were on their way through a network that has gone. In the present one they are asked for again.
                if (fresh.nodes.isEmpty() && lostNetwork(before, next -> download(first))) return;
                furthest = !more || fresh.nodes.isEmpty(); // a host that has just failed is not asked again in this search
                boolean wait = hungry;
                hungry = false;
                if (first) {
                    found(run.peeking() && !Known.fresh(context, 60 * 60_000L) ? OpenNodes.EMPTY : all);
                    return;
                }
                downloading = null;
                candidates = all;
                if (search.current() != Way.PUBLIC || applied != null || pending != null) return;
                CoreSession now = checking;
                if (now == null || !heard) fresher(fresh, wait);
                else main.postDelayed(listsLater = () -> { // he is opening the sites just now, and a new test would begin with nothing
                    if (search == run && checking == now && search.current() == Way.PUBLIC && applied == null && pending == null) fresher(fresh, false);
                }, LISTS_LATER_MS);
            });
        }, "public-lists").start();
    }

    private void fresher(OpenNodes fresh, boolean wait) {
        OpenNodes better = there(fresh).only(this::waits);
        if (!better.nodes.isEmpty()) { // more of them live than of the old ones that are being tested
            if (search.share() > .4) search.patient();
            cancelCheck();
            check(better, true);
        } else if (wait) further();
    }

    /** Every server of the last test is silent. Others that are here come next, then other lists, then another way. */
    private void further() {
        wave++;
        if (hunted != null) {
            portion(false);
            refresh();
            return;
        }
        OpenNodes rest = there(candidates).only(this::waits);
        if (!rest.nodes.isEmpty()) check(rest, true);
        else if (downloading != null) hungry = true;
        else if (furthest) none("no_key");
        else {
            furthest = true; // unless the lists say otherwise
            download(false);
            hungry = true;
        }
        refresh();
    }

    private void found(OpenNodes list) {
        downloading = null;
        candidates = list;
        search.collected(there(list).nodes.size());
        refresh();
    }

    /** Handles a core exit after the active network changed or another VPN took over. True when handled. */
    private boolean lostNetwork(Network before, java.util.function.Consumer<Network> retry) {
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        if (CoreSession.current(networks, before, false)) return false;
        Network next = networks.getActiveNetwork();
        if (next != null && !next.equals(before) && CoreSession.current(networks, next, false)) {
            search.elsewhere();
            judge(); // only approved sites may open there, or no longer
            retry.accept(next);
        }
        else search.finish("vpn".equals(Look.link(context)) ? "vpn_is_on" : "no_network");
        refresh();
        return true;
    }

    /** Whether a blocked site opens without a server at all. Until then the traffic stays closed rather than show the address. */
    private void trial(OpenNodes choice) {
        AutoWay run = search;
        Network network = context.getSystemService(ConnectivityManager.class).getActiveNetwork();
        checking = new CoreSession(context, choice, null, network,
            SystemClock.elapsedRealtime() + 35_000, report -> { }, null, result -> {
                checking = null;
                if (run != search || run.current() != Way.WITHOUT_SERVER) return;
                if (result != Pool.Check.PASSED && lostNetwork(network, next -> trial(choice))) return;
                if (result != Pool.Check.PASSED || hide()) run.fail("bypass_fails"); // the person may have left the page meanwhile
                else if (denied || TunnelService.health.state != Health.State.CONNECTED) apply(choice); // else a server has come back
                changed();
            });
        new Thread(checking, "test-bypass").start();
    }

    // ---- WARP and Tor ----

    /** Finds an address of WARP through which a page opens. Only then the session may use it. */
    private void warping() {
        AutoWay run = search;
        OpenNodes state = saved.state;
        Look.Download task = warping = new Look.Download(context, OpenNodes.EMPTY, 70_000, null);
        new Thread(() -> {
            OpenNodes.Node found = null;
            String code = "";
            try {
                found = Warp.find(context, state, task, (tried, all) -> {
                    if (warping != task) return;
                    done = tried;
                    total = all;
                    refresh();
                });
            } catch (OpenNodes.Failure failed) { code = failed.code; }
            OpenNodes.Node node = found;
            String problem = code;
            main.post(() -> {
                if (warping != task || run != search || run.current() != Way.WARP) return;
                warping = null;
                if (node == null || !Warp.accepted(context)) run.fail(node == null ? Trouble.code(problem) : "consent_required");
                else apply(saved.state.through(node));
                changed();
            });
        }, "warp").start();
    }

    /** Starts tor beside everything else and opens a page through it. The phone keeps its usual connection meanwhile. */
    private void tor(OpenNodes choice) {
        AutoWay run = search;
        String[] why = {""};
        CoreSession[] mine = {null};
        Network network = context.getSystemService(ConnectivityManager.class).getActiveNetwork();
        total = 100;
        checking = mine[0] = new CoreSession(context, choice, null, network,
            SystemClock.elapsedRealtime() + 265_000, report -> {
                if (checking != mine[0]) return;
                if (report.tor > done) {
                    done = report.tor;
                    run.moves();
                }
                if (!report.why.isEmpty()) why[0] = report.why;
                search.tick();
                refresh();
            }, null, result -> {
                if (checking != mine[0]) return;
                checking = null;
                if (run != search || run.current() != Way.TOR) return;
                if (result != Pool.Check.PASSED && lostNetwork(network, next -> tor(choice))) return;
                run.moves(); // the session opens the same way again, and faster
                if (result == Pool.Check.PASSED) apply(choice);
                else run.fail(Trouble.code(why[0]));
                changed();
            });
        new Thread(checking, "test-tor").start();
    }

    private Runnable settleFor = () -> { };

    /** A probe only identifies a candidate. The session still has to open a page through it. `more`: others may follow. */
    private void check(OpenNodes all, boolean more) {
        ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
        Network network = networks.getActiveNetwork();
        if (!CoreSession.current(networks, network, false)) {
            search.finish("vpn".equals(Look.link(context)) ? "vpn_is_on" : "no_network");
            refresh();
            return;
        }
        Way way = search.current();
        // Whatever is wanted, a country, services, a site or calls: of two servers a pair has to bring it.
        if (Shield.doubled(context)) {
            pairs(all, way, network, more);
            return;
        }
        if (all.nodes.isEmpty()) {
            if (hunted != null && more) further();
            else none("no_key");
            return;
        }
        AutoWay run = search;
        all = suited(all, needed(context, saved.state));
        String preferred = wave == 0 && !games && !calls && avoid == null && tapped == null
            ? Where.preferred(context, all, saved.state.hide, null) : null;
        if (way != Way.PUBLIC) {
            check(all.first(preferred), way, network, more);
            return;
        }
        // What the network was seen to close since the last test decides the order.
        Queue.Sight now = wave > 0 ? new Queue.Sight(sight.noDatagrams, sight.cuts, true) : sight;
        Queue.Kind known = wave > 0 ? null : learned.kind;
        Object mine = sorting = new Object();
        if (hunted != null) { // it has an order of its own
            check(all.first(preferred), way, network, more);
            return;
        }
        OpenNodes list = all;
        Task.Kind activeTask = TaskStore.get(context);
        new Thread(() -> {
            OpenNodes some = Known.ordered(context, list, now, known, activeTask).first(preferred);
            int most = ReserveKeeper.metered(context) ? SMALL : WAVE;
            OpenNodes wave = some.nodes.size() <= most ? some : OpenNodes.strangers(some.nodes.subList(0, most));
            main.post(() -> { if (run == search && run.current() == way && sorting == mine) check(wave, way, network, more); });
        }, "test-keys").start();
    }

    /** A server of the person is half of the pair that is looked for, so nobody has agreed to do without it. */
    private boolean partner() { return Shield.doubled(context) && !own().isEmpty(); }

    private java.util.List<OpenNodes.Node> own() {
        java.util.List<OpenNodes.Node> own = new java.util.ArrayList<>();
        for (OpenNodes.Node node : saved.state.nodes)
            if (!saved.state.strangers.contains(node.key) && !Pairs.pair(node)) own.add(node);
        return own;
    }

    /** Looks for two servers in a row (or a sealed server -> WARP route) among these and those that are known besides. */
    private void pairs(OpenNodes some, Way way, Network network, boolean more) {
        if (Shield.sealed(context)) {
            sealedPairs(some, way, network, more);
            return;
        }
        AutoWay run = search;
        run.patient(); // every page has twice the way
        java.util.List<OpenNodes.Node> own = own();
        String wanted = wanted(context, saved.state), first = Shield.first(context);
        Set<String> away = away();
        boolean strange = AutoWay.strange(way), later = Shield.ownLater(context);
        OpenNodes state = saved.state;
        Set<String> skip = new HashSet<>(silent);
        skip.addAll(worn);
        skip.addAll(bare);
        // A stranger's server in the place of the person's own one sees the sites. That is one question, and here is its moment.
        if (strange && !own.isEmpty() && own.stream().allMatch(node -> skip.contains(node.key)) && Safety.asks(context, state)) {
            mute = true;
            none("no_pair");
            refresh();
            return;
        }
        Queue.Sight now = sight;
        Queue.Kind known = learned.kind;
        Set<String> mine = new HashSet<>();
        for (OpenNodes.Node node : own) mine.add(node.key);
        Task.Kind activeTask = TaskStore.get(context);
        new Thread(() -> {
            // Behind the reserve of a closed network any server may stand, because only the first one has to be reached here.
            OpenNodes others = !strange ? OpenNodes.EMPTY : way == Way.RESERVE ? Known.welcome(context, Known.merge(some, Known.all(context))) : Known.ordered(context, Known.merge(some, Known.all(context)), now, known, activeTask);
            java.util.List<OpenNodes.Node> strangers = new java.util.ArrayList<>(others.nodes);
            boolean needChecked = Safety.checkedOnly(context) || upgrading;
            strangers.removeIf(node -> mine.contains(node.key) || Safety.bad(context, node) || needChecked && !Verify.checked(node) || closed(away, node));
            java.util.List<OpenNodes.Node> ownFiltered = new java.util.ArrayList<>(own);
            ownFiltered.removeIf(node -> needChecked && !Verify.checked(node) || closed(away, node));
            if (activeTask.measured()) {
                ownFiltered = Task.order(ownFiltered, activeTask, now);
                strangers = Task.order(strangers, activeTask, now);
            }
            Pairs.Quest quest = Pairs.quest(ownFiltered, strangers, later, first, wanted, node -> Known.place(context, node),
                node -> skip.contains(node.key), Known.met(context, state), Pairs.secondHosts(state));
            main.post(() -> { if (run == search && run.current() == way && checking == null) seek(quest, way, network, more); });
        }, "pairs").start();
    }

    /** Finds a UDP-capable first server -> Cloudflare WARP route. Registers strictly through a server when needed. */
    private void sealedPairs(OpenNodes some, Way way, Network network, boolean more) {
        if (!Warp.accepted(context)) {
            search.finish("consent_required");
            refresh();
            return;
        }
        AutoWay run = search;
        run.patient();
        java.util.List<OpenNodes.Node> own = own();
        String wanted = wanted(context, saved.state), first = Shield.first(context);
        Set<String> away = away();
        boolean strange = AutoWay.strange(way);
        boolean needChecked = Safety.checkedOnly(context) || upgrading;
        OpenNodes state = saved.state;
        Set<String> skip = new HashSet<>(silent);
        skip.addAll(worn);
        skip.addAll(bare);
        Queue.Sight now = sight;
        Queue.Kind known = learned.kind;
        Set<String> mine = new HashSet<>();
        for (OpenNodes.Node node : own) mine.add(node.key);
        // A search beside a running sealed connection takes the other registration, or it would steal the answers of that connection.
        String busy = TunnelService.openSession() && Pairs.chosenWarp(state) ? Pairs.warpKey(state.nodes.get(state.index())) : null;
        Task.Kind activeTask = TaskStore.get(context);
        new Thread(() -> {
            OpenNodes others = !strange ? OpenNodes.EMPTY : way == Way.RESERVE
                ? Known.welcome(context, Known.merge(some, Known.all(context)))
                : Known.ordered(context, Known.merge(some, Known.all(context)), now, known, activeTask);
            java.util.List<OpenNodes.Node> strangers = new java.util.ArrayList<>(others.nodes);
            strangers.removeIf(node -> mine.contains(node.key) || Safety.bad(context, node) || !Pairs.canCarryWarp(node) || needChecked && !Verify.checked(node) || closed(away, node));
            java.util.List<OpenNodes.Node> ownFiltered = new java.util.ArrayList<>(own);
            ownFiltered.removeIf(node -> !Pairs.canCarryWarp(node) || needChecked && !Verify.checked(node) || closed(away, node));
            if (activeTask.measured()) {
                ownFiltered = Task.order(ownFiltered, activeTask, now);
                strangers = Task.order(strangers, activeTask, now);
            }
            Map<String, Object> account = Warp.free(context, busy);
            if (account == null) {
                java.util.List<OpenNodes.Node> helpers = new java.util.ArrayList<>(ownFiltered);
                for (OpenNodes.Node sNode : strangers) if (helpers.size() < 24) helpers.add(sNode);
                if (helpers.isEmpty()) {
                    main.post(() -> {
                        if (run == search && run.current() == way) {
                            none("no_pair");
                            refresh();
                        }
                    });
                    return;
                }
                OpenNodes helperList = OpenNodes.EMPTY;
                for (OpenNodes.Node h : helpers) {
                    OpenNodes.Import one = OpenNodes.own(java.util.Collections.singletonList(h));
                    helperList = helperList.add(mine.contains(h.key) ? one : one.ofStrangers());
                }
                Look.Download task = warping = new Look.Download(context, OpenNodes.EMPTY, 70_000, null);
                try {
                    account = Warp.registerThrough(context, helperList, task);
                } catch (RuntimeException failed) {
                    main.post(() -> {
                        if (warping == task) warping = null;
                        if (run == search && run.current() == way) {
                            none("no_pair");
                            refresh();
                        }
                    });
                    return;
                } finally {
                    if (warping == task) warping = null;
                }
            }
            Pairs.Quest quest = Pairs.sealedQuest(ownFiltered, strangers, account, Warp.good(context),
                first, wanted, node -> Known.place(context, node), node -> skip.contains(node.key));
            main.post(() -> { if (run == search && run.current() == way && checking == null) seek(quest, way, network, more); });
        }, "sealed-pairs").start();
    }

    private void seek(Pairs.Quest quest, Way way, Network network, boolean more) {
        if (!quest.possible) {
            none("no_pair");
            refresh();
            return;
        }
        total = quest.list.nodes.size();
        java.util.List<Pairs.Found> found = new java.util.ArrayList<>();
        Map<Integer, Integer> answers = new java.util.HashMap<>();
        boolean[] pairTaskMissed = {false};
        Set<String> away = away();
        CoreSession[] mine = {null};
        CoreSession run = mine[0] = checking = new CoreSession(context, quest.list, null, network, SystemClock.elapsedRealtime() + 80_000, report -> {
            search.tick();
            if (search.current() == way && checking == mine[0]) {
                done = report.delays.size();
                answers.putAll(report.delays);
                found.clear();
                found.addAll(Away.pairs(report.couples, away));
                if (found.size() < report.couples.size()) barred = true;
                pairTaskMissed[0] = report.taskMissed;
            }
            refresh();
        }, null, result -> {
            if (checking != mine[0]) return;
            checking = null;
            if (search.current() != way) return;
            ConnectivityManager networks = context.getSystemService(ConnectivityManager.class);
            if (!CoreSession.current(networks, network, false) && lostNetwork(network, next -> seek(quest, way, next, more))) return;
            if (result == Pool.Check.PASSED && !found.isEmpty()) {
                if (pairTaskMissed[0] && search.moving() && taskSearch) {
                    taskMissed = true;
                    taskSearch = false;
                    search.giveUp();
                    refresh();
                    return;
                }
                taskMissed = pairTaskMissed[0];
                try {
                    OpenNodes choice = Pairs.choice(saved.state, quest, found, AutoWay.strange(way), worn);
                    if (choice == null) none("no_pair");
                    else {
                        prefs(context).edit().putString("auto_pick", brief(choice.picked)).apply();
                        apply(choice);
                    }
                } catch (OpenNodes.Failure invalid) { search.fail(invalid.code); }
            } else {
                // In another network the same servers may answer. A server of the person stays until it was silent itself.
                if (AutoWay.strange(way) && network.equals(context.getSystemService(ConnectivityManager.class).getActiveNetwork()))
                    for (int i = 0; i < quest.list.nodes.size(); i++)
                        if (!quest.mine(i) || answers.getOrDefault(i, 1) <= 0) addBounded(silent, quest.list.nodes.get(i).key, MAX_TRACKED);
                if (more && way == Way.PUBLIC && search.current() == way) further();
                else none("no_pair");
            }
            refresh();
        }).pairs(quest);
        Set<String> services = needed(context, saved.state);
        Map<String, Object> question = ServiceDesk.catalog(context).question(services);
        question.put("Proof", AutoWay.strange(way));
        Task.Kind activeTask = TaskStore.get(context);
        if (activeTask.measured()) {
            question.put("Task", activeTask.wire());
            if (!Task.allowVideoDownload(ReserveKeeper.metered(context), pressed)) question.put("TaskMetered", true);
        }
        run.needs(question);
        if (!services.isEmpty() && saved.state.hide) run.hiding();
        new Thread(run, "test-pairs").start();
    }

    private void check(OpenNodes list, Way way, Network network, boolean more) {
        sorting = null;
        heard = false;
        boolean strange = AutoWay.strange(way);
        Set<String> services = needed(context, saved.state);
        boolean asks = strange || !services.isEmpty(); // a free server has to open sites that are often blocked, and what is wanted
        total = list.nodes.size();
        if (hunted != null) {
            counted = 0;
            all = total;
        }
        String wanted = strange ? wanted(context, saved.state) : null; // then a server counts only when sites see this country behind it
        Set<String> away = wanted == null ? away() : java.util.Collections.emptySet(); // and here only when they do not see one of these
        boolean forGames = games;
        Task.Kind activeTask = TaskStore.get(context);
        boolean taskMode = !forGames && !calls && returning == null && activeTask.measured()
            && !(activeTask == Task.Kind.VIDEO && !Task.allowVideoDownload(ReserveKeeper.metered(context), pressed));
        if (forGames && gamesEnd == 0) gamesEnd = SystemClock.elapsedRealtime() + Calls.LIMIT_MS;
        long leftMs = forGames ? Math.max(0, gamesEnd - SystemClock.elapsedRealtime()) : 0;
        int priorSampled = gamesSampled;
        Map<Integer, Integer> measuredUdp = new java.util.LinkedHashMap<>();
        Map<Integer, Integer> measuredLoss = new java.util.LinkedHashMap<>();
        Map<Integer, Task.Sample> taskSamples = new java.util.LinkedHashMap<>();
        long[] taskStartMs = {0L};
        boolean[] engineTaskMissed = {false};
        boolean[] settled = {false};
        Known.Shown shown = strange ? new Known.Shown(context, list).whole() : new Known.Shown(context, list);
        int[] cut = {-1}, sure = {-1}; // the best server through which no page loads, and the best one of a country
        Set<OpenNodes.Node> alive = new java.util.LinkedHashSet<>(); // those through which one may
        Set<String> answeredKeys = new HashSet<>(), cutKeys = new HashSet<>();
        CoreSession[] mine = {null};
        Runnable settleTask = () -> {
            if (settled[0] || search.current() != way) return;
            settled[0] = true;
            main.removeCallbacks(settleFor);
            Task.Decision decision = Task.decide(activeTask, new java.util.ArrayList<>(taskSamples.values()));
            // One that stops halfway fits no task, but it is better than none, as in a search without a task.
            int picked = decision.picked >= 0 ? decision.picked : cut[0];
            if (picked >= 0 && picked < list.nodes.size()) {
                boolean matched = decision.picked >= 0 && decision.matched && !engineTaskMissed[0];
                if (!matched && search.moving() && taskSearch) {
                    taskMissed = true;
                    taskSearch = false;
                    if (checking != null) checking.cancel();
                    checking = null;
                    search.giveUp();
                    refresh();
                    return;
                }
                taskMissed = !matched;
                if (strange) shown.end();
                take(list, picked);
                return;
            }
            if (checking != null) checking.cancel();
            checking = null;
            if (strange) {
                sight = sight.observe(list.nodes, answeredKeys, cutKeys);
                for (OpenNodes.Node node : list.nodes) addBounded(silent, node.key, MAX_TRACKED);
                shown.end();
            }
            if (more && way == Way.PUBLIC && search.current() == way) further();
            else none("no_key");
            refresh();
        };
        Runnable settleGames = () -> {
            if (settled[0] || search.current() != way) return;
            settled[0] = true;
            main.removeCallbacks(settleFor);
            java.util.List<Calls.Measured> rows = new java.util.ArrayList<>();
            for (Map.Entry<Integer, Integer> entry : measuredUdp.entrySet()) {
                int idx = entry.getKey();
                if (idx >= 0 && idx < list.nodes.size()) {
                    rows.add(new Calls.Measured(list.nodes.get(idx).key, entry.getValue(), measuredLoss.getOrDefault(idx, -1)));
                }
            }
            String winner = Calls.pickBest(rows, gamesOriginKey, gamesOriginUdp, gamesOriginLoss);
            if (winner != null) {
                for (int i = 0; i < list.nodes.size(); i++) {
                    if (winner.equals(list.nodes.get(i).key)) {
                        if (strange) shown.end();
                        take(list, i);
                        return;
                    }
                }
            }
            if (checking != null) checking.cancel();
            checking = null;
            if (strange) {
                sight = sight.observe(list.nodes, answeredKeys, cutKeys);
                for (OpenNodes.Node node : list.nodes) addBounded(silent, node.key, MAX_TRACKED);
                shown.end();
            }
            if (more && way == Way.PUBLIC && search.current() == way && priorSampled + measuredUdp.size() < Calls.SAMPLE && SystemClock.elapsedRealtime() < gamesEnd) further();
            else none("no_key");
            refresh();
        };
        CoreSession run = mine[0] = checking = new CoreSession(context, list, null, network, SystemClock.elapsedRealtime() + (forGames ? Math.max(5_000, leftMs + 5_000) : asks ? 110_000 : 80_000), report -> {
            if (report.slow) search.patient();
            search.tick();
            if (search.current() != way || checking != mine[0]) {
                refresh();
                return;
            }
            done = report.delays.size();
            if (hunted != null) counted = Math.min(done, all);
            if (strange) shown.look(report);
            int best = -1, delay = Integer.MAX_VALUE, bestRaw = Integer.MAX_VALUE, spare = -1, second = Integer.MAX_VALUE;
            boolean bestChecked = false;
            int pendingChecked = 0;
            for (int idx = 0; idx < list.nodes.size(); idx++) {
                if (!report.delays.containsKey(idx) && Verify.checked(list.nodes.get(idx))) pendingChecked++;
            }
            int bestStar = -1, bestStarDelay = Integer.MAX_VALUE;
            java.util.List<int[]> goodPublic = way == Way.PUBLIC && !forGames ? new java.util.ArrayList<>() : null;
            Finds knownFinds = goodPublic != null ? Known.finds() : null;
            for (Map.Entry<Integer, Integer> row : report.delays.entrySet()) {
                if (row.getKey() >= list.nodes.size()) continue;
                OpenNodes.Node candidate = list.nodes.get(row.getKey());
                Known.measured(candidate.key, row.getValue());
                if (strange && row.getValue() <= 0) {
                    addBounded(silent, candidate.key, MAX_TRACKED);
                    addBounded(dead, candidate.key, MAX_TRACKED);
                }
                if (wanted != null && !report.stands(row.getKey(), wanted)) {
                    addBounded(silent, candidate.key, MAX_TRACKED);
                    if (hunted != null) addBounded(asked(), candidate.key, MAX_ASKED_KEYS);
                    continue;
                }
                if (Away.closed(away, report.places.get(row.getKey()))) { // the fastest one too
                    barred = true;
                    addBounded(strange ? silent : bare, candidate.key, MAX_TRACKED);
                    if (!strange) Known.seen(context, candidate.key, report.places.get(row.getKey())); // those of strangers are remembered with the others
                    continue;
                }
                if (row.getValue() <= 0) continue;
                answeredKeys.add(candidate.key);
                heard = true;
                // No page of proof comes through a server that stops halfway. It is better than none, unless something is wanted of it.
                boolean halfway = strange && report.cuts.contains(row.getKey());
                if (halfway) cutKeys.add(candidate.key);
                if (asks && !report.passed.contains(row.getKey()) && !(halfway && services.isEmpty())) continue;
                if (forGames) {
                    if (!halfway) {
                        alive.add(candidate);
                        int udpMs = report.udp.getOrDefault(row.getKey(), 0);
                        if (udpMs > 0) {
                            measuredUdp.put(row.getKey(), udpMs);
                            int lossVal = report.loss.getOrDefault(row.getKey(), -1);
                            if (lossVal >= 0) measuredLoss.put(row.getKey(), lossVal);
                        }
                    }
                    continue;
                }
                if (taskMode) {
                    if (report.taskMissed) engineTaskMissed[0] = true;
                    if (halfway) {
                        // As without a task. Beside a connection that works nothing worse is taken.
                        int place = way == Way.RESERVE ? row.getKey() : Verify.effectiveDelay(candidate, row.getValue());
                        if (!search.quiet() && place < second) {
                            spare = row.getKey();
                            second = place;
                        }
                    } else {
                        alive.add(candidate);
                        int kbpsVal = report.kbps.getOrDefault(row.getKey(), 0);
                        int udpVal = report.udp.getOrDefault(row.getKey(), 0);
                        int spreadVal = report.spread.getOrDefault(row.getKey(), -1);
                        int lossVal = report.loss.getOrDefault(row.getKey(), -1);
                        taskSamples.put(row.getKey(), new Task.Sample(row.getKey(), row.getValue(), kbpsVal, udpVal, spreadVal, lossVal, Verify.checked(candidate)));
                    }
                    continue;
                }
                // The order of the reserve says more than a delay: approved addresses are its first ones.
                boolean isChecked = Verify.checked(candidate);
                int rank = way == Way.RESERVE ? row.getKey() : Verify.effectiveDelay(candidate, row.getValue());
                if (halfway) {
                    if (rank < second) {
                        spare = row.getKey();
                        second = rank;
                    }
                } else {
                    alive.add(candidate);
                    if (goodPublic != null) {
                        Finds.Found foundRow = knownFinds.of(candidate.key);
                        if (foundRow != null && foundRow.star && rank < bestStarDelay) {
                            bestStar = row.getKey();
                            bestStarDelay = rank;
                        }
                        goodPublic.add(new int[]{row.getKey(), rank});
                    }
                    if (best < 0 || rank < delay
                            || way != Way.RESERVE && rank == delay && (isChecked && !bestChecked || isChecked == bestChecked && row.getValue() < bestRaw)) {
                        best = row.getKey();
                        delay = rank;
                        bestChecked = isChecked;
                        bestRaw = row.getValue();
                    }
                }
            }
            if (goodPublic != null && !goodPublic.isEmpty()) {
                if (bestStar >= 0) {
                    best = bestStar;
                } else {
                    long deviceSeed = Known.seed(context);
                    long bestHash = 0L;
                    int picked = -1;
                    for (int[] item : goodPublic) {
                        if (!Spread.good(item[1], delay)) continue;
                        long h = Spread.hash(deviceSeed, list.nodes.get(item[0]).key);
                        if (picked < 0 || Long.compareUnsigned(h, bestHash) < 0) {
                            picked = item[0];
                            bestHash = h;
                        }
                    }
                    if (picked >= 0) best = picked;
                }
                if (best >= 0) bestChecked = Verify.checked(list.nodes.get(best));
            }
            if (forGames) {
                if (strange && !alive.isEmpty()) ReserveKeeper.alive(context, alive);
                gamesSampled = priorSampled + measuredUdp.size();
                long elapsed = SystemClock.elapsedRealtime() - (gamesEnd - Calls.LIMIT_MS);
                if (Calls.enough(gamesSampled, 1, elapsed)) settleGames.run();
                refresh();
                return;
            }
            if (taskMode) {
                if (strange && !alive.isEmpty()) ReserveKeeper.alive(context, alive);
                if (report.taskMissed) engineTaskMissed[0] = true;
                if (spare >= 0) {
                    if (cut[0] < 0 && taskSamples.isEmpty())
                        main.postDelayed(settleFor = () -> { if (checking == mine[0] && search.current() == way) settleTask.run(); }, CUT_MS);
                    cut[0] = spare;
                    sight = new Queue.Sight(sight.noDatagrams, true);
                }
                int measuredCount = 0;
                for (Task.Sample sample : taskSamples.values()) {
                    if (activeTask == Task.Kind.VIDEO ? sample.kbps > 0 : sample.udpMs != 0) measuredCount++;
                }
                if (asks && !taskSamples.isEmpty() && taskStartMs[0] == 0L) {
                    taskStartMs[0] = SystemClock.elapsedRealtime();
                    main.removeCallbacks(settleFor);
                    main.postDelayed(settleFor = () -> { if (checking == mine[0] && search.current() == way) settleTask.run(); }, Task.EXTRA_BUDGET_MS);
                }
                if (asks && (measuredCount >= Task.CANDIDATES_MAX || (measuredCount >= Task.CANDIDATES_MIN && taskStartMs[0] > 0L && SystemClock.elapsedRealtime() - taskStartMs[0] >= 2_500L))) {
                    settleTask.run();
                }
                refresh();
                return;
            }
            if (best < 0 && spare >= 0) {
                // It has to do only when no better one answers soon.
                if (cut[0] < 0) main.postDelayed(settleFor = () -> { if (checking == mine[0] && search.current() == way) { if (strange) shown.end(); take(list, cut[0]); } }, CUT_MS);
                cut[0] = spare;
                sight = new Queue.Sight(sight.noDatagrams, true);
            }
            if (best >= 0) {
                if (strange) ReserveKeeper.alive(context, alive);
                if (wanted == null && (bestChecked || pendingChecked == 0 || way == Way.RESERVE)) {
                    if (strange) shown.end();
                    take(list, best);
                } else { // wait briefly for a checked server or more of this country
                    long waitMs = wanted != null ? MORE_MS : UNCHECKED_WAIT_MS;
                    if (sure[0] < 0 || bestChecked && !Verify.checked(list.nodes.get(sure[0]))) {
                        main.removeCallbacks(settleFor);
                        main.postDelayed(settleFor = () -> { if (checking == mine[0] && search.current() == way) { if (strange) shown.end(); take(list, sure[0]); } }, waitMs);
                    }
                    sure[0] = best;
                }
            }
            refresh();
        }, null, result -> {
            if (checking != mine[0]) return;
            checking = null;
            if (search.current() == way && lostNetwork(network, next -> check(list, way, next, more))) return;
            if (forGames) {
                settleGames.run();
                return;
            }
            if (taskMode) {
                settleTask.run();
                return;
            }
            // They all had their turn. A core that could not start names none of them, and one that is refused by a service
            // answers: both would come back at once and for ever.
            if (strange) {
                sight = sight.observe(list.nodes, answeredKeys, cutKeys);
                for (OpenNodes.Node node : list.nodes) addBounded(silent, node.key, MAX_TRACKED);
                shown.end();
            }
            if (sure[0] >= 0 && search.current() == way) take(list, sure[0]);
            else if (cut[0] >= 0 && search.current() == way) take(list, cut[0]);
            else if (more && way == Way.PUBLIC && search.current() == way) further();
            else none("no_key");
            refresh();
        });
        if (forGames) {
            main.removeCallbacks(settleFor);
            main.postDelayed(settleFor = () -> { if (checking == mine[0] && search.current() == way) settleGames.run(); }, leftMs);
        }
        if (wave == 0 && !games && !calls && avoid == null && tapped == null && !taskMode)
            run.remember(Where.preferred(context, list, saved.state.hide, null), false);
        if (strange) run.whole();
        if (asks) {
            Map<String, Object> question = ServiceDesk.catalog(context).question(services);
            question.put("Proof", strange);
            if (forGames) question.put("Calls", true);
            if (taskMode) question.put("Task", activeTask.wire());
            run.needs(question);
            if (!services.isEmpty() && saved.state.hide) run.hiding();
        } else if (forGames) {
            run.needs(java.util.Collections.singletonMap("Calls", true));
        } else if (taskMode) {
            run.needs(java.util.Collections.singletonMap("Task", activeTask.wire()));
        }
        if (wanted != null || !away.isEmpty()) run.places();
        new Thread(run, "test-keys").start();
    }

    private void take(OpenNodes list, int index) {
        main.removeCallbacks(settleFor);
        if (checking != null) checking.cancel();
        checking = null;
        Set<String> services = needed(context, saved.state);
        if (!services.isEmpty()) ServiceDesk.works(list.nodes.get(index).key, services);
        try {
            if (returning != null && returning.byHand) { // "only this server" again, and not one that a search has found
                prefs(context).edit().remove("auto_pick").apply();
                apply(AutoWay.pick(Pairs.without(saved.state), list, index));
            } else apply(pinned(list, index));
        }
        catch (OpenNodes.Failure invalid) { search.fail(invalid.code); }
    }

    /** Without servers in countries that the services leave out, as long as there are others. */
    private void scheduleUpgrade() {
        main.removeCallbacks(upgradeTick);
        if (context == null || saved == null || search.running() || TunnelService.alone()
                || TunnelService.health.state != Health.State.CONNECTED
                || TunnelService.sharing()
                || pinnedByHand(context, saved.state)
                || !Boolean.FALSE.equals(Safety.serverChecked())) return;
        ConnectivityManager cm = context.getSystemService(ConnectivityManager.class);
        Network net = cm == null ? null : cm.getActiveNetwork();
        if (net == null || net.equals(upgradedNet)) return;
        main.postDelayed(upgradeTick, UPGRADE_MS);
    }

    private void beginUpgrade() {
        if (context == null || saved == null || search.running() || TunnelService.alone()
                || TunnelService.health.state != Health.State.CONNECTED
                || TunnelService.sharing()
                || pinnedByHand(context, saved.state)
                || !Boolean.FALSE.equals(Safety.serverChecked())) return;
        ConnectivityManager cm = context.getSystemService(ConnectivityManager.class);
        Network net = cm == null ? null : cm.getActiveNetwork();
        if (net == null || net.equals(upgradedNet)) return;
        upgradedNet = net;
        beginRotate(context, saved, outcome -> { upgrading = false; }, true);
    }

    private OpenNodes suited(OpenNodes list, Set<String> services) {
        if (services.isEmpty()) return list;
        Services catalog = ServiceDesk.catalog(context);
        OpenNodes rest = list.only(node -> !catalog.outside(services, Known.place(context, node)));
        return rest.nodes.isEmpty() ? list : rest;
    }
}
