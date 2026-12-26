// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.Context;
import android.content.SharedPreferences;
import java.util.ArrayList;
import java.util.Collections;
import java.util.EnumMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.proxyworkbench.vpn.search.ReserveKeeper;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.session.AndroidApps;
import org.proxyworkbench.vpn.state.Passing;

/** The answers of the person about what goes past the VPN by itself, and what follows from them in the present mode. */
public final class PassingStore {
    private static final String FILE = "passing", FOR = "_for"; // the strong choices from which ALWAYS is an exception
    private static volatile List<String> sites;
    private static volatile Map<Passing.Who, Set<String>> here; // from the last look()

    private PassingStore() { }

    private static SharedPreferences prefs(Context context) { return context.getSharedPreferences(FILE, Context.MODE_PRIVATE); }

    /** The answer as far as it counts in the present mode. */
    private static Passing.Answer answer(Context context, Passing.Who who, Passing.Mode mode) {
        SharedPreferences saved = prefs(context);
        return Passing.counts(Passing.Answer.of(saved.getString(who.id(), null)), saved.getString(who.id() + FOR, ""), mode);
    }

    public static void answer(Context context, OpenNodes state, Passing.Who who, Passing.Answer answer) {
        String promise = mode(context, state, false).promise();
        SharedPreferences.Editor saved = prefs(context).edit().putString(who.id(), answer.name());
        (answer == Passing.Answer.ALWAYS ? saved.putString(who.id() + FOR, promise) : saved.remove(who.id() + FOR)).apply();
    }

    /** All answers that the person has given, for the move to another phone. */
    public static Map<Passing.Who, Passing.Answer> answers(Context context, OpenNodes state) {
        Map<Passing.Who, Passing.Answer> given = new EnumMap<>(Passing.Who.class);
        for (Passing.Who who : Passing.Who.values()) {
            Passing.Answer answer = answer(context, who, mode(context, state, false));
            if (answer != Passing.Answer.NONE) given.put(who, answer);
        }
        return given;
    }

    /** These answers and no others. */
    public static void answers(Context context, OpenNodes state, Map<Passing.Who, Passing.Answer> given) {
        for (Passing.Who who : Passing.Who.values()) answer(context, state, who, given.getOrDefault(who, Passing.Answer.NONE));
    }

    /**
     * After every change of a strong choice. An exception from one that has ended is a usual yes from now on, so it waits when the
     * same choice is turned on again. Reading alone could not know that the choice was off in between.
     */
    public static void expire(Context context, OpenNodes state) {
        for (Passing.Who who : Passing.Who.values())
            if (prefs(context).getString(who.id(), "").equals(Passing.Answer.ALWAYS.name()))
                answer(context, state, who, answer(context, who, mode(context, state, false)));
    }

    public static Passing.Mode mode(Context context, OpenNodes state) { return mode(context, state, TunnelService.lockdown()); }

    private static Passing.Mode mode(Context context, OpenNodes state, boolean lockdown) {
        return new Passing.Mode(state.everything, state.hide, Shield.level(context).name(), lockdown);
    }

    /** For the sites any thread may ask. What Android blocks does not count for them. */
    public static Passing.Place place(Context context, OpenNodes state, Passing.Who who) {
        Passing.Mode mode = mode(context, state, who != Passing.Who.SITES && TunnelService.lockdown());
        return Passing.place(who, answer(context, who, mode), mode);
    }

    /** The packages that go past the VPN now, beside those that the person has chosen. With "Only the chosen ones" all others do anyway. */
    static Set<String> apps(Context context, OpenNodes state) {
        if (state.only) return Collections.emptySet();
        Set<String> found = new LinkedHashSet<>();
        for (Passing.Who who : Passing.Who.values())
            if (place(context, state, who) == Passing.Place.PAST) found.addAll(new AndroidApps(context).of(who));
        found.addAll(PhoneOptions.outside(context, state));
        return found;
    }

    /** Asks Android which apps of this phone each line is about. A line without any is left out. */
    public static Map<Passing.Who, Set<String>> look(Context context) {
        AndroidApps apps = new AndroidApps(context);
        Map<Passing.Who, Set<String>> found = new EnumMap<>(Passing.Who.class);
        for (Passing.Who who : Passing.Who.values()) {
            Set<String> names = apps.of(who);
            if (!names.isEmpty()) found.put(who, names);
        }
        return here = found;
    }

    /** What the main page may ask about now, once. `strangers`: a server of somebody else carries the connection. */
    public static List<Passing.Who> offered(Context context, OpenNodes state, boolean strangers) {
        List<Passing.Who> found = new ArrayList<>();
        if (state.only) return found; // the other apps are outside anyway
        for (Passing.Who who : Passing.Who.values()) {
            if (place(context, state, who) != Passing.Place.OFFERED) continue;
            Map<Passing.Who, Set<String>> known = here; // the main page asks often, and apps come and go rarely
            if (who == Passing.Who.SITES ? strangers : (known == null ? look(context) : known).containsKey(who)) found.add(who);
        }
        return found;
    }

    /** The sites that no server of a stranger may carry now. */
    public static List<String> sites(Context context, OpenNodes state) {
        if (state.mode == OpenNodes.Mode.ALONE || place(context, state, Passing.Who.SITES) != Passing.Place.PAST) return Collections.emptyList();
        return list(context);
    }

    private static List<String> list(Context context) {
        List<String> known = sites;
        if (known == null) {
            // The list is a part of the package, so without it the package is damaged. Nothing may then look protected.
            try { sites = known = Passing.sites(ReserveKeeper.asset(context, Passing.FILE)); }
            catch (java.io.IOException damaged) { throw new IllegalStateException(damaged); }
        }
        return known;
    }

    /** Whether this site goes past the server in use because of what it is. The lists of the person come first, as in the core. */
    public static boolean past(Context context, OpenNodes state, String host) {
        return TunnelService.health.stranger && !Passing.covers(state.sites, host) && Passing.covers(sites(context, state), host);
    }

    /** The running connection takes the answers over at once. */
    public static void changed(MainActivity app) {
        TunnelService.settle();
        app.refresh();
    }
}
