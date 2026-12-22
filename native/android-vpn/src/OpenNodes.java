// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.io.ByteArrayInputStream;
import java.io.FilterInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.IDN;
import java.net.URL;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

/**
 * Pool v2: Mihomo outbounds and the choices of the open mode. One immutable value.
 *
 * The transfer format is {"pwbpool":2,"nodes":[{"name":...,"type":...,...}]}, where each
 * entry is Node.outbound() of proxy_workbench/unblock/model.py. No Android classes here.
 */
final class OpenNodes {
    static final int MAX_NODES = 512, MAX_BYTES = 1 << 20;
    static final int MAX_SAVED = 3 << 20; // the engine accepts a request of 4 MiB
    private static final String FORMAT = "pwbpool";

    /** A closed code for the screen. Never carries links, keys or file text. */
    static final class Failure extends IllegalArgumentException {
        final String code;
        Failure(String code) {
            super(code);
            this.code = code;
        }
    }

    private static void require(boolean valid, String code) {
        if (!valid) throw new Failure(code);
    }

    // ---- Accepted fields. engine/policy.go has the same table and applies it again. ----

    private static final String COMMON = "type server port udp ip-version tfo mptcp smux";
    private static final String TLS =
        " tls sni servername alpn skip-cert-verify fingerprint name-cert-verify client-fingerprint reality-opts ech-opts";
    private static final String TRANSPORT = " network ws-opts grpc-opts h2-opts http-opts xhttp-opts";
    static final Map<String, Set<String>> FIELDS = new LinkedHashMap<>();

    private static void accept(String kind, String fields) {
        FIELDS.put(kind, new HashSet<>(Arrays.asList(fields.split(" "))));
    }

    static {
        accept("vless", COMMON + TLS + TRANSPORT + " uuid flow packet-encoding encryption");
        accept("vmess", COMMON + TLS + TRANSPORT
            + " uuid alterId cipher packet-encoding mkcp-opts global-padding authenticated-length");
        accept("trojan", COMMON + TLS + TRANSPORT + " password ss-opts");
        accept("ss", COMMON + " cipher password plugin plugin-opts client-fingerprint udp-over-tcp"
            + " udp-over-tcp-version");
        accept("hysteria2", COMMON + " password ports hop-interval up down obfs obfs-password obfs-min-packet-size"
            + " obfs-max-packet-size realm-opts sni skip-cert-verify fingerprint name-cert-verify alpn ech-opts");
        accept("tuic", COMMON + " uuid password token ip heartbeat-interval alpn disable-sni reduce-rtt"
            + " request-timeout udp-relay-mode congestion-controller max-udp-relay-packet-size fast-open"
            + " max-open-streams udp-over-stream udp-over-stream-version sni skip-cert-verify fingerprint"
            + " name-cert-verify ech-opts");
        accept("wireguard", COMMON + " ip ipv6 private-key public-key pre-shared-key reserved mtu persistent-keepalive"
            + " allowed-ips remote-dns-resolve dns amnezia-wg-option");
        accept("anytls", COMMON + " password client-fingerprint sni alpn skip-cert-verify fingerprint name-cert-verify ech-opts"
            + " idle-session-check-interval idle-session-timeout min-idle-session");
    }

    private static final Map<String, String> REQUIRED = new HashMap<>();
    static {
        for (String line : new String[]{"vless uuid", "vmess uuid", "trojan password", "ss cipher password",
                "wireguard private-key public-key", "anytls password"})
            REQUIRED.put(line.split(" ", 2)[0], line.split(" ", 2)[1]);
    }

    private static final Pattern HOST = Pattern.compile("(?=.{1,253}$)(?!-)[A-Za-z0-9_-]{1,63}(?<!-)"
        + "(?:\\.(?!-)[A-Za-z0-9_-]{1,63}(?<!-))*\\.?");
    private static final Pattern NUMBERS = Pattern.compile("[0-9.]+");
    private static final Pattern IPV4 = Pattern.compile(
        "(?:(?:25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])(?:\\.(?!$)|$)){4}");

