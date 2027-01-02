// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import android.content.Context;
import android.content.Intent;
import android.net.TrafficStats;
import android.os.SystemClock;
import android.provider.Settings;
import java.util.List;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.check.Safety;
import org.proxyworkbench.vpn.check.ServiceDesk;
import org.proxyworkbench.vpn.check.Services;
import org.proxyworkbench.vpn.screens.AwayScreen;
import org.proxyworkbench.vpn.screens.FirstScreen;
import org.proxyworkbench.vpn.screens.SignInScreen;
import org.proxyworkbench.vpn.screens.keys.AddScreen;
import org.proxyworkbench.vpn.screens.keys.KeysScreen;
import org.proxyworkbench.vpn.screens.settings.WarpScreen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.AutoWay;
import org.proxyworkbench.vpn.search.AwayStore;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.search.Finds;
import org.proxyworkbench.vpn.search.Known;
import org.proxyworkbench.vpn.search.Must;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.search.Tor;
import org.proxyworkbench.vpn.search.Warp;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.session.Rate;
import org.proxyworkbench.vpn.ui.Ui;

/**
 * Everything that the pages show and do, without a word about how it works. Main thread only. Nothing here blocks.
 *
 * A page asks now() in refresh(), which MainActivity calls after every change, and draws what it gets. Every value
 * is immutable. No text of this class has the word "key".
 */
public final class Model extends Moment {
    /** A change of the network takes a moment, and that is no failure. */
    private static final long CHANGE_MS = 6_000;
    private static final android.os.Handler MAIN = new android.os.Handler(android.os.Looper.getMainLooper());
    private static final Runnable AGAIN = () -> { if (TunnelService.changed != null) TunnelService.changed.run(); };

    private static Rate rate = new Rate();
    private static Runnable meter;
    private static String countriesKey;
    private static List<Countries.Country> countriesCache = java.util.Collections.emptyList();

    private Model() { }

    /** Releases cached country rows when the UI is hidden or memory is low. */
    public static void trimMemory() {
        countriesKey = null;
        countriesCache = java.util.Collections.emptyList();
    }

    // ---- The main page ----

    public static Now now(MainActivity app) {
        Facts facts = new Facts();
        Health health = facts.health = TunnelService.health;
        facts.nodes = app.state();
        facts.search = AutoRun.view();
        facts.progress = AutoRun.progress();
        facts.exit = TunnelService.exit;
        if (AutoRun.present() != null) {
            facts.quiet = true;
            health = facts.health = AutoRun.present();
            facts.exit = AutoRun.presentExit();
        }
        facts.wanted = country(app);
        facts.missed = AutoRun.missed();
        facts.unmet = AutoRun.unmet();
        if (!ServiceDesk.ticked(app).isEmpty()) {
            facts.services = new java.util.ArrayList<>(services(app));
            facts.services.removeIf(row -> !row.needed);
        }
        // The question comes back after a search in which they were allowed, but the page must not say that they were not tried.
        facts.asks = AutoRun.asks(app, facts.nodes, facts.missed == null ? facts.wanted : facts.missed) 
            && (Shield.doubled(app) || facts.search.mark(AutoWay.Way.PUBLIC) != AutoWay.Mark.FAILED); // of two servers: only the pairs with the own one were tried
        facts.others = others(app) && !facts.asks;
        facts.kept = AutoRun.kept() && health.pair;
        facts.proving = TunnelService.proving();
        facts.mine = !AutoRun.question(app).isEmpty();
        facts.doubled = Shield.doubled(app);
        facts.tor = Tor.here(app) && !Tor.on(app) && !facts.doubled; // each of these is one server
        facts.warp = !Warp.accepted(app) && !facts.doubled;
        facts.readable = app.store != null;
        facts.starting = app.starting();
        facts.on = TunnelService.active >= 0;
        facts.portal = !health.good() && Look.portal(app);
        if (facts.on && !TunnelService.openSession()) facts.pool = TunnelService.phase();
        long changing = health.since + CHANGE_MS - SystemClock.elapsedRealtime();
        facts.changing = facts.on && health.worked && health.state == Health.State.NO_NETWORK && changing > 0;
        MAIN.removeCallbacks(AGAIN);
        if (facts.changing) MAIN.postDelayed(AGAIN, changing);
        facts.refused = !app.failure.isEmpty();
        facts.locked = app.locked;
        facts.ended = TunnelService.broke();
        return at(facts);
    }

