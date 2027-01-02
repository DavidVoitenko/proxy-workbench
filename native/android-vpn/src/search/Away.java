// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.function.Function;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.OpenNodes;

/**
 * Countries through which the person does not want to connect, as `avoid_countries` of the computer. The rules are the same: a
 * server in such a country is not taken by itself, one whose country nobody knows may be tried, and what the person picks by
 * hand counts more. No Android here, AwayStore keeps the list.
 */
public final class Away {
    /** Enough for every country, so a damaged or foreign list cannot grow. */
    public static final int MOST = 260;

    private Away() { }

    /** Two capital letters each, in the order of the choice. Whatever is no country leaves. */
    public static Set<String> read(String saved) {
        Set<String> codes = new LinkedHashSet<>();
        if (saved != null) for (String code : saved.split(",")) if (codes.size() < MOST && Flag.country(code)) codes.add(code);
        return codes;
    }

    public static String save(Collection<String> codes) { return String.join(",", read(String.join(",", codes))); }

    /** A country cannot be chosen and left out at once. The choice of the person that comes later counts, see chosen() and left(). */
    public static Set<String> chosen(Set<String> away, String country) {
        if (country == null || !away.contains(country)) return away;
        Set<String> rest = new LinkedHashSet<>(away);
        rest.remove(country);
        return rest;
    }

    /** The chosen country after a change of the list, or null for the fastest server of all. */
    public static String left(Set<String> away, String country) { return country != null && away.contains(country) ? null : country; }

    /** Whether a server that stands there has to be left out. Nobody knows: it may be tried. */
    public static boolean closed(Set<String> away, String place) { return place != null && away.contains(place); }

    /** The servers that may be used. `place`: the country of a server or null. */
    public static OpenNodes without(OpenNodes list, Set<String> away, Function<OpenNodes.Node, String> place) {
        return away.isEmpty() || list.nodes.isEmpty() ? list : list.only(node -> !closed(away, place.apply(node)));
    }

    public static List<OpenNodes.Node> without(List<OpenNodes.Node> list, Set<String> away, Function<OpenNodes.Node, String> place) {
        if (away.isEmpty()) return list;
        List<OpenNodes.Node> rest = new ArrayList<>(list);
        rest.removeIf(node -> closed(away, place.apply(node)));
        return rest;
    }

    /** Found pairs of which neither server stands in such a country. Both were seen from outside in the search. */
    static List<Pairs.Found> pairs(List<Pairs.Found> found, Set<String> away) {
        if (away.isEmpty()) return found;
        List<Pairs.Found> rest = new ArrayList<>(found);
        rest.removeIf(pair -> closed(away, pair.from) || closed(away, pair.to));
        return rest;
    }

    /** What a connection that works has shown about its country. */
    public enum Seen {
        FINE,       // another country, or nothing is left out
        UNKNOWN,    // nobody has told yet
        CLOSED      // sites see a country that the person has left out
    }

    public static Seen seen(Set<String> away, String country) {
        return away.isEmpty() ? Seen.FINE : country == null ? Seen.UNKNOWN : away.contains(country) ? Seen.CLOSED : Seen.FINE;
    }

    /** Of two servers in a row: CLOSED if either country is left out. */
    public static Seen seen(Set<String> away, String[] route, String exit) {
        if (away.isEmpty()) return Seen.FINE;
        if (route != null) for (String code : route) if (closed(away, code)) return Seen.CLOSED;
        return seen(away, exit);
    }

    /** For a list on a page: the left out ones first in the order of the choice, then the others as they come. */
    public static List<String> ordered(Set<String> away, Collection<String> others) {
        Set<String> all = new LinkedHashSet<>(away);
        for (String code : others) if (Flag.country(code)) all.add(code);
        return Collections.unmodifiableList(new ArrayList<>(all));
    }
}