    static boolean ipv6(String text) {
        int gap = text.indexOf("::");
        if (gap >= 0 && text.indexOf("::", gap + 1) >= 0) return false;
        int groups = 0;
        for (String half : gap < 0 ? new String[]{text} : new String[]{text.substring(0, gap), text.substring(gap + 2)}) {
            if (half.isEmpty() && gap >= 0) continue;
            for (String group : half.split(":", -1)) {
                if (!group.matches("[0-9A-Fa-f]{1,4}")) return false;
                groups++;
            }
        }
        return gap < 0 ? groups == 8 : groups < 8;
    }

    static boolean literal(String text) { return IPV4.matcher(text).matches() || text.indexOf(':') >= 0 && ipv6(text); }

    static String host(Object value) {
        require(value instanceof String, "invalid_server");
        String text = ((String) value).trim();
        if (text.startsWith("[") && text.endsWith("]")) text = text.substring(1, text.length() - 1);
        if (text.indexOf(':') >= 0) {
            require(ipv6(text), "invalid_server");
            return text.toLowerCase(Locale.ROOT);
        }
        try { text = IDN.toASCII(text, IDN.ALLOW_UNASSIGNED); }
        catch (IllegalArgumentException invalid) { throw new Failure("invalid_server"); }
        require(NUMBERS.matcher(text).matches() ? IPV4.matcher(text).matches() : HOST.matcher(text).matches(),
            "invalid_server");
        return text.toLowerCase(Locale.ROOT);
    }

    private static long port(Object value) {
        if (value instanceof String && ((String) value).matches("[0-9]{1,5}")) value = Long.valueOf((String) value);
        require(value instanceof Long && (Long) value >= 1 && (Long) value <= 65535, "invalid_port");
        return (Long) value;
    }

