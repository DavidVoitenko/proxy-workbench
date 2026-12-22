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
import java.nio.charset.CharacterCodingException;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Collection;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.regex.Matcher;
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

    // ---- Accepted fields. engine/main.go has the same table and applies it again. ----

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
            write(body, options, true, false);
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

    // ---- JSON ----

    private static final class Reader {
        private final String text;
        private int at;

        Reader(String text) { this.text = text; }

        static Object read(String text) {
            Reader reader = new Reader(text);
            Object value = reader.value(0);
            reader.space();
            require(reader.at == text.length(), "invalid_json");
            return value;
        }

        private void space() {
            while (at < text.length() && " \t\r\n".indexOf(text.charAt(at)) >= 0) at++;
        }

        private char next() {
            require(at < text.length(), "invalid_json");
            return text.charAt(at++);
        }

        private boolean take(char expected) {
            space();
            if (at >= text.length() || text.charAt(at) != expected) return false;
            at++;
            return true;
        }

        private Object value(int depth) {
            require(depth <= 12, "invalid_json");
            space();
            char first = next();
            if (first == '{') {
                Map<String, Object> result = new LinkedHashMap<>();
                if (take('}')) return result;
                do {
                    require(take('"'), "invalid_json");
                    String name = string();
                    require(take(':') && !result.containsKey(name), "invalid_json");
                    result.put(name, value(depth + 1));
                } while (take(','));
                require(take('}'), "invalid_json");
                return result;
            }
            if (first == '[') {
                List<Object> result = new ArrayList<>();
                if (take(']')) return result;
                do result.add(value(depth + 1)); while (take(','));
                require(take(']'), "invalid_json");
                return result;
            }
            if (first == '"') return string();
            int start = at - 1;
            while (at < text.length() && ",]} \t\r\n".indexOf(text.charAt(at)) < 0) at++;
            String word = text.substring(start, at);
            if (word.equals("true") || word.equals("false")) return word.equals("true");
            if (word.equals("null")) return null;
            require(word.matches("-?(?:0|[1-9][0-9]{0,17})(?:\\.0)?"), "invalid_json");
            return Long.valueOf(word.endsWith(".0") ? word.substring(0, word.length() - 2) : word);
        }

        private String string() {
            StringBuilder result = new StringBuilder();
            for (char c; (c = next()) != '"';) {
                require(c >= 32, "invalid_json");
                if (c == '\\') {
                    c = next();
                    int escape = "\"\\/bfnrt".indexOf(c);
                    if (c == 'u') {
                        require(at + 4 <= text.length() && text.substring(at, at + 4).matches("[0-9A-Fa-f]{4}"), "invalid_json");
                        c = (char) Integer.parseInt(text.substring(at, at + 4), 16);
                        at += 4;
                    } else {
                        require(escape >= 0, "invalid_json");
                        c = "\"\\/\b\f\n\r\t".charAt(escape);
                    }
                }
                result.append(c);
            }
            return result.toString();
        }
    }

    /** Sorted without ASCII escapes is the canonical text of model.py, ASCII is used everywhere else. */
    private static void write(StringBuilder out, Object value, boolean sorted, boolean ascii) {
        if (value instanceof Map) {
            Map<?, ?> map = sorted ? new TreeMap<>((Map<?, ?>) value) : (Map<?, ?>) value;
            char mark = '{';
            for (Map.Entry<?, ?> entry : map.entrySet()) {
                out.append(mark);
                mark = ',';
                write(out, entry.getKey(), sorted, ascii);
                out.append(':');
                write(out, entry.getValue(), sorted, ascii);
            }
            out.append(mark == '{' ? "{}" : "}");
        } else if (value instanceof Collection) {
            char mark = '[';
            for (Object item : (Collection<?>) value) {
                out.append(mark);
                mark = ',';
                write(out, item, sorted, ascii);
            }
            out.append(mark == '[' ? "[]" : "]");
        } else if (value instanceof String) {
            out.append('"');
            for (char c : ((String) value).toCharArray()) {
                int escape = "\"\\\b\f\n\r\t".indexOf(c);
                if (escape >= 0) out.append('\\').append("\"\\bfnrt".charAt(escape));
                else if (c < 32 || ascii && c > 126) out.append(String.format(Locale.ROOT, "\\u%04x", (int) c));
                else out.append(c);
            }
            out.append('"');
        } else {
            out.append(value);
        }
    }

    private static String json(Object value) {
        StringBuilder out = new StringBuilder();
        write(out, value, false, true);
        return out.toString();
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> object(Object value) {
        require(value instanceof Map, "invalid_json");
        return (Map<String, Object>) value;
    }

    static Map<String, Object> readObject(String text) { return object(Reader.read(text)); }

    // ---- Text of a user: pool v2, links, a base64 list or a WireGuard file ----

    static final class Import {
        final List<Node> nodes;
        final int skipped;
        final String subscription;
        final int strangers; // nodes that the desktop marked as public

        private Import(List<Node> nodes, int skipped, String subscription, int strangers) {
            this.nodes = nodes;
            this.skipped = skipped;
            this.subscription = subscription;
            this.strangers = strangers;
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
            Map<String, Object> document = readObject(text);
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
        int skipped = 0;
        for (Object item : (List<?>) document.get("nodes")) {
            try {
                Map<String, Object> raw = object(item);
                nodes.add(Node.build(raw, raw.get("name") instanceof String ? (String) raw.get("name") : ""));
            } catch (Failure unsupported) {
                skipped++;
            }
        }
        Import list = unique(nodes, skipped, (String) address);
        return new Import(list.nodes, list.skipped, list.subscription, ((List<?>) strangers).size());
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
        return new Import(Collections.unmodifiableList(result), skipped, subscription, 0);
    }

    // ---- The saved choice ----

    enum Mode { ALONE, AUTO, PICKED }

    static final OpenNodes EMPTY = new OpenNodes(Collections.emptyList(), Collections.emptySet(), null, Mode.ALONE, null,
        false, false, Collections.emptyList(), "");

    final List<Node> nodes;
    private final Set<String> own; // keys of the nodes that a refreshed subscription must not remove
    final String subscription;     // https address of the other nodes, or null
    final Mode mode;               // without a server, the fastest node, one chosen node
    final String picked;           // key of the chosen node
    final boolean everything;      // false sends only blocked sites through the nodes
    final boolean quic;            // false closes UDP 443
    final List<String> sites;      // more sites for the nodes
    final String outside;          // packages that never use this VPN

    private OpenNodes(List<Node> nodes, Set<String> own, String subscription, Mode mode, String picked, boolean everything,
                      boolean quic, List<String> sites, String outside) {
        this.nodes = nodes;
        this.own = own;
        this.subscription = subscription;
        this.picked = mode == Mode.PICKED ? picked : null;
        this.everything = everything;
        this.quic = quic;
        this.sites = Collections.unmodifiableList(new ArrayList<>(sites));
        this.outside = outside;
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
        return replace(all, keys, subscription);
    }

    /** A subscription replaces its previous nodes and keeps those added by hand. */
    OpenNodes subscribe(Import list, String address) {
        List<Node> all = new ArrayList<>();
        for (Node node : nodes) if (own.contains(node.key)) all.add(node);
        all.addAll(list.nodes);
        return replace(all, own, address);
    }

    private OpenNodes replace(List<Node> all, Set<String> keys, String address) {
        List<Node> merged = unique(all, 0, null).nodes;
        boolean kept = mode == Mode.PICKED && merged.stream().anyMatch(node -> node.key.equals(picked));
        // The first import should use the nodes that were just added.
        Mode next = kept ? Mode.PICKED : mode == Mode.ALONE && !nodes.isEmpty() ? Mode.ALONE : Mode.AUTO;
        return new OpenNodes(merged, keys, address, next, picked, everything, quic, sites, outside);
    }

    OpenNodes choose(Mode next, String key) {
        return new OpenNodes(nodes, own, subscription, next, key, everything, quic, sites, outside);
    }

    OpenNodes rules(boolean all, boolean allowQuic) {
        return new OpenNodes(nodes, own, subscription, mode, picked, all, allowQuic, sites, outside);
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
        return new OpenNodes(nodes, own, subscription, mode, picked, everything, quic, clean, packages);
    }

    OpenNodes withoutNodes() {
        return new OpenNodes(Collections.emptyList(), Collections.emptySet(), null, Mode.ALONE, null, everything, quic,
            sites, outside);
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
        return document;
    }

    /** The transfer text, readable by parse(). */
    String export() { return json(document(false)); }

    /** ASCII text for the encrypted file of the app. */
    String save() {
        String text = json(document(true));
        require(text.length() <= MAX_SAVED, "too_large");
        return text;
    }

    static OpenNodes restore(String text) {
        Map<String, Object> document = readObject(text);
        List<Node> nodes = new ArrayList<>();
        for (Object item : (List<?>) document.get("nodes")) {
            Map<String, Object> raw = object(item);
            nodes.add(Node.build(raw, (String) raw.get("name")));
        }
        List<String> sites = new ArrayList<>();
        for (Object site : (List<?>) document.get("sites")) sites.add((String) site);
        Set<String> own = new HashSet<>();
        for (Object key : (List<?>) document.get("own")) own.add((String) key);
        return new OpenNodes(Collections.unmodifiableList(nodes), own, (String) document.get("subscription"),
            Mode.valueOf((String) document.get("mode")), (String) document.get("picked"),
            (Boolean) document.get("everything"), (Boolean) document.get("quic"), sites, (String) document.get("outside"));
    }

    // ---- Messages of the engine ----

    /** The framed request of engine/main.go. A check always covers the whole list. */
    byte[] request(boolean check, List<String> resolvers) {
        Map<String, Object> request = new LinkedHashMap<>();
        List<Object> entries = new ArrayList<>();
        if (mode != Mode.ALONE) for (Node node : nodes) entries.add(node.outbound());
        request.put("Nodes", entries);
        request.put("Pick", check || mode != Mode.PICKED ? -1L : (long) index());
        request.put("Everything", everything);
        request.put("BlockQUIC", !quic);
        request.put("Domains", sites);
        request.put("Resolvers", resolvers);
        request.put("CellularOnly", false);
        byte[] body = json(request).getBytes(StandardCharsets.US_ASCII);
        return ByteBuffer.allocate(4 + body.length).putInt(body.length).put(body).array();
    }

    /** Positions and times. 0 did not answer, -1 was refused by the core. */
    static final class Report {
        final int now;
        final Map<Integer, Integer> delays = new HashMap<>();

        Report(String text) {
            Map<String, Object> document = readObject(text);
            now = ((Long) document.get("now")).intValue();
            if (document.get("rows") == null) return;
            for (Object row : (List<?>) document.get("rows")) {
                List<?> pair = (List<?>) row;
                delays.put(((Long) pair.get(0)).intValue(), ((Long) pair.get(1)).intValue());
            }
        }

        int alive() { return (int) delays.values().stream().filter(delay -> delay > 0).count(); }
    }

    /** A message of Recovery in the words of the open mode. */
    String status(String message, Report report) {
        if (message.equals("DNS через туннель работает")) {
            // This mode starts anyway: a network with a list of allowed sites must keep them.
            if (mode == Mode.ALONE) return report != null && !report.delays.isEmpty() && report.alive() == 0
                ? "Обход блокировок включён · проверочные сайты не ответили" : "Обход блокировок включён · без сервера";
            int at = report == null ? -1 : report.now;
            if (at < 0 || at >= nodes.size()) return "Подключено";
            Integer delay = report.delays.get(at);
            return "Подключено · " + nodes.get(at).name + (delay == null || delay <= 0 ? "" : " · " + delay + " мс");
        }
        if (message.startsWith("Проверка DNS через туннель"))
            return mode == Mode.ALONE ? "Проверка сети. Трафик заблокирован" : "Поиск рабочего узла. Трафик заблокирован";
        if (message.startsWith("Соединение не подтверждено"))
            return (mode == Mode.ALONE ? "Сеть не отвечает" : "Рабочий узел не найден") + ". Трафик заблокирован, повтор в течение минуты";
        return message;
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

/**
 * Share links. The options equal those of parse_link in proxy_workbench/unblock/links.py, so one node
 * has one key on both devices. The core checks the values again and reports what it refuses.
 */
final class OpenLinks {
    private OpenLinks() { }

    private static OpenNodes.Failure bad(String code) { return new OpenNodes.Failure(code); }

    static byte[] base64(String text) {
        String plain = text.replaceAll("\\s+", "").replace('-', '+').replace('_', '/').replaceAll("=+$", "");
        return Base64.getDecoder().decode(plain);
    }

    static String text(byte[] bytes) {
        try { return StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(bytes)).toString(); }
        catch (CharacterCodingException invalid) { throw bad("invalid_text"); }
    }

    /** Percent escapes only. A literal plus is common in keys. */
    static String unquote(String text) {
        if (text.indexOf('%') < 0) return text;
        byte[] source = text.getBytes(StandardCharsets.UTF_8);
        ByteBuffer out = ByteBuffer.allocate(source.length);
        for (int i = 0; i < source.length; i++) {
            if (source[i] != '%') {
                out.put(source[i]);
                continue;
            }
            int high = i + 2 < source.length ? Character.digit(source[i + 1], 16) : -1;
            int low = high < 0 ? -1 : Character.digit(source[i + 2], 16);
            if (low < 0) throw bad("invalid_link");
            out.put((byte) (high << 4 | low));
            i += 2;
        }
        return text(Arrays.copyOf(out.array(), out.position()));
    }

    private static Map<String, Object> map(Object... pairs) {
        Map<String, Object> result = new LinkedHashMap<>();
        for (int i = 0; i < pairs.length; i += 2) result.put((String) pairs[i], pairs[i + 1]);
        return result;
    }

    private static Map<String, String> names(String pairs) {
        Map<String, String> result = new LinkedHashMap<>();
        for (String pair : pairs.split(" ")) result.put(pair.split(":", 2)[0], pair.split(":", 2)[1]);
        return result;
    }

    private static boolean has(Map<String, String> q, String key) { return q.get(key) != null && !q.get(key).isEmpty(); }

    private static String first(Map<String, String> q, String... keys) {
        for (String key : keys) if (has(q, key)) return q.get(key);
        return null;
    }

    private static String low(Map<String, String> q, String key) {
        return has(q, key) ? q.get(key).toLowerCase(Locale.ROOT) : "";
    }

    // ---- Types of the options ----

    private static final class Shape extends HashMap<String, Object> {
        Shape of(String kind, String names) {
            for (String name : names.split(" ")) put(name, kind);
            return this;
        }
        Shape with(String name, Object kind) {
            put(name, kind);
            return this;
        }
    }

    private static final Map<String, String> XHTTP = names("headers:headers noGRPCHeader:no-grpc-header"
        + " xPaddingBytes:x-padding-bytes xPaddingObfsMode:x-padding-obfs-mode xPaddingKey:x-padding-key"
        + " xPaddingHeader:x-padding-header xPaddingPlacement:x-padding-placement xPaddingMethod:x-padding-method"
        + " uplinkHTTPMethod:uplink-http-method sessionPlacement:session-placement sessionKey:session-key"
        + " sessionIDPlacement:session-placement sessionIDKey:session-key sessionIDTable:session-table"
        + " sessionIDLength:session-length seqPlacement:seq-placement seqKey:seq-key"
        + " uplinkDataPlacement:uplink-data-placement uplinkDataKey:uplink-data-key uplinkChunkSize:uplink-chunk-size"
        + " scMaxEachPostBytes:sc-max-each-post-bytes scMinPostsIntervalMs:sc-min-posts-interval-ms"
        + " maxReceiveBufferPerStream:max-receive-buffer-per-stream");
    private static final Map<String, String> XMUX = names("maxConcurrency:max-concurrency maxConnections:max-connections"
        + " cMaxReuseTimes:c-max-reuse-times hMaxRequestTimes:h-max-request-times"
        + " hMaxReusableSecs:h-max-reusable-secs hKeepAlivePeriod:h-keep-alive-period");
    private static final Map<String, String> REALITY_NAMES = names(
        "pbk:public-key sid:short-id spx:spider-x support-x25519mlkem768:support-x25519mlkem768");

    private static final Shape REALITY = new Shape().of("text", "public-key short-id spider-x")
        .of("flag", "support-x25519mlkem768");
    private static final Shape ECH = new Shape().of("text", "config query-server-name").of("flag", "enable");
    private static final Shape REUSE = new Shape().of("text", String.join(" ", XMUX.values())).of("number", "h-keep-alive-period");
    private static final Shape DOWNLOAD = new Shape()
        .of("text", "path host server servername client-fingerprint").of("number", "port max-receive-buffer-per-stream")
        .of("switch", "tls skip-cert-verify").of("blank", "fingerprint name-cert-verify").of("texts", "alpn").of("map", "headers")
        .with("reuse-settings", REUSE)
        .with("ech-opts", new Shape().of("text", "config query-server-name").of("switch", "enable"))
        .with("reality-opts", new Shape().of("text", "short-id spider-x").of("flag", "support-x25519mlkem768")
            .of("blank", "public-key"));
    private static final Map<String, Shape> PLUGINS = new HashMap<>();
    static {
        PLUGINS.put("obfs", new Shape().of("text", "mode host"));
        PLUGINS.put("v2ray-plugin", new Shape().of("text", "mode host path fingerprint name-cert-verify").of("switch", "mux")
            .of("map", "headers").with("ech-opts", ECH)
            .of("flag", "tls skip-cert-verify v2ray-http-upgrade v2ray-http-upgrade-fast-open"));
        PLUGINS.put("gost-plugin", PLUGINS.get("v2ray-plugin"));
        PLUGINS.put("shadow-tls", new Shape().of("text", "host password fingerprint name-cert-verify").of("number", "version")
            .of("flag", "skip-cert-verify").of("texts", "alpn"));
        PLUGINS.put("restls", new Shape().of("text",
            "host password version-hint restls-script fingerprint name-cert-verify").of("flag", "skip-cert-verify"));
    }
    private static final Shape AMNEZIA = new Shape()
        .of("text", "h1 h2 h3 h4 i1 i2 i3 i4 i5 j1 j2 j3 header-protection-key content-padding-addition rekey-after-time"
            + " rekey-timeout reject-after-time keepalive-timeout max-handshake-attempts")
        .of("number", "version jc jmin jmax s1 s2 s3 s4 itime").of("flag", "random-trailers disable-cookies");
    /** Options that a link may name directly. */
    private static final Shape COPIED = new Shape()
        .of("text", "packet-encoding ip-version ports hop-interval up down obfs obfs-password private-key public-key"
            + " pre-shared-key udp-relay-mode congestion-controller")
        .of("number", "heartbeat-interval request-timeout max-udp-relay-packet-size max-open-streams mtu"
            + " persistent-keepalive idle-session-check-interval idle-session-timeout min-idle-session udp-over-tcp-version"
            + " udp-over-stream-version obfs-min-packet-size obfs-max-packet-size")
        .of("flag", "udp tfo mptcp global-padding authenticated-length udp-over-tcp disable-sni reduce-rtt fast-open"
            + " remote-dns-resolve udp-over-stream").of("texts", "dns allowed-ips").of("raw", "reserved");
    private static final Shape OPTIONS = new Shape()
        .of("text", "type server uuid password token cipher flow encryption network servername sni client-fingerprint"
            + " fingerprint name-cert-verify plugin ip ipv6").of("number", "alterId").of("flag", "tls skip-cert-verify").of("texts", "alpn")
        .of("raw", "port plugin-opts").with("reality-opts", REALITY).with("ech-opts", ECH)
        .with("ws-opts", new Shape().of("text", "path early-data-header-name").of("number", "max-early-data")
            .of("flag", "v2ray-http-upgrade v2ray-http-upgrade-fast-open").of("map", "headers"))
        .with("grpc-opts", new Shape().of("text", "grpc-service-name"))
        .with("h2-opts", new Shape().of("text", "path").of("texts", "host"))
        .with("http-opts", new Shape().of("text", "method").of("texts", "path").of("lists", "headers"))
        .with("xhttp-opts", new Shape().of("text", String.join(" ", XHTTP.values()) + " path host mode")
            .of("number", "max-receive-buffer-per-stream").of("flag", "no-grpc-header x-padding-obfs-mode").of("map", "headers")
            .with("reuse-settings", REUSE).with("download-settings", DOWNLOAD))
        .with("mkcp-opts", new Shape().of("text", "seed header").of("flag", "congestion")
            .of("number", "mtu tti uplink-capacity downlink-capacity write-buffer read-buffer"))
        .with("realm-opts", new Shape().of("text", "server-url token realm-id sni name-cert-verify fingerprint")
            .of("flag", "enable skip-cert-verify").of("texts", "stun-servers alpn"))
        .with("amnezia-wg-option", AMNEZIA);
    static { OPTIONS.putAll(COPIED); }

    /** Other spellings of the copied options. */
    private static final Map<String, String> NAMES = names("congestion-control:congestion-controller"
        + " zero-rtt-handshake:reduce-rtt upmbps:up downmbps:down mport:ports obfspassword:obfs-password"
        + " publickey:public-key presharedkey:pre-shared-key psk:pre-shared-key privatekey:private-key"
        + " allowedips:allowed-ips keepalive:persistent-keepalive persistentkeepalive:persistent-keepalive"
        + " fastopen:tfo uot:udp-over-tcp packetencoding:packet-encoding");
    private static final List<String> BROWSERS = Arrays.asList(("chrome firefox safari ios android edge 360 qq random"
        + " randomized chrome120 firefox120 safari16 chrome_psk chrome_psk_shuffle chrome_padding_psk_shuffle chrome_pq"
        + " chrome_pq_psk").split(" "));
    private static final Map<String, String> CIPHERS = names("chacha20-poly1305:chacha20-ietf-poly1305"
        + " xchacha20-poly1305:xchacha20-ietf-poly1305 aead_aes_128_gcm:aes-128-gcm aead_aes_256_gcm:aes-256-gcm"
        + " aead_chacha20_poly1305:chacha20-ietf-poly1305 plain:none");
    private static final Map<String, String> KCP = names("mtu:mtu tti:tti uplinkCapacity:uplink-capacity"
        + " downlinkCapacity:downlink-capacity congestion:congestion seed:seed headerType:header");
    private static final Pattern EARLY = Pattern.compile("(?<=[?&])ed=([0-9]{1,9})(?:&|$)");

    /** null for any other word. */
    private static Boolean word(String value) {
        String text = value.trim().toLowerCase(Locale.ROOT);
        return Arrays.asList("true", "1", "yes", "on").contains(text) ? Boolean.TRUE
            : Arrays.asList("false", "0", "no", "off", "").contains(text) ? Boolean.FALSE : null;
    }

    private static boolean on(String value) { return value != null && Boolean.TRUE.equals(word(value)); }

    private static boolean empty(Object value) {
        return value == null || value.equals("") || value.equals(0L) || value.equals(false)
            || value instanceof Collection && ((Collection<?>) value).isEmpty()
            || value instanceof Map && ((Map<?, ?>) value).isEmpty();
    }

    private static Object typed(Object value, Object kind, String field) {
        if (kind instanceof Shape) return table(value, (Shape) kind);
        String text = value instanceof String || value instanceof Long ? String.valueOf(value) : null;
        if (kind.equals("raw")) return value;
        if ((kind.equals("text") || kind.equals("blank")) && text != null) return field.matches("(?:obfs-)?password|token|seed") ? text : text.trim();
        if (kind.equals("number") && text != null && text.trim().matches("-?[0-9]{1,18}")) return Long.valueOf(text.trim());
        if (kind.equals("flag") || kind.equals("switch")) {
            Object known = value instanceof Boolean ? value : text == null ? null : word(text);
            if (known != null) return known;
        }
        if (kind.equals("texts") && (value instanceof String || value instanceof List)) {
            List<Object> items = new ArrayList<>();
            for (Object item : value instanceof String ? Arrays.asList(((String) value).split(",")) : (List<?>) value)
                if (item != null && !empty(typed(item, "text", field))) items.add(typed(item, "text", field));
            return items;
        }
        if ((kind.equals("map") || kind.equals("lists")) && value instanceof Map) {
            Map<String, Object> result = new LinkedHashMap<>();
            for (Map.Entry<?, ?> entry : ((Map<?, ?>) value).entrySet()) {
                Object item = entry.getValue();
                if (kind.equals("map") && item instanceof List && ((List<?>) item).size() == 1) item = ((List<?>) item).get(0);
                if (item != null) item = typed(item, kind.equals("map") ? "text" : "texts", field);
                if (!empty(item)) result.put((String) entry.getKey(), item);
            }
            return result;
        }
        throw bad("invalid_field");
    }

    /** Known options with their own types. Empty values equal the defaults of the core. */
    private static Map<String, Object> table(Object value, Shape shape) {
        if (!(value instanceof Map)) throw bad("invalid_field");
        Map<String, Object> result = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : ((Map<?, ?>) value).entrySet()) {
            String key = ((String) entry.getKey()).replace('_', '-');
            Object kind = shape.get(key);
            if (kind == null || entry.getValue() == null) continue;
            Object item = typed(entry.getValue(), kind, key);
            if (!empty(item) || kind.equals("switch") || kind.equals("blank")) result.put(key, item);
        }
        return result;
    }

    // ---- Checks of one node ----

    private static String key(Object text, String code, boolean url) {
        byte[] raw;
        try { raw = base64(String.valueOf(text)); }
        catch (IllegalArgumentException broken) { throw bad(code); }
        if (raw.length != 32) throw bad(code);
        return url ? Base64.getUrlEncoder().withoutPadding().encodeToString(raw) : Base64.getEncoder().encodeToString(raw);
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> nested(Map<String, Object> o, String key) {
        return o.get(key) == null ? new LinkedHashMap<>() : (Map<String, Object>) o.get(key);
    }

    private static void tls(Map<String, Object> o) {
        Map<String, Object> reality = nested(o, "reality-opts"), ech = nested(o, "ech-opts");
        if (empty(reality.get("public-key"))) o.remove("reality-opts");
        else {
            reality.put("public-key", key(reality.get("public-key"), "invalid_reality", true));
            if (!String.valueOf(reality.getOrDefault("short-id", "")).matches("(?:[0-9a-fA-F]{2}){0,8}")) throw bad("invalid_reality");
            o.put("tls", true);
            o.putIfAbsent("client-fingerprint", "chrome"); // REALITY needs the hello of a browser.
        }
        String pin = (String) o.get("fingerprint");
        if (pin != null && !pin.isEmpty()) {
            pin = pin.replaceAll("[:\\s-]", "").toLowerCase(Locale.ROOT);
            if (!pin.matches("[0-9a-f]{64}")) throw bad("invalid_pin");
            o.put("fingerprint", pin);
        }
        String browser = (String) o.get("client-fingerprint");
        if (browser != null) {
            browser = browser.toLowerCase(Locale.ROOT);
            // An unknown name would become the plain hello of Go, which filters recognize.
            if (browser.equals("none")) o.remove("client-fingerprint");
            else o.put("client-fingerprint", BROWSERS.contains(browser) ? browser : "chrome");
        }
        if (!Boolean.TRUE.equals(ech.get("enable"))) o.remove("ech-opts");
        else if (ech.containsKey("config")) {
            byte[] list;
            try { list = base64((String) ech.get("config")); }
            catch (IllegalArgumentException broken) { throw bad("invalid_ech"); }
            if (list.length == 0) throw bad("invalid_ech");
            ech.put("config", Base64.getEncoder().encodeToString(list));
        }
    }

    private static void check(Map<String, Object> o) {
        String kind = (String) o.get("type"), net = (String) o.getOrDefault("network", "tcp");
        switch (kind) {
            case "vless":
                String flow = String.valueOf(o.getOrDefault("flow", "")).toLowerCase(Locale.ROOT);
                if (flow.startsWith("xtls-rprx-vision")) o.put("flow", "xtls-rprx-vision");
                else if (flow.length() >= 16) throw bad("unsupported_flow");
                else o.remove("flow");
                if ("none".equals(o.get("encryption"))) o.remove("encryption");
                break;
            case "vmess":
                o.putIfAbsent("alterId", 0L);
                String cipher = String.valueOf(o.getOrDefault("cipher", "auto")).toLowerCase(Locale.ROOT);
                o.put("cipher", Arrays.asList("auto", "none", "zero", "aes-128-cfb", "aes-128-gcm", "chacha20-poly1305")
                    .contains(cipher) ? cipher : "auto");
                break;
            case "ss": shadowsocks(o); break;
            case "hysteria2":
                if ("none".equals(o.get("obfs"))) o.remove("obfs");
                if (!"gecko".equals(o.get("obfs"))) o.keySet().removeAll(Arrays.asList("obfs-min-packet-size", "obfs-max-packet-size"));
                Map<String, Object> realm = nested(o, "realm-opts");
                if (!Boolean.TRUE.equals(realm.get("enable"))) o.remove("realm-opts");
                else { // The server is found through another one, so no port of its own is known.
                    o.remove("ports");
                    if (!realm.containsKey("realm-id") || !String.valueOf(realm.get("server-url"))
                            .matches("https?://[^\\s/?#@]+(?:/[^\\s?#]*)?")) throw bad("invalid_field");
                    // The servers of the official client.
                    realm.putIfAbsent("stun-servers", Arrays.asList("stun.nextcloud.com:3478", "stun.sip.us:3478",
                        "global.stun.twilio.com:3478"));
                    tls(realm);
                }
                if (!o.containsKey("obfs")) o.remove("obfs-password");
                else if (!o.containsKey("obfs-password")) throw bad("invalid_credentials");
                if (o.containsKey("hop-interval"))
                    o.put("hop-interval", ((String) o.get("hop-interval")).toLowerCase(Locale.ROOT).replace("s", ""));
                if (o.containsKey("ports")) o.put("ports", ports((String) o.get("ports")));
                break;
            case "tuic":
                if (o.containsKey("ip")) { // The core dials this address and keeps the server as the name.
                    o.putIfAbsent("sni", o.get("server"));
                    o.put("server", o.remove("ip"));
                }
                if (o.containsKey("udp-over-stream")) o.putIfAbsent("udp-over-stream-version", 1L);
                else o.remove("udp-over-stream-version");
                break;
            case "wireguard": tunnel(o); break;
            default:
        }
        if (kind.equals("vless") || kind.equals("vmess") || kind.equals("trojan")) {
            List<String> known = Arrays.asList((kind.equals("trojan") ? "tcp ws grpc" : kind.equals("vmess") ? "tcp ws grpc http h2 mkcp"
                : "tcp ws grpc http h2 xhttp").split(" "));
            if (!known.contains(net)) throw bad("unsupported_transport");
            if (kind.equals("trojan") && net.equals("tcp")) o.remove("network");
            boolean reality = !empty(nested(o, "reality-opts").get("public-key"));
            if ((net.equals("ws") || net.equals("mkcp")) && reality)
                throw bad("unsupported_transport"); // The core would open plain TLS to the borrowed site.
            // The core offers this list as it is, and h2 cannot carry a WebSocket.
            if (net.equals("ws") && kind.equals("trojan")) o.remove("alpn");
            Map<String, Object> ws = nested(o, "ws-opts"), kcp = nested(o, "mkcp-opts");
            if (ws.containsKey("max-early-data") || ws.containsKey("v2ray-http-upgrade-fast-open")) ws.putIfAbsent("path", "/");
            if (kcp.containsKey("header")) {
                String header = ((String) kcp.get("header")).toLowerCase(Locale.ROOT);
                if (header.equals("wechat")) header = "wechat-video";
                if (header.equals("none") || header.equals("noop")) kcp.remove("header");
                else if (Arrays.asList("srtp", "utp", "wechat-video", "dtls", "wireguard").contains(header)) kcp.put("header", header);
                else throw bad("unsupported_transport"); // The core would send no header at all.
                if (kcp.isEmpty()) o.remove("mkcp-opts");
            }
            Map<String, Object> xhttp = nested(o, "xhttp-opts"), down = nested(xhttp, "download-settings");
            Object mode = xhttp.getOrDefault("mode", "auto");
            if (!Arrays.asList("auto", "packet-up", "stream-up").contains(mode) && !(mode.equals("stream-one") && down.isEmpty()))
                throw bad("unsupported_transport");
            if (!down.isEmpty()) {
                // Said to be absent, or the core uses the key, the pin or the name of the other server.
                Map<String, Object> absent = map("reality-opts", map("public-key", ""), "ech-opts", map("enable", false),
                    "fingerprint", "", "name-cert-verify", "");
                absent.entrySet().removeIf(entry -> !entry.getValue().equals(down.get(entry.getKey())));
                tls(down);
                for (Map.Entry<String, Object> entry : absent.entrySet()) {
                    Object above = o.get(entry.getKey());
                    if (above instanceof Map) above = ((Map<?, ?>) above).get(entry.getKey().equals("ech-opts") ? "enable" : "public-key");
                    if (empty(above)) down.remove(entry.getKey());
                    else down.put(entry.getKey(), entry.getValue());
                }
            }
        }
        tls(o);
        if (kind.equals("trojan")) o.remove("tls");
        if ((kind.equals("vless") || kind.equals("vmess")) && !Boolean.TRUE.equals(o.get("tls"))) {
            for (String field : "alpn skip-cert-verify fingerprint name-cert-verify client-fingerprint ech-opts".split(" ")) o.remove(field);
            if (!net.equals("grpc") && !net.equals("xhttp")) o.remove("servername"); // There it is also the HTTP authority.
        }
    }

    private static void shadowsocks(Map<String, Object> o) {
        String cipher = String.valueOf(o.get("cipher")).toLowerCase(Locale.ROOT), name = (String) o.get("plugin");
        o.put("cipher", CIPHERS.getOrDefault(cipher, cipher));
        if (!o.containsKey("password")) throw bad("invalid_credentials");
        if (name == null) return;
        if (!PLUGINS.containsKey(name)) throw bad("unsupported_plugin");
        Map<String, Object> opts = table(nested(o, "plugin-opts"), PLUGINS.get(name));
        if (name.equals("obfs")) opts.putIfAbsent("mode", "http or tls");
        else if (PLUGINS.get(name).containsKey("mux")) opts.putIfAbsent("mode", "websocket");
        else if (!opts.containsKey("host")) throw bad("invalid_plugin");
        Object mode = opts.get("mode");
        if (mode != null && !(name.equals("obfs") ? Arrays.asList("http", "tls") : Collections.singletonList("websocket")).contains(mode))
            throw bad("unsupported_plugin");
        tls(opts);
        o.put("plugin-opts", opts);
    }

    /** "443,5000-6000" from the spellings of other clients. */
    private static String ports(String value) {
        List<String> parts = new ArrayList<>();
        for (String item : value.trim().split("[,;/\\s]+")) {
            if (item.isEmpty()) continue;
            String[] bounds = item.split("[:-]", -1);
            if (bounds.length > 2 || !bounds[0].matches("[0-9]{1,5}") || !bounds[bounds.length - 1].matches("[0-9]{1,5}")
                    || Integer.parseInt(bounds[0]) < 1 || Integer.parseInt(bounds[bounds.length - 1]) > 65535
                    || Integer.parseInt(bounds[0]) > Integer.parseInt(bounds[bounds.length - 1])) throw bad("invalid_port");
            parts.add(String.join("-", bounds));
        }
        if (parts.isEmpty()) throw bad("invalid_port");
        return String.join(",", parts);
    }

    private static void tunnel(Map<String, Object> o) {
        for (String field : new String[]{"private-key", "public-key", "pre-shared-key"})
            if (o.containsKey(field)) o.put(field, key(o.get(field), "invalid_credentials", false));
        for (String field : new String[]{"ip", "ipv6"}) {
            if (!o.containsKey(field)) continue;
            String[] parts = ((String) o.get(field)).split("/", 2);
            String size = field.equals("ip") ? "32" : "128";
            if (field.equals("ip") != (parts[0].indexOf(':') < 0) || parts.length > 1 && !parts[1].matches("[0-9]{1,3}"))
                throw bad("invalid_address");
            if (!OpenNodes.literal(parts[0])) throw bad("invalid_address");
            o.put(field, parts.length < 2 || parts[1].equals(size) ? parts[0] : parts[0] + "/" + parts[1]);
        }
        if (!o.containsKey("ip") && !o.containsKey("ipv6")) throw bad("invalid_address");
        Object reserved = o.remove("reserved");
        if (reserved == null || reserved.equals("")) return;
        List<Object> bytes = new ArrayList<>();
        String text = String.valueOf(reserved);
        if (text.indexOf(',') >= 0) for (String item : text.split("[^0-9]+")) { if (!item.isEmpty()) bytes.add(Long.valueOf(item)); }
        else for (byte item : base64(text)) bytes.add((long) (item & 255));
        if (bytes.size() != 3 || bytes.stream().anyMatch(item -> (Long) item > 255)) throw bad("invalid_field");
        if (bytes.stream().anyMatch(item -> (Long) item > 0)) o.put("reserved", bytes);
    }

    private static OpenNodes.Node make(Map<String, Object> raw, String name) {
        String kind = (String) raw.get("type");
        raw.values().removeIf(value -> value == null || value.equals("")); // `false` is kept only for UDP
        Object udp = raw.get("udp");
        for (String field : new String[]{"fingerprint", "reality-opts", "mkcp-opts"}) // Never lose a setting silently.
            if (raw.containsKey(field) && !OpenNodes.FIELDS.get(kind).contains(field)) throw bad("unsupported_field");
        raw.keySet().retainAll(OpenNodes.FIELDS.get(kind));
        Map<String, Object> o = table(raw, OPTIONS);
        if (udp != null && !kind.equals("hysteria2") && !kind.equals("tuic")) o.put("udp", typed(udp, "flag", "udp"));
        else o.remove("udp"); // QUIC always carries it.
        if ("packet".equals(o.get("packet-encoding"))) o.put("packet-encoding", "packetaddr");
        if ("none".equals(o.get("packet-encoding"))) o.remove("packet-encoding");
        check(o);
        return OpenNodes.Node.build(o, name == null ? "" : name);
    }

    // ---- Parameters of a link ----

    private static void security(Map<String, Object> o, Map<String, String> q) {
        String kind = (String) o.get("type"), mode = low(q, "security");
        boolean xray = kind.equals("vless") || kind.equals("vmess");
        if (mode.equals("xtls") || mode.equals("true") || mode.equals("1")) mode = "tls";
        if (mode.equals("false") || mode.equals("0")) mode = "none";
        if (mode.isEmpty() && has(q, "pbk")) mode = "reality";
        if (!Arrays.asList("", "none", "tls", "reality").contains(mode) || mode.equals("none") && kind.equals("trojan"))
            throw bad("unsupported_security");
        o.put(xray ? "servername" : "sni", first(q, "sni", "peer", "serverName"));
        if (xray && (mode.isEmpty() || mode.equals("none"))) return;
        if (xray) o.put("tls", true);
        if (mode.equals("reality")) {
            if (!has(q, "pbk")) throw bad("invalid_reality");
            Map<String, Object> reality = new LinkedHashMap<>();
            for (Map.Entry<String, String> name : REALITY_NAMES.entrySet()) reality.put(name.getValue(), q.get(name.getKey()));
            o.put("reality-opts", reality);
        }
        // Without the hello of a browser the handshake of Go is easy to tell apart.
        if (xray || kind.equals("trojan") || kind.equals("anytls"))
            o.put("client-fingerprint", has(q, "fp") ? q.get("fp") : "0".equals(q.get("utls")) ? null : "chrome");
        o.put("alpn", q.get("alpn"));
        o.put("fingerprint", first(q, "pcs", "pinSHA256", "hpkp"));
        o.put("name-cert-verify", certificateName(q.get("vcn"), first(q, "sni", "peer", "serverName"), o.get("fingerprint")));
        for (String key : new String[]{"allowInsecure", "insecure", "allow_insecure", "skip-cert-verify"})
            if (on(q.get(key))) o.put("skip-cert-verify", true);
        o.put("ech-opts", ech(q.get("ech")));
    }

    /** The name to look for in the certificate when it is not the one sent. The core takes one. */
    private static String certificateName(Object text, Object given, Object pin) {
        List<Object> all = new ArrayList<>();
        for (String name : String.valueOf(empty(text) ? "" : text).split(",")) if (!name.trim().isEmpty()) all.add(name.trim());
        if (all.size() > 1 && empty(pin)) throw bad("unsupported_field");
        return all.size() == 1 && !all.get(0).equals(given) ? (String) all.get(0) : null;
    }

    /** A base64 list, or "[domain+]dns-server" to look it up. */
    private static Map<String, Object> ech(Object value) {
        if (empty(value)) return null;
        String text = String.valueOf(value);
        int remote = text.indexOf("://"), plus = remote < 0 ? -1 : text.lastIndexOf('+', remote);
        return remote < 0 ? map("enable", true, "config", text)
            : map("enable", true, "query-server-name", plus < 0 ? "" : text.substring(0, plus));
    }

    private static void transport(Map<String, Object> o, Map<String, String> q) {
        String net = has(q, "type") ? low(q, "type") : "tcp", host = q.get("host"), path = q.get("path");
        if (net.equals("raw") || net.equals("none")) net = "tcp";
        if (net.equals("splithttp")) net = "xhttp";
        if (net.equals("http")) net = "h2";
        if (net.equals("websocket")) net = "ws";
        if (net.equals("kcp")) net = "mkcp";
        if (net.equals("tcp") && low(q, "headerType").equals("http")) net = "http";
        Map<String, Object> opts = new LinkedHashMap<>();
        switch (net) {
            case "ws": case "httpupgrade":
                String early = has(q, "ed") && q.get("ed").matches("[0-9]{1,9}") ? q.get("ed") : "0", name = q.get("eh");
                Matcher size = EARLY.matcher(path == null ? "" : path);
                if (size.find()) { // Xray writes the size of the early data into the path.
                    if (early.equals("0")) early = size.group(1);
                    path = size.replaceAll("").replaceFirst("[?&]+$", "");
                    if (path.isEmpty()) path = "/";
                }
                // The default of Xray. VLESS and VMess of the core would send the address.
                if (!has(q, "host") && Boolean.TRUE.equals(o.get("tls"))) host = (String) o.get("servername");
                opts.put("path", path);
                opts.put("headers", map("Host", String.valueOf(o.get("server")).equals(host) && !has(q, "host") ? null : host));
                opts.put("v2ray-http-upgrade", net.equals("httpupgrade"));
                if (Long.parseLong(early) > 0) {
                    if (net.equals("httpupgrade")) opts.put("v2ray-http-upgrade-fast-open", true);
                    else {
                        opts.put("max-early-data", early);
                        opts.put("early-data-header-name", name == null ? "Sec-WebSocket-Protocol" : name);
                    }
                }
                net = "ws";
                break;
            case "grpc": // Xray: no name is a name, and "/a/b|c" holds two paths.
                String service = first(q, "serviceName", "path");
                if (service != null && service.startsWith("/")) service = service.split("\\|", 2)[0];
                opts.put("grpc-service-name", service == null ? "//Tun" : service);
                break;
            case "h2":
                opts.put("path", has(q, "path") ? path : "/");
                opts.put("host", host);
                break;
            case "http":
                opts.put("path", has(q, "path") ? path : "/");
                opts.put("headers", map("Host", host));
                opts.put("method", q.get("method"));
                break;
            case "xhttp":
                if (has(q, "extra")) {
                    try { opts = xhttp(OpenNodes.readObject(q.get("extra"))); }
                    catch (OpenNodes.Failure form) { opts = xhttp(OpenNodes.readObject(q.get("extra").replace('+', ' '))); }
                }
                for (String field : new String[]{"path", "host", "mode"}) if (has(q, field)) opts.put(field, q.get(field));
                Map<String, Object> down = nested(opts, "download-settings");
                // Not HTTP/3 because the upload side has it.
                if (!empty(o.get("alpn")) && Boolean.TRUE.equals(down.get("tls"))) down.putIfAbsent("alpn", "h2");
                break;
            case "mkcp":
                if (!o.get("type").equals("vmess")) throw bad("unsupported_transport"); // The core has it for no other protocol.
                opts = renamed(q, KCP);
                break;
            default:
        }
        o.put("network", net);
        if (!opts.isEmpty()) o.put(net + "-opts", opts);
    }

    /** Xray writes a range as a number, "a-b" or an object. */
    private static Map<String, Object> renamed(Map<?, ?> source, Map<String, String> names) {
        Map<String, Object> result = new LinkedHashMap<>();
        for (Map.Entry<String, String> name : names.entrySet()) {
            Object value = source.get(name.getKey());
            if (value instanceof Map && ((Map<?, ?>) value).containsKey("from"))
                value = ((Map<?, ?>) value).get("from") + "-" + ((Map<?, ?>) value).get("to");
            if (!empty(value)) result.put(name.getValue(), value);
        }
        return result;
    }

    private static Map<?, ?> part(Map<?, ?> source, String... keys) {
        for (String key : keys) if (source.get(key) instanceof Map) return (Map<?, ?>) source.get(key);
        return Collections.emptyMap();
    }

    private static Map<String, Object> xhttp(Map<?, ?> extra) {
        Map<String, Object> opts = renamed(extra, XHTTP);
        opts.put("reuse-settings", renamed(part(extra, "xmux"), XMUX));
        Map<?, ?> down = part(extra, "downloadSettings");
        if (down.isEmpty()) return opts;
        String mode = down.get("security") == null ? "none" : String.valueOf(down.get("security")).toLowerCase(Locale.ROOT);
        Map<?, ?> inner = part(down, "xhttpSettings", "splithttpSettings"), tls = part(down, mode + "Settings");
        Map<Object, Object> all = new LinkedHashMap<>(part(inner, "extra").isEmpty() ? inner : part(inner, "extra"));
        all.remove("downloadSettings");
        Object name = empty(tls.get("serverName")) ? down.get("address") : tls.get("serverName");
        Map<String, Object> result = xhttp(all);
        result.put("path", inner.get("path"));
        result.put("host", empty(inner.get("host")) ? name : inner.get("host"));
        result.putAll(renamed(down, names("address:server port:port")));
        // The core takes what is absent here from the side of the upload.
        result.put("tls", !mode.equals("none"));
        result.put("reality-opts", map("public-key", ""));
        result.put("ech-opts", map("enable", false));
        result.put("fingerprint", "");
        result.put("name-cert-verify", "");
        if (!mode.equals("none")) {
            result.put("client-fingerprint", "chrome");
            result.put("servername", name);
            result.put("skip-cert-verify", false);
            result.putAll(renamed(tls, names(
                "serverName:servername fingerprint:client-fingerprint alpn:alpn allowInsecure:skip-cert-verify"
                + " pinnedPeerCertSha256:fingerprint")));
            String other = certificateName(tls.get("verifyPeerCertByName"), name, result.get("fingerprint"));
            if (other != null) result.put("name-cert-verify", other);
            if (!empty(tls.get("echConfigList"))) result.put("ech-opts", ech(tls.get("echConfigList")));
        }
        if (mode.equals("reality")) result.put("reality-opts", map("public-key",
            key(empty(tls.get("publicKey")) ? tls.get("password") : tls.get("publicKey"), "invalid_reality", true),
            "short-id", tls.get("shortId")));
        opts.put("download-settings", result);
        return opts;
    }

    /** "realm://token@host/name": a server behind NAT, found through a meeting point. */
    private static void realm(Map<String, Object> o, String link, Object stun) {
        String scheme = link.substring(0, link.indexOf("://")), rest = link.substring(scheme.length() + 3);
        int at = rest.lastIndexOf('@'), slash = rest.indexOf('/', at + 1);
        String address = rest.substring(at + 1, slash < 0 ? rest.length() : slash);
        boolean open = scheme.endsWith("+http");
        endpoint(o, address, open ? "80" : "443");
        o.put("realm-opts", map("enable", true, "server-url", (open ? "http://" : "https://") + address, "token",
            unquote(rest.substring(0, Math.max(0, at))), "realm-id", slash < 0 ? "" : unquote(rest.substring(slash + 1)),
            "stun-servers", stun));
    }

    private static void endpoint(Map<String, Object> o, String text, String usual) {
        Matcher address = Pattern.compile("(\\[[^\\]]*\\]|[^:\\[\\]]*)(?::(.*))?").matcher(text.trim());
        if (!address.matches()) throw bad("invalid_server");
        o.put("server", address.group(1));
        o.put("port", address.group(2) == null || address.group(2).isEmpty() ? usual : address.group(2));
    }

    private static void plugin(Map<String, Object> o, String text) {
        String[] parts = text.split("(?<!\\\\);");
        String name = parts[0].equals("obfs-local") || parts[0].equals("simple-obfs") ? "obfs" : parts[0];
        Map<String, Object> opts = new LinkedHashMap<>();
        for (int i = 1; i < parts.length; i++) {
            int equal = parts[i].indexOf('=');
            if (!parts[i].isEmpty()) opts.put(equal < 0 ? parts[i] : parts[i].substring(0, equal),
                equal < 0 ? "true" : parts[i].substring(equal + 1).replaceAll("\\\\(.)", "$1"));
        }
        if (opts.containsKey("obfs")) opts.putIfAbsent("mode", opts.get("obfs"));
        if (opts.containsKey("obfs-host")) opts.putIfAbsent("host", opts.get("obfs-host"));
        // A number of connections. Zero turns multiplexing off.
        if (opts.containsKey("mux")) opts.put("mux", !Arrays.asList("0", "false").contains(opts.get("mux")));
        if (opts.get("certRaw") != null) { // The one certificate to trust.
            try {
                StringBuilder pin = new StringBuilder();
                for (byte b : MessageDigest.getInstance("SHA-256").digest(base64((String) opts.get("certRaw"))))
                    pin.append(String.format(Locale.ROOT, "%02x", b));
                opts.put("fingerprint", pin.toString());
            } catch (GeneralSecurityException impossible) { throw new AssertionError(impossible); }
        }
        o.put("plugin", name);
        o.put("plugin-opts", opts);
    }

    /** Xray's "finalmask". Cut packets and noise need nothing from the server, other masks need the same one there. */
    private static void masks(Map<String, Object> o, Map<String, Object> given) {
        boolean hysteria = o.get("type").equals("hysteria2");
        for (String side : new String[]{"tcp", "udp"}) {
            for (Object item : given.get(side) instanceof List ? (List<?>) given.get(side) : Collections.emptyList()) {
                Map<?, ?> mask = (Map<?, ?>) item, settings = part(mask, "settings");
                String kind = String.valueOf(mask.get("type"));
                if (kind.equals("salamander") && hysteria) {
                    Object size = renamed(settings, names("packetSize:size")).get("size");
                    String[] ends = String.valueOf(size == null ? "" : size).split("-", 2);
                    o.put("obfs", ends[0].isEmpty() ? kind : "gecko");
                    o.put("obfs-password", settings.get("password"));
                    o.put("obfs-min-packet-size", ends[0]);
                    o.put("obfs-max-packet-size", ends[ends.length - 1]);
                } else if (kind.equals("mkcp-legacy") && "mkcp".equals(o.get("network"))) { // Xray names the seed and the header here.
                    boolean header = !empty(settings.get("header"));
                    Map<String, Object> kcp = nested(o, "mkcp-opts");
                    kcp.put(header ? "header" : "seed", settings.get(header ? "header" : "value"));
                    o.put("mkcp-opts", kcp);
                } else if (kind.equals("realm") && hysteria && empty(settings.get("tlsConfig"))) {
                    if (empty(o.get("sni"))) o.put("sni", o.get("server"));
                    realm(o, String.valueOf(settings.get("url")), settings.get("stunServers"));
                } else if (kind.equals("udphop") && hysteria && empty(settings.get("remoteIPs"))) {
                    o.putAll(renamed(settings, names("remotePorts:ports interval:hop-interval")));
                } else if (!kind.equals("fragment") && !kind.equals("noise")) {
                    throw bad("unsupported_transport");
                }
            }
        }
    }

    private static void shadowsocksQuery(Map<String, Object> o, Map<String, String> q) {
        String net = low(q, "type"), mode = low(q, "security");
        if (has(q, "plugin")) plugin(o, q.get("plugin"));
        else if (has(q, "shadow-tls")) { // Shadowrocket keeps the outer server here.
            Map<String, Object> outer = OpenNodes.readObject(text(base64(q.get("shadow-tls"))));
            o.put("plugin", "shadow-tls");
            o.put("plugin-opts", map("host", outer.get("host"), "password", outer.get("password"), "version", outer.get("version")));
            if (!empty(outer.get("address"))) o.put("server", outer.get("address"));
            if (!empty(outer.get("port"))) o.put("port", String.valueOf(outer.get("port")));
        } else if (!Arrays.asList("", "tcp", "raw").contains(net) || !Arrays.asList("", "none").contains(mode)
                || low(q, "headerType").equals("http")) {
            // The WebSocket Shadowsocks of Xray is v2ray-plugin without multiplexing and early data.
            if (!Arrays.asList("ws", "httpupgrade").contains(net) || !Arrays.asList("", "none", "tls").contains(mode)
                    || has(q, "sni") && has(q, "host") && !q.get("sni").equals(q.get("host"))) throw bad("unsupported_transport");
            o.put("plugin", "v2ray-plugin");
            o.put("plugin-opts", map("mode", "websocket", "host", first(q, "host", "sni"),
                "path", EARLY.matcher(q.getOrDefault("path", "")).replaceAll("").replaceFirst("[?&]+$", ""), "mux", false,
                "tls", mode.equals("tls"), "v2ray-http-upgrade", net.equals("httpupgrade"),
                "skip-cert-verify", on(q.get("allowInsecure")) || on(q.get("insecure"))));
        }
        o.put("client-fingerprint", q.get("fp"));
    }

    // ---- Reading ----

    static OpenNodes.Node parse(String link) {
        try { return read(link); }
        catch (OpenNodes.Failure known) { throw known; }
        catch (RuntimeException broken) { throw bad("invalid_link"); }
    }

    private static OpenNodes.Node read(String link) {
        int mark = link.indexOf("://");
        if (mark <= 0 || link.length() > 65536) throw bad("invalid_link");
        String scheme = link.substring(0, mark).toLowerCase(Locale.ROOT);
        boolean meeting = scheme.matches("(?:hy2|hysteria2)\\+realm(?:\\+http)?");
        String kind = scheme.equals("hy2") || meeting ? "hysteria2" : scheme.equals("wg") ? "wireguard" : scheme;
        if (!OpenNodes.FIELDS.containsKey(kind)) throw bad("unsupported_type");
        String body = link.substring(mark + 3), name = "", query = "";
        if (body.indexOf('#') >= 0) {
            name = body.substring(body.indexOf('#') + 1);
            try { name = unquote(name); }
            catch (OpenNodes.Failure literal) { /* A label with a bare percent sign is still a label. */ }
            body = body.substring(0, body.indexOf('#'));
        }
        if (body.indexOf('?') >= 0) {
            query = body.substring(body.indexOf('?') + 1);
            body = body.substring(0, body.indexOf('?'));
        }
        Map<String, String> q = new LinkedHashMap<>();
        for (String pair : query.replace("&amp;", "&").split("&")) {
            if (pair.isEmpty()) continue;
            int equal = pair.indexOf('=');
            q.put(unquote(equal < 0 ? pair : pair.substring(0, equal)), equal < 0 ? "" : unquote(pair.substring(equal + 1)));
        }
        if (meeting) {
            Map<String, Object> o = map("type", kind, "password", q.remove("auth"));
            List<Object> stun = new ArrayList<>();
            for (String pair : query.split("&")) if (pair.startsWith("stun=")) stun.add(unquote(pair.substring(5)));
            realm(o, scheme + "://" + body, stun);
            return finish(o, q, name);
        }
        String user = "";
        int at = body.lastIndexOf('@');
        if (at < 0 && (kind.equals("vless") || kind.equals("vmess") || kind.equals("ss"))) {
            body = text(base64(unquote(body).replaceFirst("/$", "")));
            if (body.trim().startsWith("{")) return vmess(body, name);
            if (!kind.equals("ss")) shadowrocket(q);
            at = body.lastIndexOf('@');
            if (at >= 0) user = body.substring(0, at).replace("%", "%25"); // It has no escapes.
        } else if (at >= 0) {
            user = body.substring(0, at);
        }
        if (at < 0 && !kind.equals("hysteria2") && !kind.equals("wireguard")) throw bad("invalid_credentials");
        Map<String, Object> o = map("type", kind);
        endpoint(o, body.substring(at + 1).replaceFirst("/.*$", ""), kind.equals("wireguard") ? "51820"
            : Arrays.asList("hysteria2", "tuic", "anytls").contains(kind) ? "443" : "");
        String number = (String) o.get("port");
        if (kind.equals("hysteria2") && !number.matches("[0-9]+")) {
            o.put("ports", number);
            o.put("port", number.split("[,;:-]")[0]);
        }
        if (at >= 0) account(o, kind, user, q);
        return finish(o, q, name);
    }

    /** The part before "@". Passwords may hold a colon, so only the first one splits. */
    private static void account(Map<String, Object> o, String kind, String user, Map<String, String> q) {
        String plain = unquote(user);
        if (user.indexOf(':') < 0 && (kind.equals("ss") || kind.equals("tuic"))) {
            if (plain.indexOf(':') < 0) {
                try {
                    String packed = text(base64(plain));
                    if (packed.indexOf(':') >= 0 && packed.chars().allMatch(c -> c >= 32 && c != 127)) plain = packed;
                } catch (IllegalArgumentException token) { /* It is the account itself. */ }
            }
            user = plain.replace("%", "%25");
        }
        int colon = user.indexOf(':');
        String first = unquote(colon < 0 ? user : user.substring(0, colon)), second = colon < 0 ? "" : unquote(user.substring(colon + 1));
        if (kind.equals("ss")) {
            if (colon < 0) throw bad("invalid_credentials");
            o.put("cipher", first);
            o.put("password", second);
        } else if (kind.equals("tuic")) {
            o.put(colon < 0 ? "token" : "uuid", first);
            o.put("password", second);
        } else if (kind.equals("vless") || kind.equals("vmess")) { // Shadowrocket puts the cipher first.
            o.put("uuid", second.isEmpty() ? first : second);
            if (!second.isEmpty()) q.putIfAbsent("scy", first);
        } else {
            o.put(kind.equals("wireguard") ? "private-key" : "password", plain);
        }
    }

    /** Names of Shadowrocket and old Quantumult links. A name of the common form wins. */
    private static void shadowrocket(Map<String, String> q) {
        String host = q.getOrDefault("obfsParam", ""), net = low(q, "obfs");
        if (host.startsWith("{")) host = String.valueOf(OpenNodes.readObject(host).getOrDefault("Host", ""));
        if (!host.isEmpty()) q.putIfAbsent("host", host);
        if (net.equals("http")) q.putIfAbsent("headerType", "http");
        q.putIfAbsent("type", net.isEmpty() || net.equals("none") || net.equals("http") ? "tcp" : net);
        q.putIfAbsent("security", !on(q.get("tls")) ? "none" : has(q, "pbk") ? "reality" : "tls");
        if ("2".equals(q.get("xtls"))) q.putIfAbsent("flow", "xtls-rprx-vision");
    }

    private static OpenNodes.Node vmess(String text, String name) {
        Map<String, String> q = new LinkedHashMap<>();
        for (Map.Entry<String, Object> entry : OpenNodes.readObject(text).entrySet())
            if (entry.getValue() != null) q.put(entry.getKey(), String.valueOf(entry.getValue()));
        Map<String, Object> o = map("type", "vmess", "server", q.get("add"), "port", q.getOrDefault("port", "").trim(),
            "uuid", q.get("id"), "alterId", q.get("aid"), "cipher", q.get("scy"));
        q.put("headerType", q.get("type"));
        q.put("type", q.get("net"));
        q.put("security", q.get("tls"));
        if ("kcp".equals(q.get("type")) || "mkcp".equals(q.get("type"))) q.putIfAbsent("seed", q.get("path"));
        if ("0".equals(q.get("verify_cert")) || "false".equalsIgnoreCase(q.get("verify_cert"))) q.put("allowInsecure", "1");
        return finish(o, q, !name.isEmpty() ? name : first(q, "ps", "remarks"));
    }

    private static OpenNodes.Node finish(Map<String, Object> o, Map<String, String> q, String name) {
        String kind = (String) o.get("type");
        boolean stream = kind.equals("vless") || kind.equals("vmess") || kind.equals("trojan");
        if (kind.equals("vless")) {
            o.put("flow", q.get("flow"));
            o.put("encryption", q.get("encryption"));
        } else if (kind.equals("vmess")) {
            if (empty(o.get("cipher"))) o.put("cipher", first(q, "scy", "encryption"));
            if (empty(o.get("alterId"))) o.put("alterId", first(q, "aid", "alterId"));
        } else if (kind.equals("wireguard")) {
            Map<String, String> lower = new LinkedHashMap<>();
            for (Map.Entry<String, String> entry : q.entrySet()) lower.put(entry.getKey().toLowerCase(Locale.ROOT), entry.getValue());
            resolvers(o, lower.getOrDefault("dns", ""));
            addresses(o, lower.getOrDefault("address", "") + "," + lower.getOrDefault("ip", "") + "," + lower.getOrDefault("ipv6", ""));
            lower.keySet().retainAll(AMNEZIA.keySet());
            if (!lower.isEmpty()) o.put("amnezia-wg-option", lower);
        } else if (kind.equals("ss")) {
            shadowsocksQuery(o, q);
        }
        if (stream || !kind.equals("ss") && !kind.equals("wireguard")) security(o, q);
        if (stream) transport(o, q);
        if (q.getOrDefault("fm", "").trim().startsWith("{")) masks(o, OpenNodes.readObject(q.get("fm")));
        for (Map.Entry<String, String> entry : q.entrySet()) {
            String key = entry.getKey().toLowerCase(Locale.ROOT).replace('_', '-');
            key = NAMES.getOrDefault(key, key);
            if (COPIED.containsKey(key) && OpenNodes.FIELDS.get(kind).contains(key) && entry.getValue() != null
                    && !entry.getValue().isEmpty()) o.putIfAbsent(key, entry.getValue());
        }
        o.putIfAbsent("udp", true);
        if (kind.equals("vmess")) o.putIfAbsent("packet-encoding", "xudp");
        return make(o, name != null && !name.isEmpty() ? name : first(q, "remarks", "remark"));
    }

    /** The other entries of this line are search domains. The core asks these servers inside the tunnel. */
    private static void resolvers(Map<String, Object> o, String text) {
        List<Object> servers = new ArrayList<>();
        for (String item : text.split("[,\\s]+")) if (OpenNodes.literal(item)) servers.add(item);
        o.put("dns", servers);
        o.put("remote-dns-resolve", !servers.isEmpty());
    }

    private static void addresses(Map<String, Object> o, String text) {
        for (String address : text.split("[,\\s]+"))
            if (!address.isEmpty()) o.putIfAbsent(address.indexOf(':') < 0 ? "ip" : "ipv6", address);
    }

    /** One node for every peer with an address: the core gives an outbound one server. */
    static List<OpenNodes.Node> wireguard(String file) {
        try {
            Map<String, String> own = new HashMap<>(), section = own;
            List<Map<String, String>> peers = new ArrayList<>();
            for (String line : file.split("[\r\n]+")) {
                line = line.replaceFirst("^\\s*[#;].*$", "").trim();
                if (line.isEmpty()) continue;
                if (line.startsWith("[")) {
                    if (line.equalsIgnoreCase("[peer]")) peers.add(section = new HashMap<>());
                    else section = own;
                    continue;
                }
                int equal = line.indexOf('=');
                String key = line.substring(0, equal).trim().toLowerCase(Locale.ROOT), value = line.substring(equal + 1).trim();
                section.merge(key, value, (old, more) -> old + "," + more);
            }
            List<OpenNodes.Node> nodes = new ArrayList<>();
            for (Map<String, String> peer : peers) {
                Matcher endpoint = Pattern.compile("(\\[[^\\]]*\\]|[^:]*)(?::([0-9]+))?").matcher(peer.getOrDefault("endpoint", ""));
                if (!endpoint.matches() || endpoint.group(1).isEmpty()) continue;
                Map<String, Object> o = map("type", "wireguard", "udp", true, "server", endpoint.group(1),
                    "port", endpoint.group(2) == null ? "51820" : endpoint.group(2), "private-key", own.get("privatekey"),
                    "public-key", peer.get("publickey"), "pre-shared-key", peer.get("presharedkey"), "mtu", own.get("mtu"),
                    "allowed-ips", peer.get("allowedips"), "reserved", first(peer, "reserved"),
                    "persistent-keepalive", peer.getOrDefault("persistentkeepalive", "").replace("off", ""));
                if (o.get("reserved") == null) o.put("reserved", own.get("reserved"));
                addresses(o, own.getOrDefault("address", ""));
                resolvers(o, own.getOrDefault("dns", ""));
                Map<String, String> hidden = new HashMap<>(own);
                hidden.keySet().retainAll(AMNEZIA.keySet());
                o.put("amnezia-wg-option", hidden);
                nodes.add(make(o, ""));
            }
            if (nodes.isEmpty()) throw bad("invalid_server");
            return nodes;
        } catch (OpenNodes.Failure known) {
            throw known;
        } catch (RuntimeException broken) {
            throw bad("invalid_file");
        }
    }
}
