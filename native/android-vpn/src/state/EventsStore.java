// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import android.content.Context;
import android.content.SharedPreferences;
import java.util.List;
import org.proxyworkbench.vpn.DiscreetStore;

/**
 * "What happened" on this phone. By itself the list lives as long as the app does. Only a switch of the person keeps it for seven
 * days in a file, and an app that does not stand out keeps nothing at all. On the main thread.
 */
public final class EventsStore {
    private static final String FILE = "events", KEEP = "keep", LIST = "list";
    private static Events events;

    private EventsStore() { }

    private static SharedPreferences memory(Context context) { return context.getSharedPreferences(FILE, Context.MODE_PRIVATE); }

    private static Events of(Context context) {
        if (events == null) events = Events.read(keeps(context) ? memory(context).getString(LIST, "") : "", System.currentTimeMillis());
        return events;
    }

    /** Whether this phone writes the list down. */
    public static boolean keeps(Context context) { return memory(context).getBoolean(KEEP, false); }

    public static void keep(Context context, boolean on) {
        Events now = of(context); // read before the switch changes what is read
        if (on && !quiet(context)) memory(context).edit().putBoolean(KEEP, true).putString(LIST, now.save()).apply();
        else memory(context).edit().clear().apply();
    }

    /** Calculator, notes and the like: somebody who opens such an app must find no history of a VPN. */
    public static boolean quiet(Context context) { return DiscreetStore.disguised(context); }

    /** The latest first. */
    public static List<Events.Event> latest(Context context) {
        if (of(context).prune(System.currentTimeMillis())) write(context);
        return of(context).latest();
    }

    private static void write(Context context) { if (keeps(context)) memory(context).edit().putString(LIST, of(context).save()).apply(); }

    public static void step(Context context, Events.Facts facts) {
        if (!quiet(context) && of(context).step(facts, System.currentTimeMillis())) write(context);
    }

    public static void ended(Context context, Events.What what) {
        if (!quiet(context) && of(context).ended(what, System.currentTimeMillis())) write(context);
    }

    /** The button of the page. The switch stays as it is. */
    public static void erase(Context context) {
        of(context).clear();
        write(context);
    }

    /**
     * The first step of an app that does not stand out: neither the list nor the switch is left. Nor does this class remember the
     * connection of now, whose end it will not see. Otherwise the next one would stand in the list as a change of the server.
     */
    public static void forget(Context context) {
        events = null;
        memory(context).edit().clear().commit();
    }
}
