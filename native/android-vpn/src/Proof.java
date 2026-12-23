// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;

/** One look of the core at the certificates of well-known sites through a server of strangers, see engine/guard.go. */
final class Proof {
    /** The watched sites of engine/guard.go, in its order. */
    static final String[] WATCHED = {"Wikipedia", "Apple", "GitHub", "Mozilla", "Microsoft", "Cloudflare"};
    private static final int DAYS = 30; // a phone may stop knowing the issuer of a site after so long

    final int at;               // the server in the list of the session
    final String word;          // genuine, forged, doubt, unclear, silent or mute
    final List<Integer> sites;  // watched sites with a good certificate
    final List<Integer> lost;   // those that this phone knew before and does not recognise any more
    final List<Integer> opened; // of Health.SITES
    final boolean first;        // through this server: only then sites were opened
    final boolean closed;       // the core has stopped a page without encryption, as a trial

    Proof(Map<String, Object> document) {
        at = (int) Json.number(document, "at");
        word = Json.string(document, "word");
        sites = positions(document, "sites");
        lost = positions(document, "lost");
        opened = positions(document, "opened");
        first = Json.flag(document, "first");
        closed = Json.flag(document, "closed");
    }

    private static List<Integer> positions(Map<String, Object> document, String name) {
        List<Integer> result = new ArrayList<>();
        for (Object item : Json.list(document, name)) result.add(((Long) item).intValue());
        return Collections.unmodifiableList(result);
    }

    /** The server has certainly shown false certificates. It never comes back. */
    boolean forged() { return word.equals("forged"); }

    /** A silent look replaces even a previously good result. A tick must have sites to name. */
    boolean genuine() { return word.equals("genuine") && !sites.isEmpty(); }

    /** Again and again it has opened other pages but none of the watched sites. */
    boolean mute() { return word.equals("mute"); }

    /** Nothing goes through this server any more, in this session or for good. */
    boolean over() { return forged() || mute() || word.equals("doubt"); }

    // ---- What the core has to know ----

    /** Whether false certificates came from this address, or from one of the two of a pair. */
    static boolean bad(OpenNodes.Node node, Set<String> places) {
        return places.contains(node.place()) || Pairs.pair(node) && places.contains(Pairs.halves(node).get(0).place());
    }

    /** Look may use just one server or a subset of a saved list. Its positions belong to that smaller list. */
    static void carriers(Map<String, Object> request, OpenNodes source, List<OpenNodes.Node> selected,
                         java.util.function.Predicate<OpenNodes.Node> allowed) {
        List<Object> nodes = new ArrayList<>(), strangers = new ArrayList<>();
        for (OpenNodes.Node node : selected) {
            if (source.strangers.contains(node.key)) {
                if (!allowed.test(node)) throw new OpenNodes.Failure("consent_required");
                if (!Pairs.pair(node) || !Pairs.ownLater(source, node)) strangers.add((long) nodes.size());
            }
            nodes.add(node.outbound());
        }
        request.put("Nodes", nodes);
        if (!strangers.isEmpty()) request.put("Strangers", strangers);
    }

    /**
     * The request of a session with what this phone knows about the servers of strangers in it. `ask`: the person has a server
     * and wants to be asked before one of a stranger is used. `bad` are servers by Node.place(), because a list may name the
     * same one with other accounts. `notice` is the page in place of one without encryption.
     */
    static byte[] guarded(byte[] frame, OpenNodes open, Set<String> bad, boolean ask, String proven, long day, boolean plain, String... notice) {
        return guarded(frame, open, bad, Collections.emptySet(), ask, proven, day, plain, notice);
    }

    /** `refused`: keys of servers, also of the person, that must not carry anything now. */
    static byte[] guarded(byte[] frame, OpenNodes open, Set<String> bad, Set<String> refused, boolean ask, String proven, long day, boolean plain, String... notice) {
        // Of Tor and WARP the core has just one server at position 0, and the saved list says nothing about it. The last station of
        // Tor belongs to a stranger as well. WARP is a company that nobody has to watch, and it is no server of a list.
        if (open.mode == OpenNodes.Mode.ALONE || open.warp() || !open.tor() && open.strangers.isEmpty() && refused.isEmpty()) return frame;
        List<Object> strangers = new ArrayList<>(), closed = new ArrayList<>(), known = new ArrayList<>();
        if (open.tor()) strangers.add(0L);
        Map<String, List<Long>> places = new LinkedHashMap<>();
        for (int i = 0; !open.tor() && i < open.nodes.size(); i++) {
            if (refused.contains(open.nodes.get(i).key)) {
                closed.add((long) i);
                continue;
            }
            if (!open.strangers.contains(open.nodes.get(i).key)) continue;
            OpenNodes.Node node = open.nodes.get(i);
            // The sites of a pair go through its second server. When that belongs to the person, no stranger can touch a page.
            if (!Pairs.pair(node) || !Pairs.ownLater(open, node)) strangers.add((long) i);
            String place = node.place();
            if (ask || bad(node, bad)) closed.add((long) i);
            else places.computeIfAbsent(place, key -> new ArrayList<>()).add((long) i);
        }
        for (int site : days(proven, day).keySet()) known.add((long) site);
        Map<String, Object> more = new LinkedHashMap<>();
        if (!strangers.isEmpty()) more.put("Strangers", strangers);
        // After the first false certificate another account at this address must not take over in this same core.
        places.values().removeIf(group -> group.size() < 2);
        if (!places.isEmpty()) more.put("Aliases", new ArrayList<>(places.values()));
        if (!closed.isEmpty()) more.put("Bad", closed);
        if (!known.isEmpty()) more.put("Proven", known);
        if (plain) more.put("Plain", true);
        List<Object> words = new ArrayList<>();
        Collections.addAll(words, (Object[]) notice);
        more.put("Notice", words);
        byte[] tail = Json.text(more).getBytes(StandardCharsets.US_ASCII);
        ByteBuffer whole = ByteBuffer.allocate(frame.length + tail.length - 1); // one bracket of two goes, a comma comes
        whole.putInt(frame.length - 5 + tail.length).put(frame, 4, frame.length - 5).put((byte) ',').put(tail, 1, tail.length - 1);
        return whole.array();
    }

    /** "3:20440 5:20444", a site and the day on which this phone has recognised it. */
    private static Map<Integer, Long> days(String saved, long day) {
        Map<Integer, Long> days = new TreeMap<>();
        for (String item : saved.split(" ")) {
            String[] parts = item.split(":");
            if (parts.length == 2 && day - Long.parseLong(parts[1]) < DAYS && day >= Long.parseLong(parts[1])) days.put(Integer.parseInt(parts[0]), Long.parseLong(parts[1]));
        }
        return days;
    }

    /** What this phone knows after a look, whatever that says about the server: nobody can make up a good certificate. */
    String proven(String saved, long day) {
        Map<Integer, Long> days = days(saved, day);
        for (int site : sites) days.put(site, day);
        days.keySet().removeAll(lost);
        StringBuilder text = new StringBuilder();
        for (Map.Entry<Integer, Long> item : days.entrySet()) text.append(text.length() == 0 ? "" : " ").append(item.getKey()).append(':').append(item.getValue());
        return text.toString();
    }
}