    /** The big button: cancels a search, disconnects or connects. When asked() is false, show the question instead. */
    public static void press(MainActivity app) {
        if (AutoRun.view().running() && AutoRun.present() == null) AutoRun.cancel(app);
        else if (!app.idle()) app.disconnect();
        else if (asked(app)) connect(app);
    }

    private static void connect(MainActivity app) {
        dismissSummary();
        app.say("", Ui.IDLE);
        Shield.again();
        AutoRun.start(app, others(app));
    }

    /** In-memory summary of the most recently ended connection, shown once on the main page. */
    public static SessionSummary.Summary lastSummary() { return TunnelService.sessionSummary.current(); }

    public static void dismissSummary() { TunnelService.sessionSummary.clear(); }

    public static String summaryKey() {
        SessionSummary.Summary s = lastSummary();
        return s == null ? "" : s.country + ":" + s.durationMs + ":" + s.bytes;
    }

    /** A button of a failure. */
    public static void take(MainActivity app, Trouble.Help help) {
        switch (help) {
            case RETRY:
                if (AutoRun.unmet() == Trouble.Reason.AVOIDED) {
                    AutoRun.leaveAgain(app);
                    break;
                }
                if (AutoRun.site() != null && (AutoRun.unmet() == Trouble.Reason.SITE_SILENT || AutoRun.view().reason().equals(AutoWay.SITE))) seekSite(app, AutoRun.site());
                else if (AutoRun.unmet() != null) seekServices(app);
                else if (AutoRun.missed() == null) connect(app);
                else choose(app, AutoRun.missed());
                break;
            case FASTEST:
                choose(app, null);
                if (app.idle()) connect(app);
                break;
            case ONE_SERVER: Shield.lower(app); break;
            case TRUST:
                AutoRun.trust(app);
                if (!TunnelService.openSession()) connect(app);
                break;
            case WAIT: AutoRun.waits(); break;
            case ANY_SERVER:
                ServiceDesk.untick(app);
                if (AutoRun.unmet() != null) AutoRun.need(app, "", false);
                else connect(app);
                break;
            case SIGN_IN: app.open(new SignInScreen()); break;
            case COUNTRIES: app.open(new AwayScreen()); break;
            case DATE: app.launch(new Intent(Settings.ACTION_DATE_SETTINGS), -1, "error_generic"); break;
            case OTHER_NETWORK: app.networks(); break;
            case SETTINGS: app.vpnSettings(); break;
            case OWN_SERVER: app.open(new AddScreen()); break;
            case ALLOW_OTHERS:
                app.consent(Lang.t(now(app).reason == Trouble.Reason.OWN_SILENT ? "safe_ask" : "way_risk"), Lang.t("allow_public"), () -> {
                    Safety.agree();
                    AutoRun.strangers(app, true);
                    take(app, Trouble.Help.RETRY); // the same search, now with them
                });
                break;
            case TOR: tor(app, () -> connect(app)); break;
            case WARP: app.open(new WarpScreen()); break;
            case RESET: app.confirm(Lang.t("keys_delete_all_ask"), Lang.t("delete"), () -> KeysScreen.clear(app));
        }
    }

    // ---- Two more ways, each with its own question ----

    /** Asks whether the Tor network may be used from now on, and then does the rest. */
    public static void tor(MainActivity app, Runnable then) {
        app.confirm(Lang.join(Lang.t("tor_hint") + ".", Lang.t("tor_ask_more")), Lang.t("tor_yes"), () -> {
            Tor.on(app, true);
            then.run();
        });
    }

    /** From the pages of these ways: a search that begins with this one. A connection that works goes on until then. */
    public static void first(MainActivity app, AutoWay.Way way) {
        if (!app.readable()) return;
        if (way == AutoWay.Way.TOR && !Tor.on(app)) {
            tor(app, () -> first(app, way));
            return;
        }
        if (TunnelService.active >= 0 && !TunnelService.openSession() || app.starting()) {
            app.say(Lang.t("error_busy"), Ui.WAIT);
            return;
        }
        if (AutoRun.view().running()) AutoRun.cancel(app);
        app.home("", Ui.IDLE);
        AutoRun.first(app, way);
    }

