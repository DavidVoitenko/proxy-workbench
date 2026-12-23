// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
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
import java.util.function.Predicate;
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

        /** The phone itself has no way out, so another address would fail as well and the person has to know why. */
        static void passOn(Exception broken) {
            String code = broken instanceof Failure ? ((Failure) broken).code : "";
            if (code.equals("no_network") || code.equals("vpn_is_on")) throw (Failure) broken;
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
        accept("socks5", COMMON + " username password tls skip-cert-verify fingerprint name-cert-verify");
        accept("http", COMMON + " username password tls headers sni skip-cert-verify fingerprint name-cert-verify");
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
    /** Besides the near ones, no server in the internet has such an address. The core itself uses 198.18.0.0/15. */
    private static final String[] NOWHERE = {"0.0.0.0/8", "192.0.0.0/24", "198.18.0.0/15", "240.0.0.0/4", "::/127"};
    private static final Pattern HOME = Pattern.compile("\\.(?:localhost|localdomain|local|internal|lan|home|corp|home\\.arpa)$");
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

    static long port(Object value) {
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
            return hash(body.toString());
        }

        /** Part of a hash of the address of the server, the same for every account and every way to it. */
        String place() {
            Object server = options.get("server");
            if (kind().equals("tuic") && !String.valueOf(options.getOrDefault("ip", "")).isEmpty()) server = options.get("ip");
            return hash("server\0" + address(server)).substring(0, 16);
        }

        /** One spelling for each literal. The well-known NAT64 prefix leads to the IPv4 address in its last four bytes. */
        private static String address(Object server) {
            String name = host(server).replaceFirst("\\.$", "");
            if (name.indexOf(':') < 0) return name;
            try {
                java.net.InetAddress ip = java.net.InetAddress.getByName(name); // host() has required a literal IPv6 address
                byte[] bytes = ip.getAddress();
                if (bytes.length == 16 && Arrays.equals(Arrays.copyOf(bytes, 12), new byte[]{0, 100, -1, -101, 0, 0, 0, 0, 0, 0, 0, 0}))
                    ip = java.net.InetAddress.getByAddress(Arrays.copyOfRange(bytes, 12, 16));
                return ip.getHostAddress();
            } catch (java.net.UnknownHostException invalid) { throw new Failure("invalid_server"); }
        }

        private static String hash(String body) {
            try {
                byte[] hash = MessageDigest.getInstance("SHA-256").digest(body.getBytes(StandardCharsets.UTF_8));
                StringBuilder text = new StringBuilder(); // String.format() takes longer than all the rest of a server
                for (byte b : hash) text.append(Character.forDigit(b >> 4 & 15, 16)).append(Character.forDigit(b & 15, 16));
                return text.toString();
            } catch (GeneralSecurityException impossible) {
                throw new AssertionError(impossible);
            }
        }

        /**
         * The same server at an address instead of its name, as through() of proxy_workbench/unblock/whitelist_relay.py.
         * What the core would take from the name of the server is written out first.
         */
        Node at(String address) {
            String server = (String) options.get("server"), kind = kind(), field = kind.equals("vless") || kind.equals("vmess") ? "servername" : "sni";
            String network = String.valueOf(options.get("network")), name = null;
            for (String place : new String[]{"sni", "servername", field})
                if (options.get(place) instanceof String && !((String) options.get(place)).isEmpty()) name = (String) options.get(place);
            if (options.containsKey("ip") && kind.equals("tuic")) return this; // it dials that address already
            boolean secure = Boolean.TRUE.equals(options.get("tls")) || options.containsKey("reality-opts")
                || !Arrays.asList("vless", "vmess", "ss", "wireguard", "socks5", "http").contains(kind);
            Map<String, Object> next = new LinkedHashMap<>(options);
            next.put("server", address);
            next.remove("ip-version");
            String known = name == null ? server : name;
            if ((network.equals("ws") || network.equals("http")) && Arrays.asList("vless", "vmess", "trojan").contains(kind)) {
                Map<String, Object> transport = copy(options.get(network + "-opts")), headers = copy(transport.get("headers"));
                Object sent = null;
                for (Map.Entry<String, Object> header : headers.entrySet()) if (header.getKey().equalsIgnoreCase("host")) sent = header.getValue();
                if (sent == null || sent.equals("")) {
                    String host = kind.equals("trojan") ? known : server;
                    headers.put("Host", network.equals("ws") ? host : Collections.singletonList(host));
                    transport.put("headers", headers);
                    next.put(network + "-opts", transport);
                } else if (network.equals("ws") && !kind.equals("trojan") && name == null) known = (String) sent; // the core does the same
            }
            Map<String, Object> xhttp = copy(options.get("xhttp-opts")), down = copy(xhttp.get("download-settings"));
            if (server.equals(down.get("server"))) { // the other direction goes to the same place, so it needs no address of its own
                if (options.get("port").equals(down.getOrDefault("port", options.get("port")))) down.keySet().removeAll(Arrays.asList("server", "port"));
                else down.put("server", address);
                xhttp.put("download-settings", down);
                next.put("xhttp-opts", xhttp);
            }
            // gRPC and XHTTP put the same field into their requests, also without TLS.
            if (name == null && FIELDS.get(kind).contains(field) && (secure || network.equals("grpc") || network.equals("xhttp"))) next.put(field, known);
            return build(next, this.name);
        }

        private static Map<String, Object> copy(Object map) { return map instanceof Map ? new LinkedHashMap<>(Json.object(map)) : new LinkedHashMap<>(); }

        private Node rename(String other) { return new Node(other, options, key); }

        Map<String, Object> outbound() {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("name", name);
            result.putAll(options);
            return result;
        }

        String kind() { return (String) options.get("type"); }

        /** A proxy of a seller, and no server of a VPN. */
        boolean proxy() { return kind().equals("socks5") || kind().equals("http"); }

        /** Nothing hides from the network which sites are opened through it. */
        boolean open() { return proxy() && !Boolean.TRUE.equals(options.get("tls")); }

        /**
         * Whether a server from a public list may be used at all, the rules of _usable() in proxy_workbench/unblock/public_nodes.py:
         * the way to it is encrypted, or the provider and the neighbours in the same Wi-Fi would read along, and it stands in the
         * internet, or a list could point this phone at a device of the home network.
         */
        boolean closed() {
            // A Realm peer supplies UDP destinations after the list has been read. Checking the meeting URL alone
            // cannot keep its packets out of the home network. Only a personally added server may use it.
            if (kind().equals("hysteria2") && options.containsKey("realm-opts")) return false;
            if (kind().equals("tuic") && options.containsKey("ip") && !remote(options.get("ip"))) return false;
            Map<String, Object> down = copy(copy(options.get("xhttp-opts")).get("download-settings")); // answers may come from there
            return !bare(down) && remote(options.get("server")) && remote(down.getOrDefault("server", options.get("server")));
        }

        private boolean bare(Map<String, Object> down) {
            boolean secure = Boolean.TRUE.equals(options.get("tls"));
            String cipher = String.valueOf(options.get("cipher")).toLowerCase(Locale.ROOT);
            String inside = String.valueOf(options.getOrDefault("encryption", "none")).toLowerCase(Locale.ROOT);
            switch (kind()) {
                case "vless": return (!secure || !Boolean.TRUE.equals(down.getOrDefault("tls", true))) && (inside.isEmpty() || inside.equals("none"));
                case "vmess": return (!secure || !Boolean.TRUE.equals(down.getOrDefault("tls", true))) && ("none".equals(cipher) || "zero".equals(cipher));
                case "ss": return "none".equals(cipher) || "plain".equals(cipher) || "dummy".equals(cipher);
                default: return open();
            }
        }

        /** False for this phone, its network and other addresses outside the internet. A name without a dot is looked up at home. */
        private static boolean remote(Object server) {
            String name;
            try { name = address(server); }
            catch (Failure invalid) { return false; }
            if (literal(name)) return !TunnelRoutes.near(name, NOWHERE);
            return name.indexOf('.') > 0 && !HOME.matcher(name).find() && !name.matches("(?:0x[0-9a-f]+|\\d+)(?:\\.(?:0x[0-9a-f]+|\\d+)){0,3}");
        }

        /** The same proxy, read as another kind. */
        boolean twin(Node other) {
            for (String field : new String[]{"server", "port", "username", "password"})
                if (!java.util.Objects.equals(options.get(field), other.options.get(field))) return false;
            return proxy() && other.proxy() && !key.equals(other.key);
        }

        /** One that ProxyLines has read, as this kind. */
        private static Node of(ProxyLines.Row row, String kind, boolean second) {
            boolean secure = kind.equals("https"), lone = row.user != null && (row.word == null || row.word.isEmpty()) && !kind.equals("socks5");
            Map<String, Object> raw = OpenLinks.map("type", secure ? "http" : kind, "server", row.host, "port", (long) row.port);
            if (row.user != null) {
                raw.put("username", row.user);
                raw.put("password", row.word == null ? "" : row.word);
            }
            if (secure) raw.put("tls", true);
            // The core leaves a login without a password out, but sellers with one long key use exactly that.
            if (lone) raw.put("headers", Collections.singletonMap("Proxy-Authorization",
                "Basic " + java.util.Base64.getEncoder().encodeToString((row.user + ":").getBytes(StandardCharsets.UTF_8))));
            String place = (row.host.indexOf(':') < 0 ? row.host : "[" + row.host + "]") + ":" + row.port;
            return build(raw, (row.country == null ? "" : Flag.draw(row.country) + " ") + place + (second ? " HTTP" : ""));
        }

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
        /** Second readings: a line without a scheme is SOCKS5 or HTTP, and only the proxy knows. See settled(). */
        final List<Node> second;

        private Import(List<Node> nodes, int skipped, String subscription, Set<String> strangers) {
            this(nodes, skipped, subscription, strangers, Collections.emptyList());
        }

        private Import(List<Node> nodes, int skipped, String subscription, Set<String> strangers, List<Node> second) {
            this.second = second;
            this.nodes = nodes;
            this.skipped = skipped;
            this.subscription = subscription;
            this.strangers = strangers;
        }

        /**
         * The same nodes, taken from a list that anybody can publish. A proxy of a stranger is not taken: he and the network could
         * read along. A server without encryption or inside the home network is not taken either.
         */
        Import ofStrangers() {
            List<Node> closed = new ArrayList<>(nodes);
            closed.removeIf(node -> node.proxy() || !node.closed());
            require(!closed.isEmpty(), "nothing_recognized");
            Set<String> keys = new HashSet<>();
            for (Node node : closed) keys.add(node.key);
            return new Import(Collections.unmodifiableList(closed), skipped + nodes.size() - closed.size(), null, keys);
        }

        /** The nodes that have answered in a test of OpenNodes.EMPTY.add(this), each proxy once in whichever reading. */
        int alive(OpenNodes tested, Report report) {
            Set<String> alive = report.alive(tested);
            int count = 0;
            for (Node node : nodes) if (alive.contains(node.key) || second.stream().anyMatch(other -> other.twin(node) && alive.contains(other.key))) count++;
            return count;
        }

        /** After that test: each proxy as the kind that has answered. One that has not keeps both readings for a better day. */
        Import settled(OpenNodes tested, Report report) {
            if (second.isEmpty()) return this;
            Set<String> alive = report.alive(tested);
            List<Node> known = new ArrayList<>(), open = new ArrayList<>();
            for (Node node : nodes) {
                Node other = null;
                for (Node next : second) if (next.twin(node)) other = next;
                known.add(other != null && !alive.contains(node.key) && alive.contains(other.key) ? other : node);
                if (other != null && !alive.contains(node.key) && !alive.contains(other.key)) open.add(other);
            }
            return new Import(Collections.unmodifiableList(known), skipped, subscription, strangers, open);
        }
    }

    /** The address of a list when the text is nothing but one https URL. */
    static String subscription(String text) {
        if (text.length() > 4096) return null; // a whole list, and the next line would take hours for a hostile one
        String line = text.trim().replaceFirst("#\\S*$", ""); // the name that other clients show
        return line.length() <= 2048 && line.matches("https://[^\\s@#]+") && line.indexOf('/', 8) > 0 ? line : null;
    }

    static Import parse(String input) {
        require(input.length() <= MAX_BYTES, "too_large");
        String text = input.replace("\uFEFF", "").trim();
        require(!text.isEmpty(), "nothing_recognized");
        if (text.startsWith("{") && text.contains("\"" + FORMAT + "\"")) {
            Map<String, Object> document = Json.read(text);
            require(document.containsKey(FORMAT), "unsupported_format");
            return document(document);
        }
        if (text.toLowerCase(Locale.ROOT).contains("[interface]"))
            return unique(WireGuardFile.nodes(text), 0, null);
        if (!onlyLinks(text)) {
            Import proxies = proxies(text);
            if (proxies != null) return proxies;
        }
        require(!text.startsWith("{"), "unsupported_format");
        if (text.contains("://")) return lines(text);
        require(!Pattern.compile("(?m)^proxies:").matcher(text).find(), "unsupported_format");
        String decoded;
        try { decoded = OpenLinks.text(OpenLinks.base64(text.replaceAll("\\s+", ""))); }
        catch (IllegalArgumentException invalid) { throw new Failure("nothing_recognized"); }
        require(decoded.contains("://"), "nothing_recognized");
        return lines(decoded);
    }

    private static final Pattern LINK = Pattern.compile("(?i)\\s*(?:#|//|(?:vless|vmess|trojan|ssr?|hysteria2?|hy2|tuic|anytls|wireguard|wg)(?:\\+[a-z+]{1,12})?://)");

    /** A list of servers may have a million signs and needs no search for the letters of sellers. */
    private static boolean onlyLinks(String text) {
        for (String line : text.split("[\r\n]+")) if (!line.trim().isEmpty() && !LINK.matcher(line).lookingAt()) return false;
        return true;
    }

    /** Proxies of a seller, with links of servers beside them. Null when there is none. */
    private static Import proxies(String text) {
        ProxyLines.Found found;
        try { found = ProxyLines.read(text); }
        catch (StackOverflowError hostile) { return null; }
        if (found.rows.isEmpty() && found.skipped.isEmpty()) return null;
        List<Node> nodes = new ArrayList<>(), second = new ArrayList<>();
        int skipped = found.skipped.size();
        for (ProxyLines.Row row : found.rows) {
            nodes.add(Node.of(row, row.kind == null ? "socks5" : row.kind, false));
            // "https://" is a proxy behind TLS, or an HTTP proxy that opens HTTPS sites.
            if (row.kind == null || row.kind.equals("https")) second.add(Node.of(row, "http", true));
        }
        for (String line : found.rest.split("\n")) if (line.contains("://")) {
            try { nodes.add(OpenLinks.parse(line.trim())); }
            catch (Failure unsupported) { skipped++; }
        }
        // Nothing but one that cannot work here, and the person can do something about it.
        if (nodes.isEmpty()) throw new Failure((String) found.skipped.get(0)[1]);
        Import list = unique(nodes, skipped, null);
        return new Import(list.nodes, list.skipped, null, Collections.emptySet(), second);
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
                boolean stranger = ((List<?>) strangers).contains(position);
                require(!stranger || !node.proxy() && node.closed(), "unsupported_type"); // the same rule as ofStrangers()
                nodes.add(node);
                if (stranger) marked.add(node.key);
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
        true, false, false, Collections.emptyList(), "", Collections.emptySet());

    /** Servers of other people in this order, no more than a list may have. */
    static OpenNodes strangers(List<Node> nodes) {
        List<Node> closed = new ArrayList<>(nodes);
        closed.removeIf(node -> !node.closed());
        return closed.isEmpty() ? EMPTY : EMPTY.add(unique(closed, 0, null).ofStrangers());
    }

    final List<Node> nodes;
    private final Set<String> own; // keys of the nodes that a refreshed subscription must not remove
    final String subscription;     // https address of the other nodes, or null
    final Mode mode;               // without a server, the fastest node, one chosen node
    final String picked;           // key of the chosen node
    final boolean everything;      // false sends only blocked sites through the nodes
    final boolean hide;            // sites must never see the address of this phone, so nothing works without a node
    final boolean quic;            // false closes UDP 443
    final List<String> sites;      // more sites for the nodes
    final String outside;          // packages that never use this VPN
    final Set<String> strangers;   // keys of nodes from public lists, used only when the others do not answer

    private OpenNodes(List<Node> nodes, Set<String> own, String subscription, Mode mode, String picked, boolean everything,
                      boolean hide, boolean quic, List<String> sites, String outside, Set<String> strangers) {
        this.nodes = nodes;
        this.own = own;
        this.subscription = subscription;
        this.picked = mode == Mode.PICKED ? picked : null;
        this.everything = everything;
        this.hide = hide;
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
        all.addAll(links.second);
        Set<String> keys = new HashSet<>(own);
        for (Node node : links.nodes) keys.add(node.key);
        for (Node node : links.second) keys.add(node.key);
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
    OpenNodes remove(String key) { return only(node -> !node.key.equals(key)); }

    /** A proxy that carries the connection now shows which of its two readings is right. The other one goes. */
    OpenNodes settled(String key) {
        for (Node node : nodes) if (node.key.equals(key) && node.proxy()) return nodes.stream().anyMatch(node::twin) ? only(other -> !other.twin(node)) : this;
        return this;
    }

    /** With these nodes and no others. */
    OpenNodes only(Predicate<Node> wanted) {
        List<Node> rest = new ArrayList<>();
        Set<String> keys = new HashSet<>(own);
        for (Node node : nodes) {
            if (wanted.test(node)) rest.add(node);
            else keys.remove(node.key);
        }
        if (rest.isEmpty()) return withoutNodes();
        boolean kept = mode != Mode.PICKED || rest.stream().anyMatch(node -> node.key.equals(picked));
        return new OpenNodes(rest, keys, subscription, kept ? mode : Mode.AUTO, picked,
            everything, hide, quic, sites, outside, strangers);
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
        return new OpenNodes(merged, keys, address, next, picked, everything, hide, quic, sites, outside, marks);
    }

    OpenNodes choose(Mode next, String key) {
        return new OpenNodes(nodes, own, subscription, next, key, everything, hide, quic, sites, outside, strangers);
    }

    OpenNodes rules(boolean all, boolean allowQuic) {
        return new OpenNodes(nodes, own, subscription, mode, picked, all, all && hide, allowQuic, sites, outside, strangers);
    }

    /** The promise that no site sees the address of this phone. Then all of them go through a node, or nothing opens. */
    OpenNodes hide(boolean on) {
        Mode next = on && mode == Mode.ALONE && !nodes.isEmpty() ? Mode.AUTO : mode;
        return new OpenNodes(nodes, own, subscription, next, picked, on || everything, on, quic, sites, outside, strangers);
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
        return new OpenNodes(nodes, own, subscription, mode, picked, everything, hide, quic, clean, packages, strangers);
    }

    /**
     * Whether a session with this choice would show the person's address by going on with the next one. The key
     * is gone, or the person never wants to show the address. Only the choice to do without a server is a consent.
     */
    boolean exposed(OpenNodes next) {
        return mode != Mode.ALONE && next.mode == Mode.ALONE && (next.nodes.isEmpty() || hide || next.hide);
    }

    OpenNodes withoutNodes() {
        return new OpenNodes(Collections.emptyList(), Collections.emptySet(), null, Mode.ALONE, null, everything, hide,
            quic, sites, outside, Collections.emptySet());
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
        document.put("hide", hide);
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
        List<Object> entries = new ArrayList<>(), marked = new ArrayList<>();
        for (Node node : nodes) if (keys.contains(node.key)) {
            if (strangers.contains(node.key)) marked.add((long) entries.size()); // the next person is warned too
            entries.add(node.outbound());
        }
        require(!entries.isEmpty(), "no_nodes");
        Map<String, Object> document = new LinkedHashMap<>();
        document.put(FORMAT, 2L);
        document.put("nodes", entries);
        if (!marked.isEmpty()) document.put("public", marked);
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
        OpenNodes saved = new OpenNodes(Collections.unmodifiableList(nodes), own, (String) document.get("subscription"),
            Mode.valueOf((String) document.get("mode")), (String) document.get("picked"),
            // A file without "hide" comes from a test version, where nobody had chosen "only blocked sites".
            !document.containsKey("hide") || Json.flag(document, "everything"), Json.flag(document, "hide"),
            (Boolean) document.get("quic"), sites, (String) document.get("outside"),
            new HashSet<>(Json.strings(document, "strangers")));
        // An earlier version took servers of strangers that the network can read along.
        return saved.strangers.isEmpty() ? saved : saved.only(node -> !saved.strangers.contains(node.key) || node.closed());
    }

    // ---- Messages of the engine ----

    /** The framed request of engine/policy.go. A check always covers the whole list. */
    byte[] request(boolean check, List<String> resolvers) { return request(check, resolvers, null, "", false); }

    /**
     * `prefer` is the key of the node that worked last. It keeps the address that sites have already seen.
     * `country` has two letters or is empty. Approved sites of another country are then not contacted.
     * `silentDns` comes from the last report about the same network.
     */
    byte[] request(boolean check, List<String> resolvers, String prefer, String country, boolean silentDns) {
        return request(check, resolvers, prefer, country, silentDns, false, false);
    }

    /** `whole`: a server that answers in a check also has to carry more than the first kilobytes. That costs some traffic. */
    byte[] request(boolean check, List<String> resolvers, String prefer, String country, boolean silentDns, boolean whole, boolean slow) {
        return request(check, resolvers, prefer, country, silentDns, whole, slow, Collections.emptyMap());
    }

    /** `services`: of Services.question(), for a check that looks for servers with which they work. */
    byte[] request(boolean check, List<String> resolvers, String prefer, String country, boolean silentDns, boolean whole, boolean slow,
                   Map<String, Object> services) {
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
        request.put("Everything", everything && !check && mode != Mode.ALONE);
        request.put("BlockQUIC", !quic);
        request.put("Domains", sites);
        request.put("Resolvers", resolvers);
        if (silentDns) request.put("SilentDNS", true);
        request.put("Country", country);
        request.put("CellularOnly", false);
        if (whole) request.put("Whole", true);
        if (slow) request.put("Slow", true); // a check in this network a moment ago needed more time for every answer
        request.putAll(services);
        byte[] body = Json.text(request).getBytes(StandardCharsets.US_ASCII);
        return ByteBuffer.allocate(4 + body.length).putInt(body.length).put(body).array();
    }

    /** Positions and times. 0 did not answer, -1 was refused by the core, -2 stopped after the first kilobytes. */
    static final class Report {
        final int now;                                       // the node in use, or -1
        final int real;                                      // ms of a request that went the whole way, or 0
        final boolean cut;                                   // connections stop after the first kilobytes
        final String why;                                    // offline, allowed_only, keys, blocked, unclear or empty
        final Exit exit;                                     // what sites see through the node in use, or null so far
        final boolean silentDns;                             // the encrypted resolvers do not answer in this network
        final Map<Integer, Integer> delays;
        final Map<Integer, Integer> sites;                   // test sites of a session without a server
        final Map<Integer, Integer> forms;                   // how a test site opened: 0 without the bypass, else 1 to 3
        final Set<Integer> denied = new HashSet<>();         // the server answered and refused
        final Set<Integer> cuts = new HashSet<>();           // of a check: it answers and stops after the first kilobytes
        final boolean slow;                                  // of a check: this line needs more time
        final Set<Integer> passed = new HashSet<>();         // of a check with services: all of them work through it
        final Proof proof;                                   // a look at the certificates, or null. Told once
        final int stopped, raised;                           // connections without encryption: ended here, or sent to the encrypted page
        final int pages;                                     // of the stopped ones: a browser was opening them

        Report(String text) {
            Map<String, Object> document = Json.read(text);
            now = (int) Json.number(document, "now");
            real = document.get("real") == null ? 0 : (int) Json.number(document, "real");
            cut = Json.flag(document, "cut");
            proof = document.get("proof") == null ? null : new Proof(Json.object(document.get("proof")));
            List<?> plain = Json.list(document, "plain");
            stopped = plain.size() < 2 ? 0 : ((Long) plain.get(0)).intValue();
            raised = plain.size() < 2 ? 0 : ((Long) plain.get(1)).intValue();
            pages = plain.size() < 3 ? 0 : ((Long) plain.get(2)).intValue();
            silentDns = Json.flag(document, "silent");
            exit = document.get("exit") == null ? null : exit(Json.object(document.get("exit")));
            why = document.get("why") == null ? "" : Json.string(document, "why");
            delays = pairs(document, "rows");
            sites = pairs(document, "sites");
            forms = pairs(document, "forms");
            for (Object position : Json.list(document, "denied")) denied.add(((Long) position).intValue());
            for (Object position : Json.list(document, "cuts")) cuts.add(((Long) position).intValue());
            slow = Json.flag(document, "slow");
            for (Object position : Json.list(document, "passed")) passed.add(((Long) position).intValue());
        }

        private static Exit exit(Map<String, Object> seen) {
            String country = seen.get("country") == null ? "" : Json.string(seen, "country"), address = Json.string(seen, "ip");
            require(literal(address), "invalid_json");
            Boolean own = (Boolean) seen.get("own");
            return new Exit(Flag.country(country) ? country : null, address, own == null ? null : !own);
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

        /** Keys of the nodes that have answered in this test. */
        Set<String> alive(OpenNodes tested) {
            Set<String> keys = new HashSet<>();
            for (Map.Entry<Integer, Integer> row : delays.entrySet())
                if (row.getValue() > 0 && row.getKey() >= 0 && row.getKey() < tested.nodes.size()) keys.add(tested.nodes.get(row.getKey()).key);
            return keys;
        }
    }

    // ---- Subscription ----

    /** One download over https. The address itself is a secret and never appears in an error. */
    static Import fetch(String address, Updates.Source network) {
        require(subscription(address) != null, "invalid_link");
        ByteArrayOutputStream body = new ByteArrayOutputStream();
        try { network.download(subscription(address), MAX_BYTES, body); }
        catch (IOException unreachable) { throw new Failure("subscription_unreachable"); }
        return parse(OpenLinks.text(body.toByteArray()));
    }

    static String read(byte[] file) throws IOException {
        return OpenLinks.text(Pool.readBytes(new ByteArrayInputStream(file), MAX_BYTES));
    }
}
