// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.io.IOException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.function.BiPredicate;
import org.proxyworkbench.vpn.servers.OpenLinks;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Json;

/**
 * Open lists of other people's servers, from proxy_workbench/unblock/public_sources.json inside the APK.
 * Nobody knows who runs them, so nothing is downloaded without the consent of the person, and every
 * node stays marked: the core uses it only when no key of the person answers.
 */
public final class PublicLists {
    /** One list. `region` is a country code or "any", `purpose` is blocked or whitelist. */
    public static final class Source {
        public final String id, homepage, region, purpose, checked;
        final int nodes;                // on the day in `checked`
        private final List<String> addresses = new ArrayList<>();

        private Source(Map<String, Object> row) {
            id = Json.string(row, "id");
            homepage = Json.string(row, "homepage");
            region = row.get("region") == null ? "any" : Json.string(row, "region");
            purpose = Json.string(row, "purpose");
            checked = Json.string(row, "checked");
            nodes = (int) Json.number(row, "nodes");
            addresses.add(Json.string(row, "url"));
            addresses.addAll(Json.strings(row, "mirrors"));
            // The same delivery network under its other names, which stand at other companies.
            String common = "https://cdn.jsdelivr.net/", githubRaw = "https://raw.githubusercontent.com/";
            for (String address : new ArrayList<>(addresses)) {
                if (address.startsWith(common)) {
                    for (String host : new String[]{"fastly", "gcore", "testingcf"}) {
                        String mirror = "https://" + host + ".jsdelivr.net/" + address.substring(common.length());
                        if (addresses.size() < 16 && !addresses.contains(mirror)) addresses.add(mirror);
                    }
                } else if (address.startsWith(githubRaw)) {
                    String mirror = "https://cdn.statically.io/gh/" + address.substring(githubRaw.length());
                    if (addresses.size() < 16 && !addresses.contains(mirror)) addresses.add(mirror);
                }
            }
        }

        List<String> addresses() { return Collections.unmodifiableList(addresses); }
    }

    /** Loads lists beside each other, each from the first address that has it. */
    public interface Network {
        /**
         * `taken` gets the place of a list and its text, and says whether more are wanted. The text of a list that the
         * network has cut is only a beginning.
         */
        void gather(List<List<String>> lists, int limit, BiPredicate<Integer, byte[]> taken) throws IOException;
    }

    public static final int LINES = 400;
    public static final String PROXYWORKBENCH_GH = "https://proxyworkbench.com/gh";
    private static final String PROJECT_SERVERS_PATH = "/DavidVoitenko/proxy-workbench/servers/";

    private PublicLists() { }

    /** Closed diagnostic label for a server list URL. Never returns a private custom URL. */
    public static String sourceKind(String address, String customMirror) {
        if (address == null || address.isEmpty()) return "";
        String custom = normalizeMirror(customMirror);
        if (!custom.isEmpty()) {
            String normalized = normalizePrefix(address);
            if (normalized.equals(custom) || normalized.startsWith(custom + "/")) return "custom";
        }
        String host = "";
        try {
            java.net.URI uri = java.net.URI.create(address);
            if (uri.getHost() != null) host = uri.getHost().toLowerCase(java.util.Locale.ROOT);
        } catch (IllegalArgumentException ignored) {
            return "mirror";
        }
        if ("github.com".equals(host)) return "github";
        if ("raw.githubusercontent.com".equals(host)) return "github_raw";
        if ("cdn.jsdelivr.net".equals(host) || "fastly.jsdelivr.net".equals(host)
                || "gcore.jsdelivr.net".equals(host) || "testingcf.jsdelivr.net".equals(host)) return "jsdelivr";
        if ("proxyworkbench.com".equals(host)) return "proxyworkbench";
        return "mirror";
    }

    private static String normalizePrefix(String raw) {
        if (raw == null) return "";
        String text = raw.trim().replaceFirst("/+$", "");
        if (text.isEmpty()) return "";
        try {
            java.net.URI uri = java.net.URI.create(text);
            String scheme = uri.getScheme();
            String host = uri.getHost();
            if (scheme == null || host == null) return text;
            int port = uri.getPort();
            String lowerScheme = scheme.toLowerCase(java.util.Locale.ROOT);
            String lowerHost = host.toLowerCase(java.util.Locale.ROOT);
            String portPart = (port != -1 && !(("https".equals(lowerScheme) && port == 443)
                    || ("http".equals(lowerScheme) && port == 80))) ? ":" + port : "";
            String path = uri.getRawPath() == null ? "" : uri.getRawPath().replaceFirst("/+$", "");
            return lowerScheme + "://" + lowerHost + portPart + path;
        } catch (IllegalArgumentException ignored) {
            return text;
        }
    }