    // ---- The only question ----

    /** Whether the person has answered if servers of other people may be used. */
    public static boolean asked(Context context) { return AutoRun.asked(context); }

    /** The answer. The first one connects at once. Later the settings change it with the same call. */
    public static void agree(MainActivity app, boolean others) {
        boolean first = !asked(app);
        AutoRun.strangers(app, others);
        if (first && app.idle() && app.readable()) connect(app);
    }

    public static boolean others(Context context) { return AutoRun.strangers(context); }

    // ---- Countries ----

    /** Own countries first, then the checked ones by speed, then every other one that a list names. Empty while nothing is known: see loading(). */
    public static List<Countries.Country> countries(MainActivity app) {
        boolean others = others(app);
        String chosen = country(app);
        Countries.Order order = order(app);
        OpenNodes state = app.state();
        int storeHash = app.store == null ? 0 : java.util.Arrays.hashCode(app.store.identity());
        String key = Known.version() + ":" + state.nodes.size() + ":" + state.picked + ":" + chosen + ":"
            + others + ":" + order.name() + ":" + Lang.t("language_code") + ":" + storeHash;
        if (key.equals(countriesKey)) return countriesCache;
        List<Countries.Country> built = Countries.list(servers(app), Known.claimed(app, others), chosen, order);
        countriesKey = key;
        countriesCache = built;
        return built;
    }

    /** The page of one country at this moment. */
    public static Countries.Place place(MainActivity app, String code) {
        Now now = now(app);
        String picked = app.state().picked, why = AutoRun.vain(app, code);
        boolean here = code.equals(country(app)), looks = here && AutoRun.view().running() && AutoRun.present() == null;
        boolean there = !looks && code.equals(Countries.seen(now, picked == null ? null : Known.finds().of(picked)));
        // The main page may know more, such as a permission that Android has not got.
        Trouble.Reason ended = here && now.state == State.FAILED ? now.reason : why == null ? null : Trouble.of(why);
        Countries.Stage stage = Countries.stage(looks, code.equals(AutoRun.reading()), AutoRun.progress().step(), there, ended);
        boolean rest = stage == Countries.Stage.REST;
        long time = System.currentTimeMillis();
        List<Countries.Country> near = new java.util.ArrayList<>();
        if (stage == Countries.Stage.VAIN && others(app)) {
            java.util.Map<String, Integer> working = Known.finds().working(time);
            working.keySet().removeAll(AwayStore.of(app));
            for (String other : Finds.near(code, working.keySet(), 3)) near.add(new Countries.Country(other, 1, 0, false, working.get(other), false));
        }
        return new Countries.Place(stage, AutoRun.counted(), AutoRun.all(), AutoRun.asked(code), TunnelService.health.good() && !there,
            now.hidden, ended == Trouble.Reason.COUNTRY_SILENT, there ? picked : null, others(app) ? Known.finds().in(code, time) : java.util.Collections.emptyList(), near,
            rest ? ended : null, rest && ended != null && now.state == State.FAILED ? Countries.help(now.help) : null, looks && AutoRun.widened(), AutoRun.extra(code), !looks && AutoRun.more(app, code));
    }

    /** Asks further servers of a country beside the connection, which stays where it is. */
    public static void more(MainActivity app, String code) { AutoRun.extend(app, code); }

    /** The page with these servers is closed. */
    public static void enough() { AutoRun.enough(); }

    /** Every test costs a little, so on mobile data nothing begins without a tap. */
    public static boolean metered(MainActivity app) { return org.proxyworkbench.vpn.search.ReserveKeeper.metered(app); }

    /** When the lists of servers were read, or 0. */
    public static long listed() { return Known.read(); }

    public static Countries.Order order(MainActivity app) {
        String saved = app.getSharedPreferences("screen", android.content.Context.MODE_PRIVATE).getString("countries", "");
        for (Countries.Order order : Countries.Order.values()) if (order.name().equals(saved)) return order;
        return Countries.Order.SPEED;
    }

