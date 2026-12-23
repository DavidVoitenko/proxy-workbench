// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.io.UnsupportedEncodingException;
import java.net.URLEncoder;
import java.text.Collator;
import java.text.NumberFormat;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.state.Json;
import org.proxyworkbench.vpn.state.Lang;

/**
 * Free proxies of strangers that the core has found, engine/proxies.go, and what the person wants to see of them. In
 * memory only: such a proxy lives for hours, and yesterday's list helps nobody. No Android here, ProxiesScreen shows it.
 */
public final class ProxyFinder {
    /** The lists that the computer reads first, written into the APK by release/proxy_lists.py. */
    public static final String FILE = "proxy_lists.json";
    /** Pre-checked list published every 3 hours on the servers branch; still checked on the device itself. */
    public static final String FRESH_ID = "proxy-workbench-fresh";
    public static final String FRESH_URL = "https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies.txt";
    private static final String FRESH_HOMEPAGE = "https://github.com/DavidVoitenko/proxy-workbench";
    private static final List<String> FRESH_ADDRESSES = Collections.unmodifiableList(java.util.Arrays.asList(
        FRESH_URL,
        "https://raw.githack.com/DavidVoitenko/proxy-workbench/servers/proxies.txt",
        "https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies.txt",
        "https://fastly.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies.txt",
        "https://gcore.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies.txt"));
    public static final int WANT = 30, WAIT_S = 240;
    static final int MAX_FOUND = 300, MAX_SILENT = 2_000, MAX_DEAD = 2_000;
    /** Later "find more" begins again, because the silent ones may be back and the working ones gone. */
    static final long FRESH_MS = 15 * 60_000;

    public static final class Proxy {
        public final String kind, address;     // http or socks5; the address with its port
        public String country, exit;           // that a site has seen, or null
        public int ms;                         // until the first page began to come
        public boolean silent;                 // did not answer when it was asked again

        Proxy(Map<String, Object> row) {
            kind = Json.string(row, "kind");
            address = Json.string(row, "address");
            read(row);
        }

        /** A second answer about the same proxy, or null when it was silent. */
        public void read(Map<String, Object> row) {
            silent = row == null;
            if (row == null) return;
            country = Flag.country(Json.string(row, "country")) ? Json.string(row, "country") : null;
            exit = Json.string(row, "exit").isEmpty() ? null : Json.string(row, "exit");
            ms = (int) Json.number(row, "ms");
        }

        public String url() { return kind + "://" + address; }

        /** The same with the name that it gets beside the person's own servers, which says whose it is. */
        public String named() {
            String name = (country == null ? "" : Flag.draw(country) + " ") + Lang.t("key_public") + " · " + address;
            try { return url() + "#" + URLEncoder.encode(name, "UTF-8").replace("+", "%20"); }
            catch (UnsupportedEncodingException impossible) { return url(); }
        }

        public String place() { return country == null ? Lang.t("proxies_unknown") : Countries.name(country); }

        public String type() { return kind.equals("http") ? "HTTP" : "SOCKS5"; }

        /** One digit after the point: more would be a precision that such a server does not have. */
        public String pace() {
            NumberFormat form = NumberFormat.getInstance(Locale.forLanguageTag(Lang.t("language_code")));
            form.setMinimumFractionDigits(1);
            form.setMaximumFractionDigits(1);
            return Lang.t("proxies_seconds", form.format(Math.max(.1, ms / 1000.0))).replace(' ', '\u00A0');
        }
    }

    /** How a search has ended. ENOUGH and TIME leave addresses behind that nobody has asked. */
    public enum End {
        ENOUGH, ALL, TIME, NO_LISTS, NO_SERVER;

        public static End of(Map<String, Object> answer) {
            try { return valueOf(Json.string(answer, "why").toUpperCase(Locale.ROOT)); }
            catch (IllegalArgumentException unknown) { return ALL; }
        }
    }

    public final List<Proxy> found = new ArrayList<>(); // in the order of their coming, so nothing moves below a finger
    private final Set<String> silent = new LinkedHashSet<>();
    private final Set<String> dead = new LinkedHashSet<>(); // of this search, until something has answered in it
    private boolean lives;
    public String country, kind = "";      // the choice of the person: null and an empty text are any
    public int addresses, checked, lists;  // of the present search
    public long at;                        // when the last one has ended or begun, by a clock that never goes back

    /** What the core gets. `only`: through the server that hides the address of this phone. */
    public Map<String, Object> search(String catalog, boolean only, long now) {
        if (!fresh(now)) {
            found.clear();
            silent.clear();
        }
        at = now;
        dead.clear();
        lives = false;
        addresses = checked = lists = 0;
        List<Object> all = new ArrayList<>();
        Map<String, Object> fresh = new LinkedHashMap<>();
        fresh.put("Addresses", new ArrayList<Object>(FRESH_ADDRESSES));
        fresh.put("Kind", "");
        all.add(fresh);
        for (Object item : Json.list(Json.read(catalog), "lists")) {
            Map<String, Object> row = Json.object(item);
            List<String> rowAddresses = Json.strings(row, "addresses");
            if (FRESH_ID.equals(Json.string(row, "id")) || rowAddresses.contains(FRESH_URL)) continue;
            Map<String, Object> list = new LinkedHashMap<>();
            list.put("Addresses", new ArrayList<Object>(rowAddresses));
            list.put("Kind", Json.string(row, "kind"));
            all.add(list);
        }
        Set<Object> skip = new LinkedHashSet<>(silent);
        for (Proxy proxy : found) skip.add(proxy.address);
        Map<String, Object> task = new LinkedHashMap<>();
        task.put("Lists", all);
        task.put("Country", country == null ? "" : country);
        task.put("Kind", kind);
        task.put("Skip", new ArrayList<>(skip));
        task.put("Want", (long) WANT);
        task.put("Wait", (long) WAIT_S);
        task.put("Only", only);
        return task;
    }

