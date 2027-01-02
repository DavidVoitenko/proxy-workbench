// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.function.Function;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Whose network a server stands in, and which of them pass here. A filter often closes a whole hosting company at once, or
 * cuts every connection to it after the first kilobytes. Our own list writes the number of the network behind the title of
 * each server, " · AS24940". Other lists do not, and their servers keep their order.
 *
 * Servers of strangers die by themselves too, so a company is judged only against the other servers of the same look. Old
 * looks count less every day. All of this is an order, and no server is left out.
 *
 * The rules are those of proxy_workbench/unblock/nodes/hosting.py, and tests/fixtures/hosting_memory.json is read by the tests
 * of both. A network is known here by the same salted hash as in Learned.
 */
public final class Hosting {
    enum Outcome { OPENED, SILENT, FROZEN }

    static final double HALF_S = 4 * 86_400, AGE_S = 14 * 86_400, LEAST = .25, MOST = 2, FULL = 12;
    private static final int OTHERS = 4, CUTS = 3, COMPANIES = 40, NETWORKS = 24, MAX_TEXT = 65_536;
    private static final Pattern NUMBER = Pattern.compile("\\s*\u00B7\\s*AS(\\d{1,10})(?=\\s*(?:\\(\\d+\\))?$)");

    /** One company in one network of the phone: how many of its servers opened, how many would have as one of the others, and when. */
    static final class Row {
        final double good, expected;
        final long at; // seconds

        Row(double good, double expected, long at) {
            this.good = good;
            this.expected = expected;
            this.at = at;
        }

        private double share(long now) { return Math.pow(.5, Math.max(0, now - at) / HALF_S); }
    }

    private final Map<String, Map<Long, Row>> networks = new LinkedHashMap<>(); // the oldest one first

    /** The number of the network behind a title of our own list, or 0. */
    static long number(String title) {
        Matcher found = NUMBER.matcher(title == null ? "" : title);
        long number = found.find() ? Long.parseLong(found.group(1)) : 0;
        return number < 1L << 32 ? number : 0;
    }

    /** The title as a person reads it. */
    public static String shown(String title) { return title == null ? "" : NUMBER.matcher(title).replaceFirst(""); }

    // ---- The rules, the same as on the computer ----

    /** `known` after one look: the numbers (0 is nobody's) and outcomes of the servers that were really asked. */
    static Map<Long, Row> learn(Map<Long, Row> known, List<Long> numbers, List<Outcome> outcomes, long now) {
        Map<Long, double[]> seen = new LinkedHashMap<>();
        double opened = 0, asked = 0;
        for (int i = 0; i < numbers.size(); i++) {
            double good = outcomes.get(i) == Outcome.OPENED ? 1 : 0, weight = outcomes.get(i) == Outcome.FROZEN ? 2 : 1;
            opened += good;
            asked += weight;
            if (numbers.get(i) == 0) continue;
            double[] row = seen.computeIfAbsent(numbers.get(i), number -> new double[3]);
            row[0] += good;
            row[1] += weight;
            if (outcomes.get(i) == Outcome.FROZEN) row[2]++;
        }
        Map<Long, Row> found = new LinkedHashMap<>(known);
        for (Map.Entry<Long, double[]> one : seen.entrySet()) {
            double good = one.getValue()[0], weight = one.getValue()[1], all = asked - weight;
            // Nobody to compare with, or nothing passed at all. Silence has many reasons, and cut connections have one: a filter.
            if (opened == 0 || all < OTHERS && !(one.getValue()[2] >= CUTS && opened > good)) continue;
            Row before = known.get(one.getKey());
            double share = before == null ? 0 : before.share(now);
            good += before == null ? 0 : before.good * share;
            double expected = (before == null ? 0 : before.expected * share) + weight * (opened - one.getValue()[0]) / all;
            double full = FULL / Math.max(FULL, Math.max(good, expected)); // one long search must not count for ever
            found.put(one.getKey(), new Row(good * full, expected * full, now));
        }
        if (found.size() <= COMPANIES) return found;
        List<Long> keep = new ArrayList<>(found.keySet());
        keep.sort((a, b) -> {
            Row one = found.get(a), other = found.get(b);
            int order = Double.compare((other.good + other.expected) * other.share(now), (one.good + one.expected) * one.share(now));
            return order != 0 ? order : Long.compare(a, b);
        });
        found.keySet().retainAll(keep.subList(0, COMPANIES));
        return found;
    }

