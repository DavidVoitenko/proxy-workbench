// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Json;

/**
 * Servers of strangers through which this phone has seen a country with its own eyes, so the next search there begins
 * with them. One immutable value, sealed in a file of its own. No Android here.
 */
public final class Finds {
    static final int OF_COUNTRY = 20, MOST = 400;
    /** So long the page calls a country checked. Later its servers are still the first ones to try. */
    static final long FRESH_MS = 3 * 86_400_000L;

    public static final class Found {
        public final OpenNodes.Node node;
        final String country;       // what sites have seen
        public final int ms;               // of its last answer
        public final long at;              // when that was
        public final boolean star;         // the person wants it to be tried first

        private Found(OpenNodes.Node node, String country, int ms, long at, boolean star) {
            this.node = node;
            this.country = country;
            this.ms = ms;
            this.at = at;
            this.star = star;
        }

        public boolean fresh(long now) { return now >= at && now - at < FRESH_MS; }
    }

    public static final Finds EMPTY = new Finds(Collections.emptyList());
    final List<Found> rows;
    private final Map<String, Found> byKey;

    private Finds(List<Found> rows) {
        this.rows = Collections.unmodifiableList(rows);
        if (rows.isEmpty()) {
            this.byKey = Collections.emptyMap();
        } else {
            Map<String, Found> map = new HashMap<>(rows.size() * 2);
            for (Found row : rows) map.put(row.node.key, row);
            this.byKey = map;
        }
    }

    public Found of(String key) { return key == null ? null : byKey.get(key); }

    /** Those of one country in the order to try them: stars, then the quickest of today, then the older ones. */
    public List<Found> in(String country, long now) {
        return in(country, now, 0L);
    }

    /** Same, spreading non-star fresh servers of similar speed and old servers with `seed` when `seed != 0`. */
    public List<Found> in(String country, long now, long seed) {
        List<Found> stars = new ArrayList<>(), fresh = new ArrayList<>(), old = new ArrayList<>();
        for (Found row : rows) {
            if (!row.country.equals(country)) continue;
            if (row.star) stars.add(row);
            else if (row.fresh(now)) fresh.add(row);
            else old.add(row);
        }
        stars.sort(Comparator.comparing((Found row) -> !row.fresh(now)).thenComparingInt(row -> row.ms));
        if (seed == 0L) {
            fresh.sort(Comparator.comparingInt(row -> row.ms));
            old.sort(Comparator.comparingInt(row -> row.ms));
        } else {
            fresh = Spread.order(fresh, row -> row.ms, row -> row.node.key, seed);
            old.sort((a, b) -> Spread.compare(seed, a.node.key, b.node.key));
        }
        List<Found> result = new ArrayList<>(stars.size() + fresh.size() + old.size());
        result.addAll(stars);
        result.addAll(fresh);
        result.addAll(old);
        return result;
    }

    /** Countries with a server that has answered lately, and its best time. */
    public Map<String, Integer> working(long now) {
        Map<String, Integer> result = new HashMap<>();
        for (Found row : rows) if (row.fresh(now)) result.merge(row.country, row.ms, Math::min);
        return result;
    }

    /** The quickest servers that have worked in the last day, for another device of the same family. */
    public List<OpenNodes.Node> today(long now, int most) {
        List<Found> fresh = new ArrayList<>();
        for (Found row : rows) if (now >= row.at && now - row.at < 86_400_000L && !row.node.proxy() && row.node.closed() && !row.node.unverified()) fresh.add(row);
        fresh.sort(Comparator.comparingInt(row -> row.ms));
        List<OpenNodes.Node> result = new ArrayList<>();
        for (Found row : fresh.subList(0, Math.min(most, fresh.size()))) result.add(row.node);
        return result;
    }

    /** It has answered just now, and sites have seen this country through it. */
    Finds add(OpenNodes.Node node, String country, int ms, long now) {
        return addBatch(Collections.singletonList(node), Collections.singletonList(country), Collections.singletonList(ms), now);
    }

    /** Adds several servers in one snapshot, keeping stars first and capping the total at MOST. */
    Finds addBatch(List<OpenNodes.Node> nodes, List<String> countries, List<Integer> delays, long now) {
        if (nodes.isEmpty()) return this;
        Map<String, Found> fresh = new LinkedHashMap<>();
        for (int i = nodes.size() - 1; i >= 0; i--) {
            OpenNodes.Node node = nodes.get(i);
            String country = countries.get(i);
            if (fresh.containsKey(node.key) || !Flag.country(country)) continue;
            Found old = byKey.get(node.key);
            fresh.put(node.key, new Found(node, country, delays.get(i), now, old != null && old.star));
        }
        if (fresh.isEmpty()) return this;
        List<Found> next = new ArrayList<>(fresh.size() + rows.size());
        next.addAll(fresh.values());
        for (Found row : rows) if (!fresh.containsKey(row.node.key)) next.add(row);
        Map<String, Integer> count = new HashMap<>();
        List<Found> kept = new ArrayList<>(Math.min(MOST, next.size()));
        for (Found row : next) {
            if (kept.size() >= MOST) break;
            if (row.star) kept.add(row);
        }
        for (Found row : next) {
            if (kept.size() >= MOST) break;
            if (!row.star && count.merge(row.country, 1, Integer::sum) <= OF_COUNTRY) kept.add(row);
        }
        return new Finds(kept);
    }

