// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import android.content.Context;
import android.content.SharedPreferences;
import org.proxyworkbench.vpn.MainActivity;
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
    public enum Level { ONE, TWO }

    /** The person has agreed to one server for this connection only. Never saved. */
    private static volatile boolean once;

    private Shield() { }

    private static SharedPreferences memory(Context context) { return context.getSharedPreferences("guard", Context.MODE_PRIVATE); }

    public static Level level(Context context) { return "TWO".equals(memory(context).getString("level", null)) ? Level.TWO : Level.ONE; }

    /** Nothing but a pair may carry the traffic now. Any thread. */
    public static boolean doubled(Context context) { return level(context) == Level.TWO && !once; }

    /** Two servers are wanted, and one carries the connection: by consent, or because the search for a pair beside it was in vain. */
    public static boolean single(Context context) {
        Health health = TunnelService.health;
        return level(context) == Level.TWO && !bare(context) && (once ? TunnelService.active >= 0 : TunnelService.openSession() && health.good() && !health.pair);
    }

    /** Two servers are wanted, and the connection from before goes on without any: sites see this phone. */
    public static boolean bare(Context context) {
        return level(context) == Level.TWO && TunnelService.openSession() && TunnelService.health.state == Health.State.BYPASS;
    }

    /**
     * Whether this phone may contact a saved server itself while it looks for something else. One that can be the second of two
     * must not hear from it, and the helpers of a download are chosen by the core without a question.
     */
    public static boolean direct(Context context, OpenNodes.Node node) {
        return !doubled(context) || Pairs.pair(node) || !Pairs.sealed(node.options, true) || !ownLater(context) && AutoRun.strangers(context);
    }

    /** Whether a page has to ask before this phone itself opens a site: by the setting, or because two servers were chosen to hide it. */
    public static boolean unseen(MainActivity app) { return app.state().hide || level(app) == Level.TWO; }

    public static void again() { once = false; }

    /** A connection that works goes on until the new way has opened a page. */
    public static void choose(MainActivity app, Level level) {
        if (level == level(app)) return;
        // Two servers for some sites and none for the others would not be what the page promises.
        if (level == Level.TWO && !app.state().everything && !Model.everything(app, true)) return;
        memory(app).edit().putString("level", level.name()).apply();
        once = false;
        renew(app);
    }

    /** "Connect through one server", the answer to the question of the main page. */
    public static void lower(MainActivity app) {
        if (app.state().hide || level(app) != Level.TWO) return;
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
        return code != null && code.equals(AutoRun.country(context)) ? null : code;
    }

    public static void first(MainActivity app, String code) {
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
        String[] codes = health.pair ? Pairs.codes(health.server) : null;
        return Pairs.route(codes, TunnelService.exit);
    }

    /** Changes with everything that a page says about the level. */
    public static String version(Context context) {
        String[] route = route();
        return level(context) + ":" + single(context) + ":" + bare(context) + ":" + TunnelService.health.pair + ":" + (route == null ? "" : route[0] + route[1]);
    }
}