    /** How much more often a server of this company answers here than the others do. 1 when nobody knows. */
    static double worth(Map<Long, Row> known, long number, long now) {
        Row row = number == 0 ? null : known.get(number);
        if (row == null) return 1;
        double share = row.share(now);
        return Math.min(MOST, Math.max(LEAST, (row.good * share + 1) / (row.expected * share + 1)));
    }

    /** The same items: those of a company that passes here move forward, those of a closed one back. */
    static <T> List<T> order(List<T> items, Function<T, String> title, Map<Long, Row> known, long now) {
        if (known.isEmpty()) return items;
        double[] ranks = new double[items.size()];
        List<Integer> places = new ArrayList<>();
        for (int i = 0; i < ranks.length; i++) {
            double worth = worth(known, number(title.apply(items.get(i))), now);
            ranks[i] = (i + 1) / (worth * worth);
            places.add(i);
        }
        places.sort((a, b) -> Double.compare(ranks[a], ranks[b])); // stable
        List<T> result = new ArrayList<>();
        for (int place : places) result.add(items.get(place));
        return result;
    }

    // ---- What is kept ----

    /** What cannot be read is no reason for a failure. */
    static Hosting read(String text) {
        Hosting result = new Hosting();
        if (text == null || text.length() > MAX_TEXT) return result;
        for (String line : text.split("\\r?\\n")) {
            String[] words = line.split(" ");
            if (words.length != 5 || !words[0].matches("[a-zA-Z0-9]{1,64}") || !words[1].matches("\\d{1,10}")) continue;
            try {
                long asn = Long.parseLong(words[1]);
                Row row = new Row(Double.parseDouble(words[2]), Double.parseDouble(words[3]), Long.parseLong(words[4]));
                if (asn > 0 && asn < 1L << 32 && row.good >= 0 && row.good < 1e12 && row.expected >= 0 && row.expected < 1e12 && row.at >= 0)
                    result.networks.computeIfAbsent(words[0], name -> new LinkedHashMap<>()).put(asn, row);
            } catch (NumberFormatException damaged) { /* the other lines are good */ }
        }
        return result;
    }

    String save() {
        StringBuilder text = new StringBuilder();
        for (Map.Entry<String, Map<Long, Row>> network : networks.entrySet())
            for (Map.Entry<Long, Row> row : network.getValue().entrySet())
                text.append(String.format(Locale.ROOT, "%s %d %.3f %.3f %d\n", network.getKey(), row.getKey(),
                    row.getValue().good, row.getValue().expected, row.getValue().at));
        return text.toString();
    }

    Map<Long, Row> of(String network, long now) {
        Map<Long, Row> found = new LinkedHashMap<>(network == null || !networks.containsKey(network) ? new LinkedHashMap<>() : networks.get(network));
        found.values().removeIf(row -> now - row.at >= AGE_S || row.at > now + 86_400);
        return found;
    }

    Hosting put(String network, Map<Long, Row> rows) {
        if (network == null || !network.matches("[a-zA-Z0-9]{1,64}")) return this;
        networks.remove(network);
        if (rows != null && !rows.isEmpty()) networks.put(network, rows);
        List<String> names = new ArrayList<>(networks.keySet());
        for (String old : names.subList(0, Math.max(0, names.size() - NETWORKS))) networks.remove(old);
        return this;
    }

    int size() { return networks.size(); }
}