    /** The person never wants it again. */
    Finds without(String key) {
        List<Found> next = new ArrayList<>(rows);
        next.removeIf(row -> row.node.key.equals(key));
        return new Finds(next);
    }

    Finds star(String key, boolean on) {
        List<Found> next = new ArrayList<>();
        for (Found row : rows) next.add(row.node.key.equals(key) ? new Found(row.node, row.country, row.ms, row.at, on) : row);
        return new Finds(next);
    }

    /** These have been silent while others have answered in the same network. One with a star stays, and is no longer called checked. */
    Finds silent(Collection<String> keys) {
        List<Found> next = new ArrayList<>();
        for (Found row : rows) {
            if (!keys.contains(row.node.key)) next.add(row);
            else if (row.star) next.add(new Found(row.node, row.country, row.ms, 0, true));
        }
        return next.equals(rows) ? this : new Finds(next); // nothing of these was known
    }

    public String save() {
        List<Object> list = new ArrayList<>();
        for (Found row : rows) {
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("node", row.node.outbound());
            item.put("country", row.country);
            item.put("ms", (long) row.ms);
            item.put("at", row.at);
            item.put("star", row.star);
            list.add(item);
        }
        return Json.text(Collections.singletonMap("found", list));
    }

    public static Finds restore(String text) {
        List<Found> rows = new ArrayList<>();
        for (Object item : Json.list(Json.read(text), "found")) {
            Map<String, Object> row = Json.object(item), raw = Json.object(row.get("node"));
            try {
                String country = Json.string(row, "country");
                if (Flag.country(country)) rows.add(new Found(OpenNodes.Node.build(raw, Json.string(raw, "name")), country,
                    (int) Json.number(row, "ms"), Json.number(row, "at"), Json.flag(row, "star")));
            } catch (OpenNodes.Failure other) { /* a kind that this version does not know */ }
        }
        return new Finds(rows);
    }

    // ---- Which countries are near ----

    // Latitude and longitude of the middle, rounded: enough to tell a neighbour from another continent.
    private static final Map<String, double[]> MAP = new HashMap<>();
    static {
        for (String row : ("AD42,2 AE24,54 AF34,66 AL41,20 AM40,45 AO-12,18 AR-35,-65 AT47,14 AU-25,134 AZ40,48 BA44,18 BD24,90 BE51,5 BG43,25 BH26,51 BO-17,-65 BR-10,-52 BY53,28 "
            + "BZ17,-89 CA56,-100 CD-3,23 CH47,8 CL-33,-71 CN35,105 CO4,-73 CR10,-84 CW12,-69 CY35,33 CZ50,15 DE51,10 DK56,10 DO19,-70 DZ28,3 EC-1,-78 EE59,26 EG27,30 ES40,-4 FI62,26 "
            + "FR47,2 GB54,-2 GE42,44 GH8,-1 GI36,-5 GR39,22 GT15,-90 HK22,114 HN15,-87 HR45,16 HU47,19 ID-5,120 IE53,-8 IL31,35 IM54,-4 IN22,79 IQ33,44 IR32,53 IS65,-18 IT43,12 "
            + "JO31,36 JP36,138 KE0,38 KG41,75 KH13,105 KR37,128 KW29,48 KZ48,67 LA18,105 LB34,36 LI47,10 LK7,81 LT55,24 LU50,6 LV57,25 LY27,17 MA32,-6 MC44,7 MD47,29 ME43,19 "
            + "MK42,22 MM21,96 MN46,105 MO22,114 MT36,14 MU-20,58 MV3,73 MX23,-102 MY4,102 NG9,8 NL52,5 NO61,9 NP28,84 NZ-41,174 OM21,57 PA9,-80 PE-10,-76 PH13,122 PK30,70 PL52,19 "
            + "PR18,-66 PS32,35 PT39,-8 PY-23,-58 QA25,51 RO46,25 RS44,21 RU56,38 SA24,45 SC-5,55 SE60,16 SG1,104 SI46,15 SK49,19 SN14,-14 SV14,-89 SY35,38 TH15,101 TJ39,71 TM39,60 "
            + "TN34,9 TR39,35 TW24,121 TZ-6,35 UA49,32 UG1,32 US39,-95 UY-33,-56 UZ41,64 VE8,-66 VN16,107 ZA-29,25 ZW-19,30").split(" ")) {
            String[] place = row.substring(2).split(",");
            MAP.put(row.substring(0, 2), new double[]{Math.toRadians(Integer.parseInt(place[0])), Math.toRadians(Integer.parseInt(place[1]))});
        }
    }

    private static double far(double[] a, double[] b) {
        return Math.acos(Math.max(-1, Math.min(1, Math.sin(a[0]) * Math.sin(b[0]) + Math.cos(a[0]) * Math.cos(b[0]) * Math.cos(a[1] - b[1]))));
    }

    /** At most `most` of these countries, the nearest one first. Those without a place on the map come last. */
    public static List<String> near(String code, Collection<String> among, int most) {
        double[] here = MAP.get(code);
        Set<String> others = new LinkedHashSet<>(among);
        others.remove(code);
        List<String> result = new ArrayList<>(others);
        result.sort(Comparator.comparingDouble((String other) -> here == null || !MAP.containsKey(other) ? 9 : far(here, MAP.get(other))).thenComparing(other -> other));
        return result.subList(0, Math.min(most, result.size()));
    }
}