    private static boolean isPublicMirrorHost(String host) {
        if (host == null || host.isEmpty() || host.length() > 253 || !host.contains(".")) return false;
        if (host.startsWith("[") || host.endsWith("]") || host.contains(":")) return false;
        if (host.matches("[0-9.]+")) return false;
        String[] blockedSuffixes = {".local", ".localhost", ".internal", ".lan", ".home", ".corp", ".alt", ".home.arpa", ".localdomain"};
        for (String suffix : blockedSuffixes) {
            if (host.endsWith(suffix)) return false;
        }
        String[] labels = host.split("\\.", -1);
        String tld = labels[labels.length - 1];
        if (tld.isEmpty() || !Character.isLetter(tld.charAt(0))) return false;
        for (String label : labels) {
            if (!label.matches("[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")) return false;
        }
        return true;
    }

    private static String normalizeMirror(String raw) {
        if (raw == null) return "";
        String text = raw.trim();
        if (text.isEmpty() || text.length() > 512) return "";
        if (!text.matches("[\\x21-\\x7e]+")) return "";
        java.net.URI uri;
        try {
            uri = java.net.URI.create(text);
        } catch (IllegalArgumentException ignored) {
            return "";
        }
        String scheme = uri.getScheme();
        if (scheme == null || !"https".equalsIgnoreCase(scheme)) return "";
        if (uri.getRawUserInfo() != null || uri.getRawQuery() != null || uri.getRawFragment() != null) return "";
        int port = uri.getPort();
        if (port != -1 && port != 443) return "";
        String rawHost = uri.getHost();
        if (rawHost == null) return "";
        String host = rawHost.toLowerCase(java.util.Locale.ROOT);
        if (!isPublicMirrorHost(host)) return "";
        String path = uri.getRawPath();
        if (path == null) path = "";
        path = path.replaceFirst("/+$", "");
        if (!path.isEmpty()) {
            if (!path.matches("(?:/[A-Za-z0-9._~-]+)+")) return "";
            String[] segments = path.substring(1).split("/", -1);
            for (String seg : segments) {
                if (seg.isEmpty() || ".".equals(seg) || "..".equals(seg)) return "";
            }
        }
        return "https://" + host + path;
    }

    private static Source withFallbacks(Source base, String relPath, boolean fallback, String customMirror) {
        if (!fallback) return base;
        List<String> extra = new ArrayList<>();
        extra.add(PROXYWORKBENCH_GH + PROJECT_SERVERS_PATH + relPath);
        String custom = normalizeMirror(customMirror);
        if (!custom.isEmpty()) extra.add(custom + PROJECT_SERVERS_PATH + relPath);
        for (String url : extra) {
            if (base.addresses.size() < 16 && !base.addresses.contains(url)) {
                base.addresses.add(url);
            }
        }
        return base;
    }

    public static List<Source> read(String catalog) {
        List<Source> result = new ArrayList<>();
        for (Object item : Json.list(Json.read(catalog), "sources")) {
            Map<String, Object> row = Json.object(item);
            // The phone does not read Clash files.
            if (!"clash".equals(row.get("format"))) result.add(new Source(row));
        }
        return Collections.unmodifiableList(result);
    }

    /** The list that GitHub checks for this project every three hours: servers that have just answered, with their real countries. */
    private static final String FRESH = "{\"sources\":[{\"id\":\"proxy-workbench-fresh\",\"format\":\"links\",\"region\":\"any\",\"purpose\":\"blocked\",\"nodes\":3000,"
        + "\"homepage\":\"https://github.com/DavidVoitenko/proxy-workbench\",\"checked\":\"2026-12-23\","
        + "\"url\":\"https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt\",\"mirrors\":["
        + "\"https://raw.githack.com/DavidVoitenko/proxy-workbench/servers/fresh.txt\","
        + "\"https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/fresh.txt\"]}]}";

    /** The pre-checked file for one country (`servers/XX.txt`), using the same mirrors as `fresh.txt`. Returns null for invalid codes. */
    public static Source ofCountry(String code) {
        return ofCountry(code, false, "");
    }

    /** The pre-checked file for one country, optionally appending project and custom fallback mirrors. */
    public static Source ofCountry(String code, boolean fallback, String customMirror) {
        if (code == null || !code.matches("[A-Z]{2}")) return null;
        String json = "{\"sources\":[{\"id\":\"proxy-workbench-country-" + code.toLowerCase(java.util.Locale.ROOT)
            + "\",\"format\":\"links\",\"region\":\"" + code.toLowerCase(java.util.Locale.ROOT)
            + "\",\"purpose\":\"blocked\",\"nodes\":400,"
            + "\"homepage\":\"https://github.com/DavidVoitenko/proxy-workbench\",\"checked\":\"2026-12-23\","
            + "\"url\":\"https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/servers/" + code + ".txt\",\"mirrors\":["
            + "\"https://raw.githack.com/DavidVoitenko/proxy-workbench/servers/servers/" + code + ".txt\","
            + "\"https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/servers/" + code + ".txt\"]}]}";
        return withFallbacks(read(json).get(0), "servers/" + code + ".txt", fallback, customMirror);
    }

    /** The checked list, then those of the catalogue inside the app. */
    public static List<Source> all(String catalog) {
        return all(catalog, false, "");
    }

    /** The checked list with optional fallback mirrors, then those of the catalogue inside the app. */
    public static List<Source> all(String catalog, boolean fallback, String customMirror) {
        List<Source> result = new ArrayList<>();
        result.add(withFallbacks(read(FRESH).get(0), "fresh.txt", fallback, customMirror));
        result.addAll(read(catalog));
        return Collections.unmodifiableList(result);
    }