    public static void order(MainActivity app, Countries.Order order) {
        app.getSharedPreferences("screen", android.content.Context.MODE_PRIVATE).edit().putString("countries", order.name()).apply();
    }

    /** The connection leads to this country already, and from now on the person wants it. */
    public static void stay(MainActivity app, String code) { AutoRun.stay(app, code); }

    /**
     * Looks for a server of this country now. `server`: the key of one to try first, or null. `other`: not the present one.
     * Asks for the consent before anything else when nobody has answered that question yet.
     */
    public static void hunt(MainActivity app, String code, String server, boolean other) {
        if (!app.readable()) return;
        if (AwayStore.closed(app, code)) { // chosen by hand after all, which counts more once the person has said so
            AwayStore.ask(app, code, () -> hunt(app, code, server, other));
            return;
        }
        if (!asked(app)) {
            choose(app, code);
            app.open(new FirstScreen());
            return;
        }
        boolean own = false;
        for (Countries.Server row : servers(app)) own |= row.own && code.equals(row.code);
        dismissSummary();
        app.say("", Ui.IDLE);
        if (own || others(app)) AutoRun.hunt(app, code, server, other);
        else app.consent(Lang.t("way_risk"), Lang.t("allow_public"), () -> {
            AutoRun.strangers(app, true);
            AutoRun.hunt(app, code, server, other);
        });
    }

    private static List<Countries.Server> servers(MainActivity app) { return Known.servers(app, app.state(), others(app)); }

    /** The chosen country, or null for the fastest of all. */
    public static String country(MainActivity app) { return AutoRun.wanted(app, app.state()); }

    /**
     * Two letters, or null for the fastest. Remembered. When something runs or a search is under way it moves there
     * at once, otherwise the next press uses it. If no server there answers, the connection before the move goes on,
     * now() is CONNECTED with COUNTRY_SILENT, and the choice is the previous one again.
     */
    public static void choose(MainActivity app, String code) { AutoRun.choose(app, code); }

    /**
     * Call when the page Countries opens. Loads the list of servers if none is here and the person allows servers of
     * other people. The page is refreshed when it comes.
     */
    public static void openCountries(MainActivity app) { Known.open(app); }

    /** The list is on its way: show a quiet line instead of an empty page. */
    public static boolean loading() { return Known.loading(); }

    /** Servers that say nothing about their country. They serve only the choice "fastest". */
    static int elsewhere(MainActivity app) { return Countries.elsewhere(servers(app)); }

    // ---- AI services ----

    /** All of them, always in the same order, with the ticks of the person and the last answers. */
    public static List<Services.Row> services(MainActivity app) { return ServiceDesk.rows(app); }

    /** A tick. It is only stored: seekServices() uses it, and so does the big button. */
    public static void need(MainActivity app, String id, boolean on) { AutoRun.need(app, id, on); }

    /**
     * Looks for a server with which all ticked ones work. Without a connection it connects. Otherwise the present one goes on
     * until such a server is found. When there is none, now() is CONNECTED with SERVICES_SILENT.
     */
    public static void seekServices(MainActivity app) {
        app.say("", Ui.IDLE);
        AutoRun.seek(app);
    }

    /** Up to Must.MOST sites that the next server has to open. An empty list asks nothing of it. The search begins with seekServices(). */
    public static void mustOpen(MainActivity app, List<String> sites) {
        ServiceDesk.sites(app, sites);
        AutoRun.need(app, "", false);
    }

    public static List<String> mustOpen(MainActivity app) { return ServiceDesk.sites(app); }

    /** Why the search has ended, with the names of the sites when it was only about them. */
    public static String why(MainActivity app, Trouble.Reason reason) {
        if (Shield.sealed(app)) {
            if (reason == Trouble.Reason.NO_PAIR) return Lang.t("seal_no_pair");
            if (reason == Trouble.Reason.NO_PAIR_CLOSED) return Lang.t("seal_no_pair_closed");
        }
        if (reason == Trouble.Reason.NOT_ALLOWED && !app.failure.isEmpty()) return app.failure;     // it knows whether Android has asked at all
        List<String> sites = mustOpen(app);
        return reason == Trouble.Reason.SERVICES_SILENT && !sites.isEmpty() && ServiceDesk.ticked(app).isEmpty() ? Must.none(sites) : reason.text();
    }