    /** The core reads its profile as YAML, where one of these characters would break every node. */
    private static boolean readable(String text) {
        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);
            if (c < 32 && "\n\r\t".indexOf(c) < 0 || c > 126 && c < 160 && c != 0x85 || c == 0xFEFF || c >= 0xFFFE) return false;
            if (Character.isHighSurrogate(c) && i + 1 < text.length() && Character.isLowSurrogate(text.charAt(i + 1))) i++;
            else if (Character.isSurrogate(c)) return false;
        }
        return true;
    }

    /** JSON data only and bounded. A nested file path never reaches the core. */
    private static Object plain(Object value, int depth) {
        require(depth <= 4, "invalid_field");
        if (value == null || value instanceof Boolean) return value;
        if (value instanceof Integer) return ((Integer) value).longValue();
        if (value instanceof Long) {
            require(Math.abs((Long) value) <= 1L << 53, "invalid_field");
            return value;
        }
        if (value instanceof String) {
            String text = (String) value;
            require(text.length() <= 8192 && readable(text), "invalid_field");
            return text;
        }
        if (value instanceof List) {
            List<Object> copy = new ArrayList<>();
            for (Object item : (List<?>) value) copy.add(plain(item, depth + 1));
            require(copy.size() <= 64, "invalid_field");
            return copy;
        }
        require(value instanceof Map && ((Map<?, ?>) value).size() <= 64, "invalid_field");
        Map<String, Object> copy = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : ((Map<?, ?>) value).entrySet()) {
            String name = (String) entry.getKey();
            require(!name.equals("certificate") && !name.equals("private-key") && readable(name), "invalid_field");
            copy.put(name, plain(entry.getValue(), depth + 1));
        }
        return copy;
    }

    private static String label(String name) {
        StringBuilder text = new StringBuilder();
        name.codePoints().forEach(c -> {
            int type = Character.getType(c);
            boolean hidden = type == Character.CONTROL || type == Character.FORMAT || type == Character.SURROGATE
                || type == Character.PRIVATE_USE || Character.isSpaceChar(c);
            text.appendCodePoint(hidden ? ' ' : c);
        });
        String result = text.toString().trim().replaceAll(" +", " ");
        int size = Math.min(result.codePointCount(0, result.length()), 128);
        return result.substring(0, result.offsetByCodePoints(0, size));
    }

    /** One validated outbound. The key identifies the server and account and ignores the label. */
    static final class Node {
        final String name, key;
        final Map<String, Object> options;

        private Node(String name, Map<String, Object> options, String key) {
            this.name = name;
            this.options = options;
            this.key = key;
        }

        static Node build(Map<String, ?> raw, String name) {
            Object kind = raw.get("type");
            require(kind instanceof String && FIELDS.containsKey(kind), "unsupported_type");
            Map<String, Object> options = new LinkedHashMap<>();
            for (Map.Entry<String, ?> entry : raw.entrySet()) {
                if (entry.getValue() == null || entry.getKey().equals("name")) continue;
                require(FIELDS.get(kind).contains(entry.getKey()), "unsupported_field");
                options.put(entry.getKey(), plain(entry.getValue(), 0));
            }
            options.put("server", host(options.get("server")));
            options.put("port", port(options.get("port")));
            String required = kind.equals("tuic") ? (options.containsKey("token") ? "token" : "uuid password")
                : REQUIRED.getOrDefault(kind, "type");
            for (String field : required.split(" "))
                require(options.get(field) instanceof String && !((String) options.get(field)).isEmpty(),
                    "invalid_credentials");
            String shown = label(name);
            return new Node(shown.isEmpty() ? kind + " " + options.get("server") : shown,
                Collections.unmodifiableMap(options), identity(options));
        }

        private static String identity(Map<String, Object> options) {
            StringBuilder body = new StringBuilder("pwb-unblock-node-v1\0");
            Json.write(body, options, true, false);
            try {
                byte[] hash = MessageDigest.getInstance("SHA-256").digest(body.toString().getBytes(StandardCharsets.UTF_8));
                StringBuilder text = new StringBuilder();
                for (byte b : hash) text.append(String.format(Locale.ROOT, "%02x", b));
                return text.toString();
            } catch (GeneralSecurityException impossible) {
                throw new AssertionError(impossible);
            }
        }

        private Node rename(String other) { return new Node(other, options, key); }

        Map<String, Object> outbound() {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("name", name);
            result.putAll(options);
            return result;
        }

        String kind() { return (String) options.get("type"); }

        /** True when anyone on the path could present another certificate. */
        boolean unverified() {
            return Boolean.TRUE.equals(options.get("skip-cert-verify")) && options.get("fingerprint") == null;
        }

        /** Safe for the screen: protocol, protection and address. */
        String detail() {
            String shape = kind().equals("ss") ? "Shadowsocks" : kind().equals("wireguard")
                ? (options.containsKey("amnezia-wg-option") ? "AmneziaWG" : "WireGuard") : kind().toUpperCase(Locale.ROOT);
            String security = options.containsKey("reality-opts") ? " · Reality"
                : Boolean.TRUE.equals(options.get("tls")) ? " · TLS" : "";
            String server = (String) options.get("server");
            // XHTTP can download from a second server. Both belong to the review.
            Object transport = options.get("xhttp-opts"), down = transport instanceof Map
                ? ((Map<?, ?>) transport).get("download-settings") : null;
            Object other = down instanceof Map ? ((Map<?, ?>) down).get("server") : null;
            return shape + security + " · " + (server.indexOf(':') < 0 ? server : "[" + server + "]")
                + ":" + options.get("port") + (other == null ? "" : " ↓ " + other);
        }
    }

    // ---- Text of a user: pool v2, links, a base64 list or a WireGuard file ----

    static final class Import {
        final List<Node> nodes;
        final int skipped;
        final String subscription;
        final Set<String> strangers; // keys of nodes from public lists

        private Import(List<Node> nodes, int skipped, String subscription, Set<String> strangers) {
            this.nodes = nodes;
            this.skipped = skipped;
            this.subscription = subscription;
            this.strangers = strangers;
        }

        /** The same nodes, taken from a list that anybody can publish. */
        Import ofStrangers() {
            Set<String> keys = new HashSet<>();
            for (Node node : nodes) keys.add(node.key);
            return new Import(nodes, skipped, null, keys);
        }
    }

    /** The address of a list when the text is nothing but one https URL. */
    static String subscription(String text) {
        String line = text.trim().replaceFirst("#\\S*$", ""); // the name that other clients show
        return line.length() <= 2048 && line.matches("https://[^\\s@#]+") && line.indexOf('/', 8) > 0 ? line : null;
    }

    static Import parse(String input) {
        require(input.length() <= MAX_BYTES, "too_large");
        String text = input.replace("\uFEFF", "").trim();
        require(!text.isEmpty(), "nothing_recognized");
        if (text.startsWith("{")) {
            Map<String, Object> document = Json.read(text);
            require(document.containsKey(FORMAT), "unsupported_format");
            return document(document);
        }
        if (text.toLowerCase(Locale.ROOT).contains("[interface]"))
            return unique(OpenLinks.wireguard(text), 0, null);
        if (text.contains("://")) return lines(text);
        require(!Pattern.compile("(?m)^proxies:").matcher(text).find(), "unsupported_format");
        String decoded;
        try { decoded = OpenLinks.text(OpenLinks.base64(text.replaceAll("\\s+", ""))); }
        catch (IllegalArgumentException invalid) { throw new Failure("nothing_recognized"); }
        require(decoded.contains("://"), "nothing_recognized");
        return lines(decoded);
    }

    private static Import document(Map<String, Object> document) {
        require(Long.valueOf(2).equals(document.get(FORMAT)), "unsupported_format");
        require(document.get("nodes") instanceof List, "invalid_json");
        for (String field : document.keySet())
            require(Arrays.asList(FORMAT, "nodes", "subscription", "public").contains(field), "unsupported_field");
        Object strangers = document.getOrDefault("public", Collections.emptyList());
        require(strangers instanceof List && ((List<?>) strangers).stream().allMatch(item -> item instanceof Long), "invalid_json");
        Object address = document.get("subscription");
        require(address == null || address instanceof String && subscription((String) address) != null, "invalid_link");
        List<Node> nodes = new ArrayList<>();
        Set<String> marked = new HashSet<>();
        int skipped = 0;
        long position = -1;
        for (Object item : (List<?>) document.get("nodes")) {
            position++;
            try {
                Map<String, Object> raw = Json.object(item);
                Node node = Node.build(raw, raw.get("name") instanceof String ? (String) raw.get("name") : "");
                nodes.add(node);
                if (((List<?>) strangers).contains(position)) marked.add(node.key);
            } catch (Failure unsupported) {
                skipped++;
            }
        }
        Import list = unique(nodes, skipped, (String) address);
        return new Import(list.nodes, list.skipped, list.subscription, marked);
    }

    private static Import lines(String text) {
        List<Node> nodes = new ArrayList<>();
        int skipped = 0;
        for (String line : text.split("[\r\n]+")) {
            line = line.replace("\uFEFF", "").trim();
            if (line.isEmpty() || line.startsWith("#") || line.startsWith("//")) continue;
            try { nodes.add(OpenLinks.parse(line)); }
            catch (Failure unsupported) { skipped++; }
        }
        return unique(nodes, skipped, null);
    }

    private static Import unique(List<Node> nodes, int skipped, String subscription) {
        List<Node> result = new ArrayList<>();
        Set<String> keys = new HashSet<>(), names = new HashSet<>();
        for (Node node : nodes) {
            if (!keys.add(node.key)) continue;
            if (result.size() == MAX_NODES) {
                skipped++;
                continue;
            }
            String name = node.name;
            for (int number = 2; !names.add(name); number++) name = node.name + " (" + number + ")";
            result.add(name.equals(node.name) ? node : node.rename(name));
        }
        require(!result.isEmpty(), "nothing_recognized");
        return new Import(Collections.unmodifiableList(result), skipped, subscription, Collections.emptySet());
    }

    // ---- The saved choice ----

    enum Mode { ALONE, AUTO, PICKED }

    static final OpenNodes EMPTY = new OpenNodes(Collections.emptyList(), Collections.emptySet(), null, Mode.ALONE, null,
        false, false, Collections.emptyList(), "", Collections.emptySet());

    final List<Node> nodes;
    private final Set<String> own; // keys of the nodes that a refreshed subscription must not remove
    final String subscription;     // https address of the other nodes, or null
    final Mode mode;               // without a server, the fastest node, one chosen node
    final String picked;           // key of the chosen node
    final boolean everything;      // false sends only blocked sites through the nodes
    final boolean quic;            // false closes UDP 443
    final List<String> sites;      // more sites for the nodes
    final String outside;          // packages that never use this VPN
    final Set<String> strangers;   // keys of nodes from public lists, used only when the others do not answer

    private OpenNodes(List<Node> nodes, Set<String> own, String subscription, Mode mode, String picked, boolean everything,
                      boolean quic, List<String> sites, String outside, Set<String> strangers) {
        this.nodes = nodes;
        this.own = own;
        this.subscription = subscription;
        this.picked = mode == Mode.PICKED ? picked : null;
        this.everything = everything;
        this.quic = quic;
        this.sites = Collections.unmodifiableList(new ArrayList<>(sites));
        this.outside = outside;
        Set<String> known = new HashSet<>();
        for (Node node : nodes) if (strangers.contains(node.key)) known.add(node.key);
        this.strangers = Collections.unmodifiableSet(known);
        this.mode = mode;
        require(mode == Mode.ALONE || !nodes.isEmpty(), "no_nodes");
        require(mode != Mode.PICKED || index() >= 0, "no_nodes");
    }

    int index() {
        for (int i = 0; i < nodes.size(); i++) if (nodes.get(i).key.equals(picked)) return i;
        return -1;
    }

    /** Links and files are added to the list. */
    OpenNodes add(Import links) {
        if (links.subscription != null) return subscribe(links, links.subscription);
        List<Node> all = new ArrayList<>(nodes);
        all.addAll(links.nodes);
        Set<String> keys = new HashSet<>(own);
        for (Node node : links.nodes) keys.add(node.key);
        return replace(all, keys, subscription, marks(links));
    }

    /** A key that the person added later on their own is no longer a stranger's. */
    private Set<String> marks(Import list) {
        Set<String> marks = new HashSet<>(strangers);
        for (Node node : list.nodes) if (!list.strangers.contains(node.key)) marks.remove(node.key);
        for (String key : list.strangers) if (nodes.stream().noneMatch(node -> node.key.equals(key))) marks.add(key);
        return marks;
    }

    /** Without one node. Its place in the mode goes to the automatic choice. */
    OpenNodes remove(String key) {
        List<Node> rest = new ArrayList<>(nodes);
        rest.removeIf(node -> node.key.equals(key));
        Set<String> keys = new HashSet<>(own);
        keys.remove(key);
        if (rest.isEmpty()) return withoutNodes();
        return new OpenNodes(rest, keys, subscription, mode == Mode.PICKED && key.equals(picked) ? Mode.AUTO : mode, picked,
            everything, quic, sites, outside, strangers);
    }

    /** A subscription replaces its previous nodes and keeps those added by hand. */
    OpenNodes subscribe(Import list, String address) {
        List<Node> all = new ArrayList<>();
        for (Node node : nodes) if (own.contains(node.key)) all.add(node);
        all.addAll(list.nodes);
        return replace(all, own, address, marks(list));
    }

    private OpenNodes replace(List<Node> all, Set<String> keys, String address, Set<String> marks) {
        List<Node> merged = unique(all, 0, null).nodes;
        boolean kept = mode == Mode.PICKED && merged.stream().anyMatch(node -> node.key.equals(picked));
        // The first import should use the nodes that were just added.
        Mode next = kept ? Mode.PICKED : mode == Mode.ALONE && !nodes.isEmpty() ? Mode.ALONE : Mode.AUTO;
        return new OpenNodes(merged, keys, address, next, picked, everything, quic, sites, outside, marks);
    }

    OpenNodes choose(Mode next, String key) {
        return new OpenNodes(nodes, own, subscription, next, key, everything, quic, sites, outside, strangers);
    }

    OpenNodes rules(boolean all, boolean allowQuic) {
        return new OpenNodes(nodes, own, subscription, mode, picked, all, allowQuic, sites, outside, strangers);
    }

    /** Sites as typed, separated by spaces, commas or lines. A full address is reduced to its host. */
    OpenNodes details(String typed, String packages) {
        List<String> clean = new ArrayList<>();
        for (String word : typed.trim().toLowerCase(Locale.ROOT).split("[\\s,;]+")) {
            if (word.isEmpty()) continue;
            word = word.replaceFirst("^https?://", "").replaceFirst("[/:?#].*$", "").replaceFirst("^(?:\\*\\.|\\.)", "");
            String site = host(word);
            require(!IPV4.matcher(site).matches() && site.indexOf('.') > 0 && site.indexOf('_') < 0, "invalid_site");
            if (site.endsWith(".")) site = site.substring(0, site.length() - 1);
            if (!clean.contains(site)) clean.add(site);
        }
        require(clean.size() <= 200, "invalid_site");
        return new OpenNodes(nodes, own, subscription, mode, picked, everything, quic, clean, packages, strangers);
    }

    OpenNodes withoutNodes() {
        return new OpenNodes(Collections.emptyList(), Collections.emptySet(), null, Mode.ALONE, null, everything, quic,
            sites, outside, Collections.emptySet());
    }

    private Map<String, Object> document(boolean settings) {
        Map<String, Object> document = new LinkedHashMap<>();
        document.put(FORMAT, 2L);
        List<Object> entries = new ArrayList<>();
        for (Node node : nodes) entries.add(node.outbound());
        document.put("nodes", entries);
        if (subscription != null) document.put("subscription", subscription);
        if (!settings) return document;
        document.put("own", own);
        document.put("mode", mode.name());
        document.put("picked", picked);
        document.put("everything", everything);
        document.put("quic", quic);
        document.put("sites", sites);
        document.put("outside", outside);
        document.put("strangers", strangers);
        return document;
    }

    /** The transfer text, readable by parse(). */
    String export() { return Json.text(document(false)); }

    /** The same for the chosen nodes. The subscription address stays here: it opens the whole account. */
    String export(Set<String> keys) {
        List<Object> entries = new ArrayList<>();
        for (Node node : nodes) if (keys.contains(node.key)) entries.add(node.outbound());
        require(!entries.isEmpty(), "no_nodes");
        Map<String, Object> document = new LinkedHashMap<>();
        document.put(FORMAT, 2L);
        document.put("nodes", entries);
        return Json.text(document);
    }

    /** ASCII text for the encrypted file of the app. */
    String save() {
        String text = Json.text(document(true));
        require(text.length() <= MAX_SAVED, "too_large");
        return text;
    }

    static OpenNodes restore(String text) {
        Map<String, Object> document = Json.read(text);
        List<Node> nodes = new ArrayList<>();
        for (Object item : (List<?>) document.get("nodes")) {
            Map<String, Object> raw = Json.object(item);
            nodes.add(Node.build(raw, (String) raw.get("name")));
        }
        List<String> sites = new ArrayList<>();
        for (Object site : (List<?>) document.get("sites")) sites.add((String) site);
        Set<String> own = new HashSet<>();
        for (Object key : (List<?>) document.get("own")) own.add((String) key);
        return new OpenNodes(Collections.unmodifiableList(nodes), own, (String) document.get("subscription"),
            Mode.valueOf((String) document.get("mode")), (String) document.get("picked"),
            (Boolean) document.get("everything"), (Boolean) document.get("quic"), sites, (String) document.get("outside"),
            new HashSet<>(Json.strings(document, "strangers")));
    }

    // ---- Messages of the engine ----

    /** The framed request of engine/policy.go. A check always covers the whole list. */
    byte[] request(boolean check, List<String> resolvers) { return request(check, resolvers, null); }

    /** prefer is the key of the node that worked last. It keeps the address that sites have already seen. */
    byte[] request(boolean check, List<String> resolvers, String prefer) {
        Map<String, Object> request = new LinkedHashMap<>();
        List<Object> entries = new ArrayList<>();
        if (mode != Mode.ALONE) for (Node node : nodes) entries.add(node.outbound());
        request.put("Nodes", entries);
        request.put("Pick", check || mode != Mode.PICKED ? -1L : (long) index());
        for (int i = 0; prefer != null && mode != Mode.ALONE && i < nodes.size(); i++)
            if (nodes.get(i).key.equals(prefer)) request.put("Prefer", i + 1L);
        List<Object> spare = new ArrayList<>();
        for (int i = 0; mode == Mode.AUTO && i < nodes.size(); i++) if (strangers.contains(nodes.get(i).key)) spare.add((long) i);
        if (!spare.isEmpty()) request.put("Spare", spare);
        request.put("Everything", everything);
        request.put("BlockQUIC", !quic);
        request.put("Domains", sites);
        request.put("Resolvers", resolvers);
        request.put("CellularOnly", false);
        byte[] body = Json.text(request).getBytes(StandardCharsets.US_ASCII);
        return ByteBuffer.allocate(4 + body.length).putInt(body.length).put(body).array();
    }

    /** Positions and times. 0 did not answer, -1 was refused by the core, -2 stopped after the first kilobytes. */
    static final class Report {
        final int now;                                       // the node in use, or -1
        final int real;                                      // ms of a request that went the whole way, or 0
        final boolean cut;                                   // connections stop after the first kilobytes
        final String why;                                    // offline, allowed_only, keys, blocked, unclear or empty
        final Map<Integer, Integer> delays;
        final Map<Integer, Integer> sites;                   // test sites of a session without a server
        final Map<Integer, Integer> forms;                   // how a test site opened: 0 without the bypass, else 1 to 3
        final Set<Integer> denied = new HashSet<>();         // the server answered and refused

        Report(String text) {
            Map<String, Object> document = Json.read(text);
            now = (int) Json.number(document, "now");
            real = document.get("real") == null ? 0 : (int) Json.number(document, "real");
            cut = Json.flag(document, "cut");
            why = document.get("why") == null ? "" : Json.string(document, "why");
            delays = pairs(document, "rows");
            sites = pairs(document, "sites");
            forms = pairs(document, "forms");
            for (Object position : Json.list(document, "denied")) denied.add(((Long) position).intValue());
        }

        private static Map<Integer, Integer> pairs(Map<String, Object> document, String name) {
            Map<Integer, Integer> result = new HashMap<>();
            for (Object row : Json.list(document, name)) {
                List<?> pair = (List<?>) row;
                result.put(((Long) pair.get(0)).intValue(), ((Long) pair.get(1)).intValue());
            }
            return result;
        }

        int alive() { return (int) delays.values().stream().filter(delay -> delay > 0).count(); }
    }

    // ---- Subscription ----

    interface Opener { HttpURLConnection open(URL address) throws IOException; }

    /** One bounded download over https. The address itself is a secret and never appears in an error. */
    static Import fetch(String address, Opener opener) { return fetch(address, opener, 60_000); }

    /** A server that sends one byte at a time must not hold the thread longer than this. */
    static Import fetch(String address, Opener opener, long limitMs) {
        long start = System.nanoTime();
        try {
            for (int hop = 0; hop < 4; hop++) {
                require(subscription(address) != null, "invalid_link");
                HttpURLConnection connection = opener.open(new URL(address));
                try {
                    connection.setInstanceFollowRedirects(false);
                    connection.setConnectTimeout(15_000);
                    connection.setReadTimeout(15_000);
                    connection.setUseCaches(false);
                    connection.setRequestProperty("User-Agent", "WorkbenchVPN");
                    int status = connection.getResponseCode();
                    if (status / 100 == 3) {
                        String target = connection.getHeaderField("Location");
                        require(target != null, "subscription_refused");
                        address = new URL(new URL(address), target).toString();
                        continue;
                    }
                    require(status == 200, "subscription_refused");
                    byte[] body;
                    try (InputStream input = new FilterInputStream(connection.getInputStream()) {
                        @Override public int read(byte[] target, int from, int size) throws IOException {
                            if (System.nanoTime() - start > limitMs * 1_000_000) throw new IOException();
                            return super.read(target, from, size);
                        }
                    }) {
                        body = Pool.readBytes(input, MAX_BYTES);
                    } catch (IllegalArgumentException large) {
                        throw new Failure("too_large");
                    }
                    return parse(OpenLinks.text(body));
                } finally {
                    connection.disconnect();
                }
            }
            throw new Failure("subscription_refused");
        } catch (IOException unreachable) {
            throw new Failure("subscription_unreachable");
        }
    }

    static String read(byte[] file) throws IOException {
        return OpenLinks.text(Pool.readBytes(new ByteArrayInputStream(file), MAX_BYTES));
    }
}
