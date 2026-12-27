// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.Function;
import java.util.function.Predicate;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.ShadowTls;
import org.proxyworkbench.vpn.session.Exit;
import org.proxyworkbench.vpn.state.Json;

/**
 * Two servers in a row. This class says which server may stand where, and turns a found pair into one entry of the
 * saved list. engine/double.go tests them and proves that the second one never hears from this phone.
 */
public final class Pairs {
    /** The field of a server with the one in front of it. */
    public static final String BEFORE = "via";
    private static final int FIRSTS = 200, SECONDS = 300;
    private static final Pattern ROUTE = Pattern.compile("([\\x{1F1E6}-\\x{1F1FF}]{2}) \u2192 ([\\x{1F1E6}-\\x{1F1FF}]{2})(?: \\(\\d+\\))?");

    private Pairs() { }

    /** A pair that has opened a page. Positions in the list of the search, and the countries that sites have seen. */
    public static final class Found {
        final int first, second, ms;
        final String from, to;
        final Map<String, Object> warp; // inner WireGuard node for a sealed chain, or null

        Found(int first, int second, int ms, String from, String to) {
            this(first, second, ms, from, to, null);
        }

        Found(int first, int second, int ms, String from, String to, Map<String, Object> warp) {
            this.first = first;
            this.second = second;
            this.ms = ms;
            this.from = from;
            this.to = to;
            this.warp = warp;
        }
    }

    public static List<Found> found(List<?> rows) {
        List<Found> list = new ArrayList<>();
        for (Object row : rows) {
            Map<String, Object> pair = Json.object(row);
            String from = Json.string(pair, "from"), to = Json.string(pair, "to");
            Map<String, Object> node = pair.get("node") instanceof Map ? Json.object(pair.get("node")) : null;
            if (Flag.country(from) && Flag.country(to))
                list.add(new Found((int) Json.number(pair, "first"), (int) Json.number(pair, "second"), (int) Json.number(pair, "ms"), from, to, node));
        }
        return Collections.unmodifiableList(list);
    }

    public static boolean pair(OpenNodes.Node node) { return node.options.containsKey(BEFORE); }

    /** A sealed chain: first server -> Cloudflare WARP (inner WireGuard) -> site. */
    public static boolean warp(OpenNodes.Node node) { return pair(node) && "wireguard".equals(node.kind()); }

    /** The saved choice is a pair. */
    public static boolean chosen(OpenNodes state) { return state.mode == OpenNodes.Mode.PICKED && pair(state.nodes.get(state.index())); }

    /** The private key of a sealed chain, or null. Two chains with the same one take the answers from each other. */
    static String warpKey(OpenNodes.Node node) { return warp(node) ? String.valueOf(node.options.get("private-key")) : null; }

    /** The saved choice is a sealed chain (server -> WARP). */
    public static boolean chosenWarp(OpenNodes state) { return chosen(state) && warp(state.nodes.get(state.index())); }

    /** Whether a server can carry UDP to Cloudflare WARP as the outer hop of a sealed chain. */
    public static boolean canCarryWarp(OpenNodes.Node node) {
        if (node == null || pair(node)) return false;
        String kind = node.kind();
        if ("http".equals(kind)) return false;
        if ("socks5".equals(kind) && !Boolean.TRUE.equals(node.options.get("udp"))) return false;
        return !Boolean.FALSE.equals(node.options.get("udp"));
    }

    /** The first and the second server of a pair, each as it stands in a list. */
    public static List<OpenNodes.Node> halves(OpenNodes.Node pair) {
        Map<String, Object> second = new LinkedHashMap<>(pair.options);
        return Arrays.asList(OpenNodes.Node.build(Json.object(second.remove(BEFORE)), ""), OpenNodes.Node.build(second, ""));
    }

    /** Without the pairs of an earlier search. */
    public static OpenNodes without(OpenNodes state) { return state.nodes.stream().noneMatch(Pairs::pair) ? state : state.only(node -> !pair(node)); }

    /** Without this server, and without the pairs that hold it. */
    public static OpenNodes forget(OpenNodes state, String key) {
        return state.only(node -> !node.key.equals(key) && (!pair(node) || halves(node).stream().noneMatch(half -> half.key.equals(key))));
    }