    /** The same for a server through which one site opens. It is a wish for this search alone. */
    public static void seekSite(MainActivity app, String host) {
        app.say("", Ui.IDLE);
        AutoRun.seek(app, host);
    }

    /** Asks all of them now, through the server in use or as this phone itself. The page is refreshed when they have answered. */
    public static void askServices(MainActivity app) { ServiceDesk.ask(app); }

    /** Whether askServices() would show the address of this phone, although the person never wants that. It asks first then. */
    public static boolean servicesWouldShow(MainActivity app) { return ServiceDesk.shows(app); }

    public static boolean askingServices() { return ServiceDesk.asking(); }

    /** Whether the answers are those to the server in use. Otherwise the services have seen this phone itself. */
    public static boolean servicesThroughServer(MainActivity app) { return ServiceDesk.through(app); }

    // ---- Speed ----

    /** From resumed() of the page with the graphs. `drawn` runs once a second after a new sample. */
    public static void watch(Context context, Runnable drawn) {
        unwatch();
        rate = new Rate();
        meter = new Runnable() {
            @Override public void run() {
                int uid = android.os.Process.myUid();
                rate.sample(TrafficStats.getUidRxBytes(uid), TrafficStats.getUidTxBytes(uid), SystemClock.elapsedRealtime());
                MAIN.postDelayed(this, 1000);
                drawn.run();
            }
        };
        meter.run();
    }

    /** From leave() and paused(). Nothing is counted in the background. */
    public static void unwatch() {
        if (meter != null) MAIN.removeCallbacks(meter);
        meter = null;
    }

    public static Rate rate() { return rate; }

    // ---- Settings ----

    /** All sites go through the server. This is the default. False: only blocked sites do, the others see this phone. */
    public static boolean everything(MainActivity app) { return app.state().everything; }

    /** False when it could not be saved: draw the old value again. "Only blocked sites" also ends alwaysHide(). */
    public static boolean everything(MainActivity app, boolean all) {
        if (!all && Shield.level(app) == Shield.Level.TWO) {
            app.say(Lang.t("guard_all_sites"), Ui.WAIT);
            return false;
        }
        if (!all && Shield.level(app) == Shield.Level.SEALED) {
            app.say(Lang.t("seal_all_sites"), Ui.WAIT);
            return false;
        }
        return app.save(app.state().rules(all, app.state().quic));
    }

    /** "Always hide my address": without a server nothing opens, and all sites go through it. Off by default. */
    public static boolean alwaysHide(MainActivity app) { return app.state().hide; }

    public static boolean alwaysHide(MainActivity app, boolean on) {
        boolean bare = on && TunnelService.openSession() && (app.state().mode == OpenNodes.Mode.ALONE || app.state().warp());
        if (!app.save(app.state().hide(on))) return false;
        if (bare) connect(app); // sites see this phone now, so look for a server
        return true;
    }

    /** Zero only when every app will use the next connection. */
    public static int apart(MainActivity app) {
        OpenNodes state = app.state();
        return !state.only && state.outside.isEmpty() ? 0 : state.packages().split(",").length;
    }

    /** Some sites go past the server and see this phone, as the person has chosen on the page RoutesScreen. */
    public static boolean past(MainActivity app) { return !app.state().hide && !app.state().direct.isEmpty(); }

    /** Names of ads and trackers are refused in every app that uses the VPN. Off by default. */
    public static boolean blockAds(MainActivity app) { return app.state().ads; }

    public static boolean blockAds(MainActivity app, boolean on) { return app.save(app.state().blockAds(on)); }

    /** The person's own servers, for the page "own server". */
    public static int ownServers(MainActivity app) { return KeysScreen.own(app.state()).size(); }

    // ---- Games and calls ----

    public static void findForGames(MainActivity app) {
        app.say("", Ui.IDLE);
        AutoRun.forGames(app);
    }

    public static boolean findingForGames() { return AutoRun.gamesRunning(); }

    public static boolean gamesMissed() { return AutoRun.gamesMissed(); }

    public static int gamesSampled() { return AutoRun.gamesSampled(); }
}