    /** Pages of the lists, so that everybody can see where the addresses come from. */
    public static List<String> homepages(String catalog) {
        Set<String> pages = new LinkedHashSet<>();
        pages.add(FRESH_HOMEPAGE.replaceFirst("^https://", ""));
        for (Object item : Json.list(Json.read(catalog), "lists")) pages.add(Json.string(Json.object(item), "homepage").replaceFirst("^https://", ""));
        return new ArrayList<>(pages);
    }

    public static Map<String, Object> again(Proxy proxy, boolean only) {
        Map<String, Object> task = new LinkedHashMap<>();
        task.put("Check", proxy.url());
        task.put("Only", only);
        return task;
    }

    public boolean fresh(long now) { return !found.isEmpty() && now - at < FRESH_MS; }

    private static void addBounded(Set<String> target, String value, int limit) {
        if (target.size() >= limit && !target.contains(value)) {
            java.util.Iterator<String> it = target.iterator();
            if (it.hasNext()) { it.next(); it.remove(); }
        }
        target.add(value);
    }

    /** News of the core. Returns what is new for the page. */
    public List<Proxy> hear(Map<String, Object> news, long now) {
        at = now;
        lists = (int) Json.number(news, "lists");
        addresses = (int) Json.number(news, "addresses");
        checked = (int) Json.number(news, "checked");
        for (String item : Json.strings(news, "dead")) addBounded(dead, item, MAX_DEAD);
        lives |= !Json.list(news, "found").isEmpty();
        if (lives) { // where nothing answers at all, the network is to blame and not the proxies
            for (String item : dead) addBounded(silent, item, MAX_SILENT);
            dead.clear();
        }
        List<Proxy> fresh = new ArrayList<>();
        for (Object item : Json.list(news, "found")) {
            if (found.size() + fresh.size() >= MAX_FOUND) break;
            Proxy proxy = new Proxy(Json.object(item));
            // Behind another address of the lists may stand the same one that sites see.
            boolean known = found.stream().anyMatch(old -> old.address.equals(proxy.address) || old.exit != null && old.exit.equals(proxy.exit));
            if (known) addBounded(silent, proxy.address, MAX_SILENT);
            else fresh.add(proxy);
        }
        found.addAll(fresh);
        return fresh;
    }

    /** After the end the fast ones come first, and what has fallen silent last. */
    public void sort() { found.sort(Comparator.comparing((Proxy proxy) -> proxy.silent).thenComparing(proxy -> proxy.ms)); }

    public boolean wanted(Proxy proxy) { return (country == null || country.equals(proxy.country)) && (kind.isEmpty() || kind.equals(proxy.kind)); }

    public List<Proxy> shown() {
        List<Proxy> rows = new ArrayList<>();
        for (Proxy proxy : found) if (wanted(proxy)) rows.add(proxy);
        return rows;
    }

    /** How many of them answered when they were asked last. */
    public static int working(List<Proxy> rows) { return (int) rows.stream().filter(proxy -> !proxy.silent).count(); }

    /** One line for each proxy that works, as any other program takes them. */
    public String text() {
        StringBuilder text = new StringBuilder();
        for (Proxy proxy : shown()) if (!proxy.silent) text.append(proxy.url()).append('\n');
        return text.toString();
    }

    /** Countries of proxies that have been seen, with their number, the largest first. */
    public Map<String, Integer> places() {
        Map<String, Integer> count = new TreeMap<>();
        for (Proxy proxy : found) if (proxy.country != null && !proxy.silent && (kind.isEmpty() || kind.equals(proxy.kind))) count.merge(proxy.country, 1, Integer::sum);
        List<String> codes = new ArrayList<>(count.keySet());
        codes.sort(Comparator.comparing((String code) -> -count.get(code)).thenComparing(Countries::name));
        Map<String, Integer> result = new LinkedHashMap<>();
        for (String code : codes) result.put(code, count.get(code));
        return result;
    }

    /** All other countries by name. Nobody knows yet whether a proxy works there, and the page says so. */
    public List<String> others(Collection<String> places) {
        List<String> rest = new ArrayList<>();
        for (String code : Locale.getISOCountries()) if (!places.contains(code) && !Countries.name(code).equals(code)) rest.add(code);
        Collator names = Collator.getInstance(Locale.forLanguageTag(Lang.t("language_code")));
        rest.sort(Comparator.comparing(Countries::name, names));
        return Collections.unmodifiableList(rest);
    }
}
