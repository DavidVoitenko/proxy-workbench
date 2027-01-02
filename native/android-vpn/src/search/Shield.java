// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import android.content.Context;
import android.content.SharedPreferences;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.PassingStore;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.screens.FirstScreen;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.state.Model;

/**
 * The level of protection that the person has chosen. It holds until the person changes it: when two servers in a row
 * cannot be found, nothing falls back to one by itself.
 */
public final class Shield {
    public enum Level { ONE, SEALED, TWO }

    /** The person has agreed to one server for this connection only. Never saved. */
    private static volatile boolean once;

    private Shield() { }

    private static SharedPreferences memory(Context context) { return context.getSharedPreferences("guard", Context.MODE_PRIVATE); }

    public static Level level(Context context) {
        String saved = memory(context).getString("level", null);
        if ("SEALED".equals(saved)) return Level.SEALED;
        return "TWO".equals(saved) ? Level.TWO : Level.ONE;
    }

    /** Nothing but a pair or sealed chain may carry the traffic now. Any thread. */
    public static boolean doubled(Context context) { return level(context) != Level.ONE && !once; }

    /** Only a sealed chain (server -> WARP) may carry the traffic now. Any thread. */
    public static boolean sealed(Context context) { return level(context) == Level.SEALED && !once; }

    /** Only a two-server pair may carry the traffic now. Any thread. */
    public static boolean two(Context context) { return level(context) == Level.TWO && !once; }

    /** A protected level is wanted, and one server carries the connection: by consent, or because the search beside it was in vain. */
    public static boolean single(Context context) {
        Health health = TunnelService.health;
        return level(context) != Level.ONE && !bare(context) && (once ? TunnelService.active >= 0 : TunnelService.openSession() && health.good() && !health.pair);
    }

    /** A protected level is wanted, and the connection from before goes on without any: sites see this phone. */
    public static boolean bare(Context context) {
        return level(context) != Level.ONE && TunnelService.openSession() && TunnelService.health.state == Health.State.BYPASS;
    }

    /**
     * Whether this phone may contact a saved server itself while it looks for something else. One that can be the second of two
     * must not hear from it, and the helpers of a download are chosen by the core without a question.
     */
    public static boolean direct(Context context, OpenNodes.Node node) {
        if (level(context) == Level.SEALED) return true;
        return !doubled(context) || Pairs.pair(node) || !Pairs.sealed(node.options, true) || !ownLater(context) && AutoRun.strangers(context);
    }

    /** Whether a page has to ask before this phone itself opens a site: by the setting, or because two servers were chosen to hide it. */
    public static boolean unseen(MainActivity app) {
        if (level(app) == Level.SEALED) return true;
        return app.state().hide || level(app) == Level.TWO;
    }

    public static void again() { once = false; }

    /** Drops saved level back to ONE (for example when Cloudflare terms consent is withdrawn). */
    public static void resetToOne(Context context, OpenNodes state) {
        memory(context).edit().putString("level", Level.ONE.name()).apply();
        once = false;
        PassingStore.expire(context, state);
    }

    /** A connection that works goes on until the new way has opened a page. */
    public static void choose(MainActivity app, Level level) {
        if (level == level(app)) return;
        if (level == Level.SEALED && !Warp.accepted(app)) return;
        // Two servers or sealed for some sites and none for the others would not be what the page promises.
        if ((level == Level.TWO || level == Level.SEALED) && !app.state().everything && !Model.everything(app, true)) return;
        memory(app).edit().putString("level", level.name()).apply();
        once = false;
        PassingStore.expire(app, app.state());
        TunnelService.settle(); // what has gone past the VPN by itself comes back before the new way is found
        renew(app);
    }

    /** "Connect through one server", the answer to the question of the main page. */
    public static void lower(MainActivity app) {
        if (app.state().hide || level(app) != Level.TWO && level(app) != Level.SEALED) return;
        once = true;
        AutoRun.start(app, Model.others(app));
    }

    /** Looks for a new way beside a running connection. Without one the next press does. */
    public static void renew(MainActivity app) {
        if (TunnelService.openSession() || AutoRun.view().running()) AutoRun.start(app, Model.others(app));
        else if (TunnelService.changed != null) TunnelService.changed.run();
    }

    /**
     * Starts the saved choice. When only a pair may carry the traffic and the choice is none, as after a new server of the
     * person, a pair is looked for first: the core would refuse everything else.
     */
    public static void connect(MainActivity app) {
        if (app.idle()) once = false; // the consent was for the connection before
        if (!doubled(app)) app.connect();
        else if (Model.asked(app) || !app.idle()) AutoRun.start(app, Model.others(app));
        else app.open(new FirstScreen());
    }

    // ---- Details ----

    /**
     * The wanted country of the first server, or null for any. That of the second one is the country of the main page, and
     * when the person has chosen the same one there later, this choice waits: two servers never stand in one country.
     */
    public static String first(Context context) {
        String code = memory(context).getString("first", null);
        return level(context) != Level.SEALED && code != null && code.equals(AutoRun.country(context)) ? null : code;
    }

    /** A country of the first server that the person has left out since then gives way, as the one of the main page does. */
    static void forget(Context context, java.util.Set<String> away) {
        if (away.contains(String.valueOf(memory(context).getString("first", null)))) memory(context).edit().remove("first").apply();
    }

    public static void first(MainActivity app, String code) {
        if (code != null && AwayStore.closed(app, code)) {
            AwayStore.ask(app, code, () -> first(app, code));
            return;
        }
        memory(app).edit().putString("first", code).apply();
        if (doubled(app)) renew(app);
    }

    /** The person's own server is the second one, which sites see. Else it is the first one. */
    public static boolean ownLater(Context context) { return memory(context).getBoolean("own_later", true); }

    public static void ownLater(MainActivity app, boolean later) {
        memory(app).edit().putBoolean("own_later", later).apply();
        if (doubled(app)) renew(app);
    }

    /**
     * The countries of the pair that carries the connection now, or null. Both were seen from outside in the search, and
     * the second one again through the present connection. When that has become the country of the first one, nobody says
     * "two countries", and the page shows only what sites see.
     */
    public static String[] route() {
        Health health = TunnelService.health;
        if (health.sealed) return null;
        String[] codes = health.pair ? Pairs.codes(health.server) : null;
        return Pairs.route(codes, TunnelService.exit);
    }

    /** Confirmed countries for an active sealed route (first server -> Cloudflare WARP exit), or null. */
    public static String[] sealedRoute() {
        Health health = TunnelService.health;
        if (!health.sealed) return null;
        String[] codes = Pairs.codes(health.server);
        return Pairs.sealedRoute(codes, TunnelService.exit);
    }

    /** Both countries of the active pair connection, or null for a single server. */
    static String[] activePlaces() {
        Health health = TunnelService.health;
        return health.pair ? Pairs.codes(health.server) : null;
    }

    /** Both countries of a saved pair node, or null for a single server. */
    static String[] pairPlaces(OpenNodes.Node node) {
        return node != null && Pairs.pair(node) ? Pairs.codes(node.name) : null;
    }

    /** Changes with everything that a page says about the level. */
    public static String version(Context context) {
        String[] route = route();
        String[] sealed = sealedRoute();
        return level(context) + ":" + single(context) + ":" + bare(context) + ":" + TunnelService.health.pair + ":" + TunnelService.health.sealed
            + ":" + first(context) + ":" + Warp.registeredDirectly(context)
            + ":" + (route == null ? "" : route[0] + route[1])
            + ":" + (sealed == null ? "" : sealed[0] + sealed[1]);
    }
}