    // ---- Names ----

    static String name(String from, String to) { return Flag.draw(from) + " \u2192 " + Flag.draw(to); }

    /** The two countries of the name of a pair, or null for any other name. */
    public static String[] codes(String name) {
        if (name == null || name.indexOf('\u2192') < 0) return null;
        Matcher route = ROUTE.matcher(name);
        return route.matches() ? new String[]{letters(route.group(1)), letters(route.group(2))} : null;
    }

    /** A saved flag is only the result of an earlier search. Confirm the second country on this connection. */
    static String[] route(String[] codes, Exit exit) {
        if (codes == null || exit == null || exit.country == null || Boolean.FALSE.equals(exit.hidden) || codes[0].equals(exit.country)) return null;
        return new String[]{codes[0], exit.country};
    }

    /** For a sealed route Cloudflare chooses the exit near the first server, so the same country is allowed when warp=on. */
    static String[] sealedRoute(String[] codes, Exit exit) {
        if (codes == null || exit == null || !exit.warp || exit.country == null || Boolean.FALSE.equals(exit.hidden)) return null;
        return new String[]{codes[0], exit.country};
    }

    private static String letters(String flag) {
        return "" + (char) (flag.codePointAt(0) - 0x1F1E6 + 'A') + (char) (flag.codePointAt(2) - 0x1F1E6 + 'A');
    }

    /** "Poland → Japan" in the language of the app. */
    public static String words(String name) {
        String[] codes = codes(name);
        return Countries.name(codes[0]) + " \u2192 " + Countries.name(codes[1]);
    }

    // ---- Which server may stand where ----

    /** The rule of sealed() in engine/double.go: the server in front can neither read what this one gets nor pretend to be it. */
    public static boolean sealed(Map<String, Object> item, boolean own) {
        Object network = item.get("network"), alpn = item.get("alpn"), more = item.get("xhttp-opts");
        if (item.containsKey("ech-opts") || "kcp".equals(network) || alpn instanceof List && ((List<?>) alpn).contains("h3")
            || more instanceof Map && ((Map<?, ?>) more).containsKey("download-settings")) return false;
        if (item.containsKey("shadow-tls-opts")) return ShadowTls.protectedInside(item, own);
        boolean tls = Boolean.TRUE.equals(item.get("tls")); // Reality has it as well, and the core leaves an empty key out
        String cipher = String.valueOf(item.get("cipher")).toLowerCase(java.util.Locale.ROOT);
        String encryption = String.valueOf(item.getOrDefault("encryption", "none"));
        switch (String.valueOf(item.get("type"))) {
            case "trojan": case "anytls": return true;
            case "vless": return tls || !encryption.isEmpty() && !encryption.equals("none");
            // The password of a server from a public list is known to everybody, also to the owner of the first server.
            case "vmess": return tls || own && Arrays.asList("auto", "aes-128-gcm", "chacha20-poly1305").contains(cipher);
            case "ss": return own && Arrays.asList("aes-128-gcm", "aes-192-gcm", "aes-256-gcm", "chacha20-ietf-poly1305",
                "xchacha20-ietf-poly1305", "2022-blake3-aes-128-gcm", "2022-blake3-aes-256-gcm", "2022-blake3-chacha20-poly1305").contains(cipher);
            case "socks5": case "http": return tls;
            default: return false;
        }
    }

    /**
     * The first servers are contacted from this phone and the second ones never, so a stranger's server keeps its place
     * in every search. Most of those that can be the second one are, because more of them fail there.
     */
    private static boolean later(OpenNodes.Node node) { return sealed(node.options, false) && "0123".indexOf(node.key.charAt(node.key.length() - 1)) < 0; }

    /** What a server of a stranger knows about this phone. */
    enum Met {
        NEVER,
        TESTED, // it was contacted from here in a test of many, or as a first one. It comes second only after all others
        USED    // it has carried the traffic of this phone, so it is never the second one
    }

    /** A reserve may be carrying traffic even though the saved selection still points at the original pair. */
    public static String publicContact(OpenNodes state, OpenNodes.Node node) {
        if (!state.strangers.contains(node.key)) return null;
        if (!pair(node)) return node.key;
        String first = halves(node).get(0).key;
        return own(state, first) ? null : first;
    }

