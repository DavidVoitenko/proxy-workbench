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
    static final int DOUBTS = 3;       // servers in a row that nobody can judge. Then the reason is this phone
    private static final int DAYS = 30; // a phone may stop knowing the issuer of a site after so long

    final int at;               // the server in the list of the session
    final String word;          // genuine, partly, forged, doubt, unclear or silent
    final List<Integer> sites;  // watched sites with a good certificate
    final List<Integer> opened; // of Health.SITES
    final boolean first;        // through this server: only then sites were opened
    final boolean closed;       // the core has stopped a page without encryption, as a trial

    Proof(Map<String, Object> document) {
        at = (int) Json.number(document, "at");
        word = Json.string(document, "word");
        sites = positions(document, "sites");
        opened = positions(document, "opened");
        first = Json.flag(document, "first");
        closed = Json.flag(document, "closed");
    }

    private static List<Integer> positions(Map<String, Object> document, String name) {
        List<Integer> result = new ArrayList<>();
        for (Object item : Json.list(document, name)) result.add(((Long) item).intValue());
        return Collections.unmodifiableList(result);
    }

    /** The server has shown the certificate of somebody else for sites that this phone knows. It never comes back. */
    boolean forged() { return word.equals("forged"); }

    /** Nothing goes through this server any more, in this session or for good. */
    boolean over() { return forged() || word.equals("doubt"); }

    // ---- What the core has to know ----

    /**
     * The request of a session with what this phone knows about the servers of strangers in it. `ask`: the person has a server
     * and wants to be asked before one of a stranger is used. `notice` is the page in place of one without encryption.
     */
    static byte[] guarded(byte[] frame, OpenNodes open, Set<String> bad, boolean ask, String proven, long day, int doubts, boolean plain, String... notice) {
        if (open.mode == OpenNodes.Mode.ALONE || open.strangers.isEmpty()) return frame;
        List<Object> strangers = new ArrayList<>(), closed = new ArrayList<>(), known = new ArrayList<>();
        for (int i = 0; i < open.nodes.size(); i++) {
            String key = open.nodes.get(i).key;
            if (!open.strangers.contains(key)) continue;
            strangers.add((long) i);
            if (ask || bad.contains(brief(key))) closed.add((long) i);
        }
        for (int site : days(proven, day).keySet()) known.add((long) site);
        Map<String, Object> more = new LinkedHashMap<>();
        more.put("Strangers", strangers);
        if (!closed.isEmpty()) more.put("Bad", closed);
        if (!known.isEmpty()) more.put("Proven", known);
        if (doubts >= DOUBTS) more.put("Tired", true);
        if (plain) more.put("Plain", true);
        List<Object> words = new ArrayList<>();
        Collections.addAll(words, (Object[]) notice);
        more.put("Notice", words);
        byte[] tail = Json.text(more).getBytes(StandardCharsets.US_ASCII);
        ByteBuffer whole = ByteBuffer.allocate(frame.length + tail.length - 1); // one bracket of two goes, a comma comes
        whole.putInt(frame.length - 5 + tail.length).put(frame, 4, frame.length - 5).put((byte) ',').put(tail, 1, tail.length - 1);
        return whole.array();
    }

    static String brief(String key) { return key.substring(0, 16); }

    /** "3:20440 5:20444", a site and the day on which this phone has recognised it. */
    private static Map<Integer, Long> days(String saved, long day) {
        Map<Integer, Long> days = new TreeMap<>();
        for (String item : saved.split(" ")) {
            String[] parts = item.split(":");
            if (parts.length == 2 && day - Long.parseLong(parts[1]) < DAYS && day >= Long.parseLong(parts[1])) days.put(Integer.parseInt(parts[0]), Long.parseLong(parts[1]));
        }
        return days;
    }

    static String proven(String saved, List<Integer> sites, long day) {
        Map<Integer, Long> days = days(saved, day);
        for (int site : sites) days.put(site, day);
        StringBuilder text = new StringBuilder();
        for (Map.Entry<Integer, Long> item : days.entrySet()) text.append(text.length() == 0 ? "" : " ").append(item.getKey()).append(':').append(item.getValue());
        return text.toString();
    }
}