    /** Lists made for a country first, then the general ones. `limited`: the network opens only approved sites. */
    public static List<Source> suited(List<Source> all, String region, boolean limited) {
        List<Source> result = new ArrayList<>();
        for (Source source : all) if (source.region.equals(region) && source.purpose.equals("whitelist") == limited) result.add(source);
        if (limited) for (Source source : all) if (source.region.equals(region) && !source.purpose.equals("whitelist")) result.add(source);
        for (Source source : all) if (source.purpose.equals("blocked") && !source.region.equals(region)
            && !source.region.matches("[a-z]{2}")) result.add(source);
        return result;
    }

    /** Every list, for the countries of the whole world: the suited ones in their order, then those made for other places. */
    static List<Source> every(List<Source> all, String region, boolean limited) {
        java.util.Set<Source> result = new java.util.LinkedHashSet<>(suited(all, region, limited));
        for (Source source : all) if (source.purpose.equals("blocked")) result.add(source);
        result.addAll(all);
        return new ArrayList<>(result);
    }

    /** The lists that have come and could be read. `taken` says whether more are wanted. */
    public static void load(List<Source> lists, boolean consent, Network network, BiPredicate<Source, OpenNodes.Import> taken) throws IOException {
        load(lists, consent, network, 0L, taken);
    }

    /** The same, sampling long lists with this device's seed when `seed != 0`. */
    public static void load(List<Source> lists, boolean consent, Network network, long seed, BiPredicate<Source, OpenNodes.Import> taken) throws IOException {
        texts(lists, consent, network, OpenNodes.MAX_BYTES, (source, text) -> {
            OpenNodes.Import nodes;
            try { nodes = OpenNodes.parse(some(text, seed)).ofStrangers(); }
            catch (OpenNodes.Failure broken) { return true; } // a page about a block, for example
            return taken.test(source, nodes);
        });
    }

    /** The same as text, one server in a line. For Atlas, which needs the titles of all and the settings of none. */
    static void texts(List<Source> lists, boolean consent, Network network, int limit, BiPredicate<Source, String> taken) throws IOException {
        if (!consent) throw new OpenNodes.Failure("consent_required");
        if (lists.isEmpty()) return;
        List<List<String>> addresses = new ArrayList<>();
        for (Source source : lists) addresses.add(source.addresses);
        network.gather(addresses, limit, (at, body) -> {
            String text;
            try { text = whole(body); }
            catch (OpenNodes.Failure broken) { return true; }
            return taken.test(lists.get(at), text);
        });
    }

    /**
     * Not more lines than a search can use, from all over the list. Some lists have thousands, and a phone would read them
     * for many seconds, while the core waits with the next ones and the person with a server that may be among them.
     */
    public static String some(String text) {
        return some(text, 0L);
    }

    /** Stratified sample across `LINES` strata when `seed != 0`, so different devices pick different lines. */
    public static String some(String text, long seed) {
        String[] lines = text.split("[\r\n]+");
        if (lines.length <= LINES || !text.contains("://") || text.trim().startsWith("{")) return text;
        StringBuilder rest = new StringBuilder();
        for (int i = 0; i < LINES; i++) {
            int start = (int) ((long) i * lines.length / LINES);
            int end = (int) ((long) (i + 1) * lines.length / LINES);
            int pick = seed == 0L || end <= start
                ? start
                : start + (int) Long.remainderUnsigned(Spread.hash(seed, "line:" + i), end - start);
            rest.append(lines[pick]).append('\n');
        }
        return rest.toString();
    }

    /** The whole lines of a list that may end anywhere, also inside a letter. */
    public static String whole(byte[] body) {
        String text = letters(body);
        if (text.trim().startsWith("{")) return text;
        if (!text.contains("://")) {
            String packed = text.replaceAll("\\s+", "");
            try { text = letters(OpenLinks.base64(packed.length() % 4 == 1 ? packed.substring(0, packed.length() - 1) : packed)); }
            catch (IllegalArgumentException other) { return text; }
        }
        int end = text.lastIndexOf('\n');
        // The last line has no end of its own in many lists. When it was cut it cannot be told from a good one by its look.
        return end > 0 ? text.substring(0, end) + (complete(text.substring(end + 1)) ? text.substring(end) : "") : text;
    }

    /** A cut link seldom has a name behind its settings. A lost server of hundreds is nothing, a broken one costs time. */
    private static boolean complete(String line) { return line.indexOf('#') > 0; }

    private static String letters(byte[] body) {
        int end = body.length, back = 0;
        while (back < 3 && back < end && (body[end - 1 - back] & 0xC0) == 0x80) back++;
        if (back < end && (body[end - 1 - back] & 0xC0) == 0xC0) {
            int first = body[end - 1 - back] & 0xFF, length = first >= 0xF0 ? 4 : first >= 0xE0 ? 3 : 2;
            if (back + 1 < length) end -= back + 1;
        }
        return OpenLinks.text(Arrays.copyOf(body, end));
    }
}