    static Set<String> secondHosts(OpenNodes state) {
        Set<String> hosts = new LinkedHashSet<>();
        for (OpenNodes.Node node : state.nodes) if (pair(node)) hosts.add((String) node.options.get("server"));
        return hosts;
    }

    /** Keys of the strangers' servers that hear from this phone itself in a check or a session. Of a pair that is the first one. */
    public static List<String> contacts(OpenNodes open, Quest quest) {
        List<String> keys = new ArrayList<>();
        if (quest == null) {
            for (OpenNodes.Node node : open.nodes) {
                String key = publicContact(open, node);
                if (key != null) keys.add(key);
            }
        } else for (Object at : quest.firsts()) if (!quest.mine(((Long) at).intValue())) keys.add(quest.list.nodes.get(((Long) at).intValue()).key);
        return keys;
    }

    /** The start of a hash for every key, the latest first, and no more than `most` of them. It names neither a server nor an address. */
    static String remember(String saved, List<String> keys, int most) {
        Set<String> all = new LinkedHashSet<>();
        for (String key : keys) all.add(sign(key));
        all.addAll(signs(saved));
        return String.join(" ", new ArrayList<>(all).subList(0, Math.min(most, all.size())));
    }

    static Set<String> signs(String saved) { return new LinkedHashSet<>(saved.isEmpty() ? Collections.emptyList() : Arrays.asList(saved.split(" "))); }

    static String sign(String key) { return key.substring(0, 8); }

    /** Quest for a sealed route: UDP-capable first servers -> Cloudflare WARP. */
    static Quest sealedQuest(List<OpenNodes.Node> own, List<OpenNodes.Node> others, Map<String, Object> warpAccount,
                             List<String> goodWarp, String from, String to,
                             Function<OpenNodes.Node, String> place, Predicate<OpenNodes.Node> skip) {
        List<OpenNodes.Node> mine = new ArrayList<>(), matched = new ArrayList<>(), unknown = new ArrayList<>(), rest = new ArrayList<>();
        for (OpenNodes.Node node : own) {
            if (!canCarryWarp(node) || skip.test(node)) continue;
            String here = place.apply(node);
            if (from == null || here == null || from.equals(here)) mine.add(node);
        }
        for (OpenNodes.Node node : others) {
            if (!canCarryWarp(node) || skip.test(node)) continue;
            String here = place.apply(node);
            if (from != null && from.equals(here) || from == null && to != null && to.equals(here)) matched.add(node);
            else if (here == null) unknown.add(node);
            else if (from == null) rest.add(node);
        }
        List<OpenNodes.Node> firsts = new ArrayList<>(mine);
        List<OpenNodes.Node> candidates = new ArrayList<>(matched);
        candidates.addAll(unknown);
        candidates.addAll(rest);
        if (firsts.size() < FIRSTS) {
            firsts.addAll(candidates.subList(0, Math.min(FIRSTS - firsts.size(), candidates.size())));
        }
        Quest quest = new Quest(firsts, Collections.emptyList(), mine, from, to);
        quest.request.put("Sealed", true);
        if (warpAccount != null) quest.request.put("Warp", warpAccount);
        if (goodWarp != null && !goodWarp.isEmpty()) quest.request.put("Good", new ArrayList<Object>(goodWarp));
        quest.possible = !firsts.isEmpty() && warpAccount != null;
        return quest;
    }

    /** What the engine needs to look for a pair. */
    public static final class Quest {
        final OpenNodes list;
        final Map<String, Object> request = new LinkedHashMap<>();
        boolean possible;

        private Quest(List<OpenNodes.Node> firsts, List<OpenNodes.Node> seconds, List<OpenNodes.Node> own, String from, String to) {
            List<OpenNodes.Node> all = new ArrayList<>(firsts);
            all.addAll(seconds);
            list = OpenNodes.of(all);
            Map<String, Long> places = new HashMap<>();
            for (int i = 0; i < list.nodes.size(); i++) places.put(list.nodes.get(i).key, (long) i);
            request.put("Entries", positions(firsts, places));
            request.put("Exits", positions(seconds, places));
            request.put("Own", positions(own, places));
            request.put("From", from == null ? "" : from);
            request.put("To", to == null ? "" : to);
            possible = !firsts.isEmpty() && !seconds.isEmpty();
        }

