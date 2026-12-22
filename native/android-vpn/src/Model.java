// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.Context;
import java.util.Collections;
import java.util.List;

/**
 * Everything that the pages show and do, without a word about how it works. Main thread only. Nothing here blocks.
 *
 * A page asks now() in refresh(), which MainActivity calls after every change, and draws what it gets. Every value
 * is immutable. No text of this class has the word "key".
 */
final class Model {
    enum State {
        OFF,            // nothing runs
        SEARCHING,      // after the press, until sites open
        CONNECTED,      // sites open
        WEAK,           // a connection that worked is being brought back
        FAILED          // it did not work: `reason` and `help`
    }

    /** Of a search, in this order. The text of a step: Lang.t("step_network"), "step_servers", "step_sites". */
    enum Step { NETWORK, SERVERS, SITES }

    /** The main page at one moment. Fields that do not belong to `state` are null, zero or empty. */
    static final class Now {
        final State state;

        // SEARCHING and WEAK
        final Step step;
        final int done, total;          // servers tested so far, "12 of 80". Without a total only the step is known
        final float fraction;           // 0..1 for the ring. Never goes back in one search

        // CONNECTED
        final long since;               // SystemClock.elapsedRealtime() of the connection, for a timer
        final String country;           // two letters of the country that sites see, or null
        final String server;            // the name of the person's own server, or null for all others
        final int ms;                   // of a page, for Countries.Speed.of(ms)
        final Exit exit;                // null until it is known, a second or two after CONNECTED
        final boolean hidden;           // all sites see the server and not this phone. Only then say "not you"
        final boolean serverless;       // sites open without a server and see this phone
        final boolean others;           // the server belongs to a stranger: no passwords, no bank
        final boolean cut;              // the network cuts long downloads

        // FAILED
        final Trouble.Reason reason;
        final List<Trouble.Help> help;  // one or two buttons, the most useful first

        Now(State state, Step step, int done, int total, float fraction, long since, String country, String server, int ms, Exit exit,
            boolean hidden, boolean serverless, boolean others, boolean cut, Trouble.Reason reason, List<Trouble.Help> help) {
            this.state = state;
            this.step = step;
            this.done = done;
            this.total = total;
            this.fraction = fraction;
            this.since = since;
            this.country = country;
            this.server = server;
            this.ms = ms;
            this.exit = exit;
            this.hidden = hidden;
            this.serverless = serverless;
            this.others = others;
            this.cut = cut;
            this.reason = reason;
            this.help = help;
        }
    }

    private Model() { }

    // ---- The main page ----

    static Now now(MainActivity app) {
        return new Now(State.OFF, null, 0, 0, 0, 0, null, null, 0, null, false, false, false, false, null, Collections.emptyList());
    }

    /** The big button: connects, cancels a search or disconnects. When asked() is false, show the question instead. */
    static void press(MainActivity app) { }

    /** A button of a failure. */
    static void take(MainActivity app, Trouble.Help help) { }

    // ---- The only question ----

    /** Whether the person has answered if servers of other people may be used. */
    static boolean asked(Context context) { return false; }

    /** The answer. `others` can be changed later in the settings with the same call. */
    static void agree(MainActivity app, boolean others) { }

    static boolean others(Context context) { return AutoRun.strangers(context); }

    // ---- Countries ----

    /** Own countries first, then by speed, then by name. Empty while nothing is known: see loading(). */
    static List<Countries.Country> countries(Context context) { return Countries.list(); }

    /** The chosen country, or null for the fastest of all. */
    static String country(Context context) { return null; }

    /**
     * Two letters, or null for the fastest. Remembered. When something runs or a search is under way it moves there
     * at once, otherwise the next press uses it.
     */
    static void choose(MainActivity app, String code) { }

    /**
     * Call when the page Countries opens. Loads the list of servers if none is here and the person allows servers of
     * other people. The page is refreshed when it comes.
     */
    static void openCountries(MainActivity app) { }

    /** The list is on its way: show a quiet line instead of an empty page. */
    static boolean loading() { return false; }

    /** Servers that say nothing about their country. They serve only the choice "fastest". */
    static int elsewhere(Context context) { return 0; }

    // ---- Speed ----

    /** From resumed() of the page with the graphs. `drawn` runs once a second after a new sample. */
    static void watch(Context context, Runnable drawn) { }

    /** From leave() and paused(). Nothing is counted in the background. */
    static void unwatch() { }

    static Rate rate() { return new Rate(); }

    // ---- Settings ----

    /** All sites go through the server. This is the default. False: only blocked sites do, the others see this phone. */
    static boolean everything(MainActivity app) { return app.state().everything; }

    static void everything(MainActivity app, boolean all) { }

    /** Apps that stay outside, such as banks. The page AppsScreen changes them, the sentence is Lang.t("apps_hint"). */
    static int apart(MainActivity app) { return app.state().outside.isEmpty() ? 0 : app.state().outside.split(",").length; }

    /** The person's own servers, for the page "own server". */
    static int ownServers(MainActivity app) { return app.state().nodes.size() - app.state().strangers.size(); }
}