        private static List<Object> positions(List<OpenNodes.Node> nodes, Map<String, Long> places) {
            List<Object> list = new ArrayList<>();
            for (OpenNodes.Node node : nodes) if (places.containsKey(node.key)) list.add(places.get(node.key));
            return list;
        }

        /** The server at this position belongs to the person. */
        public boolean mine(int at) { return Json.list(request, "Own").contains((long) at); }

        List<?> firsts() { return Json.list(request, "Entries"); }
        List<?> seconds() { return Json.list(request, "Exits"); }
    }

    /**
     * `own`: servers of the person. One of them is always half of the pair while it is not in `skip`: the second half when
     * `ownLater` and it is sealed, else the first. `others`: servers of strangers in the order to try them, or nothing without
     * the consent. `from` and `to`: wanted countries or null. `place`: the country of a server or null.
     */
    static Quest quest(List<OpenNodes.Node> own, List<OpenNodes.Node> others, boolean ownLater, String from, String to,
                       Function<OpenNodes.Node, String> place, Predicate<OpenNodes.Node> skip, Function<OpenNodes.Node, Met> met) {
        return quest(own, others, ownLater, from, to, place, skip, met, Collections.emptySet());
    }

    static Quest quest(List<OpenNodes.Node> own, List<OpenNodes.Node> others, boolean ownLater, String from, String to,
                       Function<OpenNodes.Node, String> place, Predicate<OpenNodes.Node> skip, Function<OpenNodes.Node, Met> met, Set<String> exits) {
        List<OpenNodes.Node> firsts = new ArrayList<>(), seconds = new ArrayList<>(), mine = new ArrayList<>(), rest = new ArrayList<>();
        for (OpenNodes.Node node : own) if (!pair(node) && !skip.test(node)) mine.add(node);
        for (OpenNodes.Node node : others) if (!pair(node) && !skip.test(node)) rest.add(node);
        for (OpenNodes.Node node : mine) {
            String here = place.apply(node);
            if (ownLater && sealed(node.options, true) && (to == null || here == null || to.equals(here))) seconds.add(node);
            else if (from == null || here == null || from.equals(here)) firsts.add(node);
        }
        if (rest.isEmpty() && firsts.isEmpty()) // only servers of the person: half of them for each place
            for (int left = seconds.size() / 2; left > 0; left--) firsts.add(seconds.remove(0));
        if (rest.isEmpty() && seconds.isEmpty() && firsts.size() > 1) for (OpenNodes.Node node : new ArrayList<>(firsts)) {
            String here = place.apply(node);
            if (sealed(node.options, true) && (to == null || here == null || to.equals(here)) && seconds.size() < firsts.size() - 1) {
                seconds.add(node);
                firsts.remove(node);
            }
        }
        boolean needFirst = !seconds.isEmpty() || firsts.isEmpty(), needSecond = seconds.isEmpty();
        List<OpenNodes.Node> unknown = new ArrayList<>(), unknownLater = new ArrayList<>(); // nobody has said where they are
        List<OpenNodes.Node> before = new ArrayList<>(), after = new ArrayList<>();
        for (OpenNodes.Node node : rest) {
            String here = place.apply(node);
            boolean there = to != null && to.equals(here) && sealed(node.options, false), near = from != null && from.equals(here);
            if (needSecond && !near && met.apply(node) != Met.USED && (there || later(node))) {
                if (to == null || there) after.add(node);
                else if (here == null) unknownLater.add(node);
            } else if (needFirst && !exits.contains(node.options.get("server")) && (!there && !later(node) || near)) {
                if (from == null ? to == null || !to.equals(here) : near) before.add(node);
                else if (here == null) unknown.add(node);
            }
        }
        before.addAll(unknown);
        after.addAll(unknownLater);
        List<OpenNodes.Node> told = new ArrayList<>(after);
        told.removeIf(node -> met.apply(node) == Met.NEVER);
        after.removeIf(node -> met.apply(node) != Met.NEVER);
        after.addAll(told);
        if (needFirst) firsts.addAll(before.subList(0, Math.min(FIRSTS, before.size())));
        if (needSecond) seconds.addAll(after.subList(0, Math.min(SECONDS, after.size())));
        return new Quest(firsts, seconds, mine, from, to);
    }

    // ---- The saved choice ----

    /** The found pairs in the place of earlier ones: the best one in use, the others as the reserve of the running core. */
    static OpenNodes choice(OpenNodes state, Quest quest, List<Found> found, boolean strangers) {
        return choice(state, quest, found, strangers, Collections.emptySet());
    }

    /** Null when the only working pair is the one the person wants to replace. */
    static OpenNodes choice(OpenNodes state, Quest quest, List<Found> found, boolean strangers, Set<String> worn) {
        List<OpenNodes.Node> pairs = new ArrayList<>();
        Set<String> strangerKeys = new LinkedHashSet<>();
        for (Found pair : found) {
            if (pair.first < 0 || pair.first >= quest.list.nodes.size()) continue;
            Map<String, Object> secondOpts = pair.warp != null ? pair.warp : quest.list.nodes.get(pair.second).options;
            Map<String, Object> options = new LinkedHashMap<>(secondOpts);
            options.put(BEFORE, quest.list.nodes.get(pair.first).options);
            OpenNodes.Node node = OpenNodes.Node.build(options, name(pair.from, pair.to));
            if (!worn.contains(node.key)) {
                pairs.add(node);
                if (strangers && (pair.warp == null || !quest.mine(pair.first))) strangerKeys.add(node.key);
            }
        }
        if (pairs.isEmpty()) return null;
        OpenNodes.Import list = OpenNodes.own(pairs);
        OpenNodes next = without(state);
        for (OpenNodes.Node pair : pairs) {
            OpenNodes.Import one = OpenNodes.own(Collections.singletonList(pair));
            next = next.add(strangerKeys.contains(pair.key) ? one.ofStrangers() : one);
        }
        return next.choose(OpenNodes.Mode.PICKED, pairs.get(0).key);
    }

    /** The second half of this pair is a server of the person. */
    public static boolean ownLater(OpenNodes state, OpenNodes.Node pair) {
        return own(state, halves(pair).get(1).key);
    }

    private static boolean own(OpenNodes state, String key) {
        return !state.strangers.contains(key) && state.nodes.stream().anyMatch(node -> node.key.equals(key));
    }

    /**
     * Adds to a request what the core has to know about pairs. `only`: the person has chosen two servers, so a session
     * uses pairs or nothing, whatever the saved choice says.
     */
    public static byte[] mark(byte[] framed, Quest quest, OpenNodes session, boolean only) {
        Map<String, Object> pairs;
        List<Object> strangers = new ArrayList<>();
        if (quest != null) {
            pairs = quest.request;
            // The name of a server from a list must not lead into the home of the person, and only the core sees where it leads.
            for (int i = 0; i < quest.list.nodes.size(); i++) if (!quest.mine(i)) strangers.add((long) i);
        } else if (session != null && (only || chosen(session))) {
            List<Object> own = new ArrayList<>(), open = new ArrayList<>();
            for (int i = 0; i < session.nodes.size(); i++) if (pair(session.nodes.get(i))) {
                if (ownLater(session, session.nodes.get(i))) own.add((long) i);
                if (!own(session, halves(session.nodes.get(i)).get(0).key)) open.add((long) i);
            }
            pairs = new LinkedHashMap<>();
            pairs.put("Own", own);
            pairs.put("Open", open);
            if (chosenWarp(session)) pairs.put("Sealed", true);
        } else return framed;
        String body = new String(framed, 4, framed.length - 4, StandardCharsets.US_ASCII);
        byte[] marked = (body.substring(0, body.lastIndexOf('}')) + ",\"Double\":" + Json.text(pairs) + (strangers.isEmpty() ? "" : ",\"Strangers\":" + Json.text(strangers)) + "}").getBytes(StandardCharsets.US_ASCII);
        return ByteBuffer.allocate(4 + marked.length).putInt(marked.length).put(marked).array();
    }
}
