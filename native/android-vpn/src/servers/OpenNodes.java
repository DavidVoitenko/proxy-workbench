// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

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
import org.proxyworkbench.vpn.check.Proof;
import org.proxyworkbench.vpn.search.Pairs;
import org.proxyworkbench.vpn.session.Exit;
import org.proxyworkbench.vpn.session.TunnelRoutes;
import org.proxyworkbench.vpn.session.VpnRequest;
import org.proxyworkbench.vpn.state.Json;
import org.proxyworkbench.vpn.update.Updates;

/**
 * Pool v2: Mihomo outbounds and the choices of the open mode. One immutable value.
 *
 * The transfer format is {"pwbpool":2,"nodes":[{"name":...,"type":...,...}]}, where each
 * entry is Node.outbound() of proxy_workbench/unblock/nodes/model.py. No Android classes here.
 */
public final class OpenNodes {
    public static final int MAX_NODES = 512, MAX_BYTES = 2 << 20;
    static final int MAX_SAVED = 3 << 20; // the engine accepts a request of 4 MiB
    private static final String FORMAT = "pwbpool";

    /** A closed code for the screen. Never carries links, keys or file text. */
    public static final class Failure extends IllegalArgumentException {
        public final String code;
        public Failure(String code) {
            super(code);
            this.code = code;
        }

        /** The phone itself has no way out, so another address would fail as well and the person has to know why. */
        public static void passOn(Exception broken) {
            String code = broken instanceof Failure ? ((Failure) broken).code : "";
            if (code.equals("no_network") || code.equals("vpn_is_on")) throw (Failure) broken;
        }
    }

    private static void require(boolean valid, String code) {
        if (!valid) throw new Failure(code);
    }

    // ---- Accepted fields. engine/policy.go has the same table and applies it again. ----

    private static final String DIALED = "type server port udp ip-version tfo mptcp", COMMON = DIALED + " smux";
    private static final String TLS =
        " tls sni servername alpn skip-cert-verify fingerprint name-cert-verify client-fingerprint reality-opts ech-opts shadow-tls-opts";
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
            + " idle-session-check-interval idle-session-timeout min-idle-session shadow-tls-opts disable-reuse");
        accept("openvpn", DIALED + " proto dev cipher data-ciphers data-ciphers-fallback auth comp-lzo ca cert key tls-auth key-direction"
            + " tls-crypt tls-crypt-v2 username password peer-info ping ping-restart tran-window handshake-timeout mtu"
            + " remote-dns-resolve dns");
        accept("trusttunnel", DIALED + " username password alpn sni skip-cert-verify fingerprint name-cert-verify ech-opts"
            + " client-fingerprint health-check quic congestion-controller cwnd bbr-profile max-connections min-streams max-streams");
        accept("shadowquic", DIALED + " username password sni alpn quic-versions udp-over-stream zero-rtt"
            + " keep-alive-interval congestion-controller up down cwnd bbr-profile max-datagram-frame-size max-open-streams"
            + " recv-window-conn recv-window disable-mtu-discovery");
        accept("sudoku", DIALED + " key aead-method padding-rate table-type enable-pure-downlink custom-table custom-tables"
            + " multiplex httpmask server-key udp-mode conns");
        accept("socks5", COMMON + " username password tls skip-cert-verify fingerprint name-cert-verify");
        accept("http", COMMON + " username password tls headers sni skip-cert-verify fingerprint name-cert-verify");
    }

    private static final Map<String, String> REQUIRED = new HashMap<>();
    static {
        for (String line : new String[]{"vless uuid", "vmess uuid", "trojan password", "ss cipher password",
                "wireguard private-key public-key", "anytls password", "openvpn ca", "trusttunnel username password",
                "shadowquic username password", "sudoku key"})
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

    public static boolean literal(String text) { return IPV4.matcher(text).matches() || text.indexOf(':') >= 0 && ipv6(text); }

    public static String host(Object value) {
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

    /** The names as a person writes them: host() keeps "xn--…" for the network, and nobody can read that. */
    public static List<String> spoken(List<String> sites) {
        List<String> names = new ArrayList<>();
        for (String site : sites) names.add(IDN.toUnicode(site, IDN.ALLOW_UNASSIGNED));
        return names;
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

    /** JSON data only and bounded. Nested keys must be canonical outside HTTP header maps, and file paths never reach the core. */
    private static Object plain(Object value, int depth, boolean freeKeys) {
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
            for (Object item : (List<?>) value) copy.add(plain(item, depth + 1, freeKeys));
            require(copy.size() <= 64, "invalid_field");
            return copy;
        }
        require(value instanceof Map && ((Map<?, ?>) value).size() <= 64, "invalid_field");
        Map<String, Object> copy = new LinkedHashMap<>();
        for (Map.Entry<?, ?> entry : ((Map<?, ?>) value).entrySet()) {
            String name = (String) entry.getKey();
            require(readable(name), "invalid_field");
            if (!freeKeys) {
                String norm = name.toLowerCase(Locale.ROOT).replace('_', '-');
                require(name.equals(norm) && !norm.equals("certificate") && !norm.equals("private-key") && !norm.equals("shadow-tls-opts"), "invalid_field");
            }
            copy.put(name, plain(entry.getValue(), depth + 1, "headers".equals(name)));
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
    public static final class Node {
        public final String name, key;
        public final Map<String, Object> options;
        private final boolean shared;
        private Boolean closed; // null before the first question. Two threads at once would find the same answer

        private Node(String name, Map<String, Object> options, String key) {
            this(name, options, key, false);
        }

        private Node(String name, Map<String, Object> options, String key, boolean shared) {
            this.name = name;
            this.options = options;
            this.key = key;
            this.shared = shared;
        }

        public static Node build(Map<String, ?> raw, String name) {
            Object kind = raw.get("type");
            require(kind instanceof String && FIELDS.containsKey(kind), "unsupported_type");
            Map<String, Object> options = new LinkedHashMap<>();
            for (Map.Entry<String, ?> entry : raw.entrySet()) {
                if (entry.getValue() == null || entry.getKey().equals("name")) continue;
                if (entry.getKey().equals(Pairs.BEFORE)) { // the server in front of this one, which has none itself
                    Node first = build(Json.object(entry.getValue()), "");
                    require(!first.options.containsKey(Pairs.BEFORE), "invalid_field");
                    options.put(Pairs.BEFORE, first.options);
                    continue;
                }
                require(FIELDS.get(kind).contains(entry.getKey()), "unsupported_field");
                options.put(entry.getKey(), plain(entry.getValue(), 0, "headers".equals(entry.getKey())));
            }
            options.put("server", host(options.get("server")));
            options.put("port", port(options.get("port")));
            if (options.containsKey("disable-reuse")) require(options.get("disable-reuse") instanceof Boolean, "invalid_field");
            if (options.containsKey("shadow-tls-opts")) ShadowTls.check(options);
            Object xhttp = options.get("xhttp-opts");
            if (xhttp instanceof Map) {
                Object downObj = ((Map<?, ?>) xhttp).get("download-settings");
                if (downObj instanceof Map) {
                    @SuppressWarnings("unchecked")
                    Map<String, Object> down = (Map<String, Object>) downObj;
                    if (down.containsKey("server") && down.get("server") != null) {
                        Object dlServer = down.get("server");
                        try { down.put("server", host(dlServer)); }
                        catch (Failure invalid) {
                            require(dlServer instanceof String && ((String) dlServer).matches("\\[?[0-9A-Fa-f:.]{1,64}\\]?"), "invalid_server");
                        }
                    }
                }
            }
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
        public String place() {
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
         * The same server at an address instead of its name, as through() of proxy_workbench/unblock/ways/whitelist_relay.py.
         * What the core would take from the name of the server is written out first.
         */
        public Node at(String address) {
            String server = (String) options.get("server"), kind = kind(), field = kind.equals("vless") || kind.equals("vmess") ? "servername" : "sni";
            String network = String.valueOf(options.get("network")), name = null;
            for (String place : new String[]{"sni", "servername", field})
                if (options.get(place) instanceof String && !((String) options.get(place)).isEmpty()) name = (String) options.get(place);
            if (options.containsKey("ip") && kind.equals("tuic")) return this; // it dials that address already
            if (kind.equals("sudoku")) return this; // its disguise takes the name of the site from this one
            boolean secure = Boolean.TRUE.equals(options.get("tls")) || options.containsKey("reality-opts")
                || !Arrays.asList("vless", "vmess", "ss", "wireguard", "socks5", "http", "openvpn").contains(kind);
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
            return build(next, this.name).shared(shared);
        }

        private static Map<String, Object> copy(Object map) { return map instanceof Map ? new LinkedHashMap<>(Json.object(map)) : new LinkedHashMap<>(); }

        private Node rename(String other) { return new Node(other, options, key, shared); }

        private Node shared(boolean value) {
            return value == shared ? this : new Node(name, options, key, value);
        }

        public Map<String, Object> outbound() {
            Map<String, Object> result = new LinkedHashMap<>();
            result.put("name", name);
            result.putAll(options);
            return result;
        }

        public String kind() { return (String) options.get("type"); }

        /** A proxy of a seller, and no server of a VPN. Behind another server nobody on the way can read along. */
        public boolean proxy() { return !options.containsKey(Pairs.BEFORE) && (kind().equals("socks5") || kind().equals("http")); }

        /** Nothing hides from the network which sites are opened through it. */
        public boolean open() { return proxy() && !Boolean.TRUE.equals(options.get("tls")); }

        /** What is the same in both readings of a proxy. */
        public List<Object> account() { return Arrays.asList(options.get("server"), options.get("port"), options.get("username"), options.get("password")); }
        /**
         * Whether a server from a public list may be used at all, the rules of _usable() in proxy_workbench/unblock/nodes/public_nodes.py:
         * the way to it is encrypted, or the provider and the neighbours in the same Wi-Fi would read along, and it stands in the
         * internet, or a list could point this phone at a device of the home network.
         */
        public boolean closed() {
            // A search asks it a dozen times of every server, and the answer takes as long as reading the server from its link.
            Boolean known = closed;
            if (known == null) closed = known = judged();
            return known;
        }

        private boolean judged() {
            // A Realm peer supplies UDP destinations after the list has been read. Checking the meeting URL alone
            // cannot keep its packets out of the home network. Only a personally added server may use it.
            if (kind().equals("hysteria2") && options.containsKey("realm-opts")) return false;
            if (kind().equals("openvpn")) return false; // it holds the key of a person and comes from a file, never from a list
            if (kind().equals("tuic") && options.containsKey("ip") && !remote(options.get("ip"))) return false;
            Map<String, Object> down = copy(copy(options.get("xhttp-opts")).get("download-settings")); // answers may come from there
            return !bare(down) && remote(options.get("server")) && remote(down.getOrDefault("server", options.get("server")));
        }

        private boolean bare(Map<String, Object> down) {
            if (options.containsKey("shadow-tls-opts")) return !ShadowTls.protectedInside(options, true)
                || kind().equals("vmess") && !Long.valueOf(0).equals(options.getOrDefault("alterId", 0L));
            boolean secure = Boolean.TRUE.equals(options.get("tls"));
            String cipher = String.valueOf(options.get("cipher")).toLowerCase(Locale.ROOT);
            String inside = String.valueOf(options.getOrDefault("encryption", "none")).toLowerCase(Locale.ROOT);
            switch (kind()) {
                case "vless": return (!secure || !Boolean.TRUE.equals(down.getOrDefault("tls", true))) && (inside.isEmpty() || inside.equals("none"));
                case "vmess": return (!secure || !Boolean.TRUE.equals(down.getOrDefault("tls", true))) && ("none".equals(cipher) || "zero".equals(cipher));
                case "sudoku": return "none".equals(options.get("aead-method"));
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
        boolean twin(Node other) { return proxy() && other.proxy() && !key.equals(other.key) && account().equals(other.account()); }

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
        public boolean unverified() {
            if (options.get(Pairs.BEFORE) instanceof Map) {
                Map<String, Object> first = Json.object(options.get(Pairs.BEFORE));
                return first.containsKey("shadow-tls-opts") && !ShadowTls.protectedInside(first, !shared);
            }
            if (options.containsKey("shadow-tls-opts")) return !ShadowTls.protectedInside(options, !shared);
            if (kind().equals("openvpn")) return OvpnFile.anybody(this);
            return Boolean.TRUE.equals(options.get("skip-cert-verify")) && options.get("fingerprint") == null;
        }

        private static final Map<String, String> SPOKEN = new HashMap<>();
        static {
            for (String name : new String[]{"OpenVPN", "TrustTunnel", "ShadowQUIC", "Sudoku"}) SPOKEN.put(name.toLowerCase(Locale.ROOT), name);
        }

        /** Safe for the screen: protocol, protection and address. */
        public String detail() {
            String shape = kind().equals("ss") ? "Shadowsocks" : kind().equals("wireguard")
                ? (options.containsKey("amnezia-wg-option") ? "AmneziaWG" : "WireGuard")
                : SPOKEN.getOrDefault(kind(), kind().toUpperCase(Locale.ROOT));
            String security = options.containsKey("shadow-tls-opts") ? " · ShadowTLS"
                : options.containsKey("reality-opts") ? " · Reality"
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

    public static final class Import {
        public final List<Node> nodes;
        public final int skipped;
        private int over;           // good ones past MAX_NODES, which are not in `nodes`
        public final String subscription;
        public final Set<String> strangers; // keys of nodes from public lists
        /** Second readings: a line without a scheme is SOCKS5 or HTTP, and only the proxy knows. See settled(). */
        final List<Node> second;

        private Import(List<Node> nodes, int skipped, String subscription, Set<String> strangers) {
            this(nodes, skipped, subscription, strangers, Collections.emptyList());
        }

        private Import(List<Node> nodes, int skipped, String subscription, Set<String> strangers, List<Node> second) {
            this.second = second;
            this.nodes = marked(nodes, strangers);
            this.skipped = skipped;
            this.subscription = subscription;
            this.strangers = strangers;
        }

        private Import past(int over) {
            this.over = over;
            return this;
        }

        public int over() { return over; }

        /**
         * The same nodes, taken from a list that anybody can publish. A proxy of a stranger is not taken: he and the network could
         * read along. A server without encryption or inside the home network is not taken either.
         */
        public Import ofStrangers() {
            List<Node> closed = new ArrayList<>(nodes);
            closed.removeIf(node -> node.proxy() || !node.closed());
            require(!closed.isEmpty(), "nothing_recognized");
            Set<String> keys = new HashSet<>();
            for (Node node : closed) keys.add(node.key);
            return new Import(Collections.unmodifiableList(closed), skipped + nodes.size() - closed.size(), null, keys);
        }

        /**
         * What to test next, no more at once than a list may have: both readings together, or the second one after the first
         * and only where that was silent. Null when nothing is left.
         */
        public OpenNodes untested(Set<String> tested, Set<String> alive) {
            List<Node> rest = new ArrayList<>();
            for (Node node : nodes) if (!tested.contains(node.key)) rest.add(node);
            if (rest.isEmpty() || rest.size() + second.size() <= MAX_NODES) for (Node node : second)
                if (!tested.contains(node.key) && nodes.stream().noneMatch(first -> alive.contains(first.key) && first.twin(node))) rest.add(node);
            return rest.isEmpty() ? null : EMPTY.add(new Import(rest, 0, null, strangers)).choose(Mode.AUTO, null);
        }

        /** The nodes that have answered, each proxy once in whichever reading. */
        public int alive(Set<String> alive) { return settled(alive).of(alive).size(); }

        private List<Node> of(Set<String> keys) {
            List<Node> result = new ArrayList<>(nodes);
            result.removeIf(node -> !keys.contains(node.key));
            return result;
        }

        /** After a test: each proxy as the kind that has answered. One that has not keeps both readings for a better day. */
        public Import settled(Set<String> alive) {
            if (second.isEmpty()) return this;
            List<Node> known = new ArrayList<>(), open = new ArrayList<>();
            for (Node node : nodes) {
                Node other = null;
                for (Node next : second) if (next.twin(node)) other = next;
                known.add(other != null && !alive.contains(node.key) && alive.contains(other.key) ? other : node);
                if (other != null && !alive.contains(node.key) && !alive.contains(other.key)) open.add(other);
            }
            return new Import(Collections.unmodifiableList(known), skipped, subscription, strangers, open).past(over);
        }

        /** After a test: those that have answered, and no others. */
        public Import only(Set<String> alive) {
            List<Node> works = settled(alive).of(alive);
            return new Import(Collections.unmodifiableList(works), skipped, null, strangers);
        }
    }

    /** The address of a list when the text is nothing but one https URL. */
    public static String subscription(String text) {
        if (text.length() > 4096) return null; // a whole list, and the next line would take hours for a hostile one
        for (int i = 0; i < text.length(); ) {
            int c = text.codePointAt(i);
            int type = Character.getType(c);
            if ((c < 0x20 && c != '\n' && c != '\r' && c != '\t') || c == 0x7F
                    || (type == Character.CONTROL && c != '\n' && c != '\r' && c != '\t')
                    || type == Character.FORMAT || type == Character.SURROGATE || type == Character.PRIVATE_USE) return null;
            i += Character.charCount(c);
        }
        String line = text.trim().replaceFirst("#\\S*$", ""); // the name that other clients show
        if (line.length() > 2048 || !line.matches("https://[^\\s@#]+") || line.indexOf('/', 8) <= 0) return null;
        int end = line.indexOf('/', 8), query = line.indexOf('?', 8);
        if (query >= 0 && query < end) end = query;
        String authority = line.substring(8, end), name;
        if (authority.startsWith("[")) {
            int close = authority.indexOf(']');
            if (close < 0) return null;
            name = authority.substring(1, close);
            String rest = authority.substring(close + 1);
            if (!rest.isEmpty()) {
                if (!rest.startsWith(":")) return null;
                try { port(rest.substring(1)); }
                catch (Failure invalid) { return null; }
            }
        } else {
            int colon = authority.lastIndexOf(':');
            if (colon >= 0) {
                try { port(authority.substring(colon + 1)); }
                catch (Failure invalid) { return null; }
                name = authority.substring(0, colon);
            } else {
                name = authority;
            }
        }
        try { host(name); }
        catch (Failure invalid) { return null; }
        return line;
    }

    /** Servers of this phone for another list of it. Only this also takes pairs. */
    public static Import own(List<Node> nodes) { return unique(nodes, 0, null); }

    public static Import parse(String input) {
        require(input.length() <= MAX_BYTES, "too_large");
        String text = input.replace("\uFEFF", "").trim();
        require(!text.isEmpty(), "nothing_recognized");
        if (text.startsWith("{") && text.contains("\"" + FORMAT + "\"")) {
            Map<String, Object> document = Json.read(text);
            require(document.containsKey(FORMAT), "unsupported_format");
            return document(document);
        }
        if (OvpnFile.looks(text)) return own(OvpnFile.read(text).nodes("", ""));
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

    private static final Pattern LINK = Pattern.compile("(?i)\\s*(?:#|//|(?:vless|vmess|trojan|ssr?|hysteria2?|hy2|tuic|anytls|wireguard|wg|tt)(?:\\+[a-z+]{1,12})?://)");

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
            try { nodes.addAll(OpenLinks.all(line.trim())); }
            catch (Failure unsupported) { skipped++; }
        }
        // Nothing but one that cannot work here, and the person can do something about it.
        if (nodes.isEmpty()) throw new Failure((String) found.skipped.get(0)[1]);
        Import list = unique(nodes, skipped, null);
        if (list.over > 0) {
            Set<List<Object>> kept = new HashSet<>();
            for (Node node : list.nodes) kept.add(node.account());
            second.removeIf(node -> !kept.contains(node.account()));
        }
        return new Import(list.nodes, list.skipped, null, Collections.emptySet(), second).past(list.over);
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
                require(!Pairs.pair(node), "unsupported_type"); // two servers in a row are found and proven here, or they are none
                boolean stranger = ((List<?>) strangers).contains(position);
                require(!stranger || !node.proxy() && node.closed(), "unsupported_type"); // the same rule as ofStrangers()
                nodes.add(node);
                if (stranger) marked.add(node.key);
            } catch (Failure unsupported) {
                skipped++;
            }
        }
        Import list = unique(nodes, skipped, (String) address);
        return new Import(list.nodes, list.skipped, list.subscription, marked).past(list.over);
    }

    private static Import lines(String text) {
        List<Node> nodes = new ArrayList<>();
        int skipped = 0;
        for (String line : text.split("[\r\n]+")) {
            line = line.replace("\uFEFF", "").trim();
            if (line.isEmpty() || line.startsWith("#") || line.startsWith("//")) continue;
            try { nodes.addAll(OpenLinks.all(line)); }
            catch (Failure unsupported) { skipped++; }
        }
        return unique(nodes, skipped, null);
    }

    private static Import unique(List<Node> nodes, int skipped, String subscription) {
        List<Node> result = new ArrayList<>();
        Set<String> keys = new HashSet<>(), names = new HashSet<>();
        int over = 0;
        for (Node node : nodes) {
            if (!keys.add(node.key)) continue;
            if (result.size() == MAX_NODES) {
                over++;
                continue;
            }
            String name = node.name;
            for (int number = 2; !names.add(name); number++) name = node.name + " (" + number + ")";
            result.add(name.equals(node.name) ? node : node.rename(name));
        }
        require(!result.isEmpty(), "nothing_recognized");
        return new Import(Collections.unmodifiableList(result), skipped, subscription, Collections.emptySet()).past(over);
    }

    // ---- The saved choice ----

    /** SERVICE is neither a server of the person nor of the lists, see `service`. */
    public enum Mode { ALONE, AUTO, PICKED, SERVICE }

    public static final OpenNodes EMPTY = new OpenNodes(Collections.emptyList(), Collections.emptySet(), null, Mode.ALONE, null,
        true, false, false, Collections.emptyList(), Collections.emptyList(), false, "", "", false, Collections.emptySet(), null);

    /** Servers of other people in this order, no more than a list may have. */
    public static OpenNodes strangers(List<Node> nodes) {
        List<Node> closed = new ArrayList<>(nodes);
        closed.removeIf(node -> !node.closed());
        return closed.isEmpty() ? EMPTY : EMPTY.add(unique(closed, 0, null).ofStrangers());
    }

    /** Any servers in this order, also proxies of the person. */
    public static OpenNodes of(List<Node> nodes) { return nodes.isEmpty() ? EMPTY : EMPTY.add(unique(nodes, 0, null)); }

    // A public VMess account cannot prove identity. Keep its origin out of the outbound and its key.
    private static List<Node> marked(List<Node> nodes, Set<String> strangers) {
        if (strangers.isEmpty()) return nodes;
        List<Node> changed = null;
        for (int i = 0; i < nodes.size(); i++) {
            Node node = nodes.get(i);
            if (!strangers.contains(node.key)) continue;
            boolean shared = true;
            if (Pairs.pair(node)) {
                Map<String, Object> first = Json.object(node.options.get(Pairs.BEFORE));
                if (!"vmess".equals(first.get("type")) || !first.containsKey("shadow-tls-opts")) continue;
                // Like Double.Open, check the first hop even when the exit belongs to a stranger.
                String key = Node.identity(first);
                shared = strangers.contains(key) || nodes.stream().noneMatch(other -> other.key.equals(key));
            } else if (!node.kind().equals("vmess") || !node.options.containsKey("shadow-tls-opts")) continue;
            if (node.shared == shared) continue;
            if (changed == null) changed = new ArrayList<>(nodes);
            changed.set(i, node.shared(shared));
        }
        return changed == null ? nodes : Collections.unmodifiableList(changed);
    }

    public final List<Node> nodes;
    private final Set<String> own; // keys of the nodes that a refreshed subscription must not remove
    public final String subscription;     // https address of the other nodes, or null
    public final Mode mode;               // without a server, the fastest node, one chosen node
    public final String picked;           // key of the chosen node
    public final boolean everything;      // false sends only blocked sites through the nodes
    public final boolean hide;            // sites must never see the address of this phone, so nothing works without a node
    public final boolean quic;            // false closes UDP 443
    public final List<String> sites;      // more sites for the nodes
    public final List<String> direct;     // sites that never use a node and see the address of this phone. Waits while `hide` is on
    public final boolean ads;             // names of ads and trackers are refused
    public final String outside, inside;  // each choice remembers its own list of packages
    public final boolean only;            // use the allow list instead of the exceptions
    public final Set<String> strangers;   // keys of nodes from public lists, used only when the others do not answer
    /** The Tor network or WARP while the mode is SERVICE, else null. It is in no list and is never shared. */
    public final Node service;

    private OpenNodes(List<Node> nodes, Set<String> own, String subscription, Mode mode, String picked, boolean everything,
                      boolean hide, boolean quic, List<String> sites, List<String> direct, boolean ads, String outside,
                      String inside, boolean only, Set<String> strangers, Node service) {
        this.nodes = marked(nodes, strangers);
        this.own = own;
        this.subscription = subscription;
        this.picked = mode == Mode.PICKED ? picked : null;
        this.everything = everything;
        this.hide = hide;
        this.quic = quic;
        this.sites = Collections.unmodifiableList(new ArrayList<>(sites));
        this.direct = Collections.unmodifiableList(new ArrayList<>(direct));
        this.ads = ads;
        require(outside.split(",", VpnRequest.APART + 1).length <= VpnRequest.APART
            && inside.split(",", VpnRequest.APART + 1).length <= VpnRequest.APART, "too_large");
        this.outside = outside;
        this.inside = inside;
        this.only = only;
        Set<String> known = new HashSet<>();
        for (Node node : nodes) if (strangers.contains(node.key)) known.add(node.key);
        this.strangers = Collections.unmodifiableSet(known);
        this.mode = mode;
        this.service = mode == Mode.SERVICE ? service : null;
        require(mode == Mode.SERVICE ? service != null : mode == Mode.ALONE || !nodes.isEmpty(), "no_nodes");
        require(mode != Mode.PICKED || index() >= 0, "no_nodes");
    }

    /** Tor has no address of its own: the core finds the way into it, see engine/tor.go. */
    public static final Node TOR = new Node("Tor", Collections.<String, Object>singletonMap("type", "tor"), Node.identity(Collections.<String, Object>singletonMap("type", "tor")));

    /** The servers that the core gets, in the order of its reports. */
    public List<Node> used() { return mode == Mode.SERVICE ? Collections.singletonList(service) : nodes; }

    /** With the Tor network or WARP, and everything else as it is. WARP does not go together with hide(). */
    public OpenNodes through(Node other) {
        if (hide && other != TOR) return choose(Mode.AUTO, null);
        return new OpenNodes(nodes, own, subscription, Mode.SERVICE, null, everything, hide, quic, sites, direct, ads, outside, inside, only, strangers, other);
    }

    public boolean tor() { return service == TOR; }
    public boolean warp() { return service != null && service != TOR; }

    public int index() {
        for (int i = 0; i < nodes.size(); i++) if (nodes.get(i).key.equals(picked)) return i;
        return -1;
    }

    /** Links and files are added to the list. */
    public OpenNodes add(Import links) {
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

    /** Without a server that the person sees as one: a proxy may be here in both readings. */
    public OpenNodes without(Node node) { return only(other -> !other.key.equals(node.key) && !other.twin(node)); }

    /** Without one node. Its place in the mode goes to the automatic choice. */
    public OpenNodes remove(String key) { return only(node -> !node.key.equals(key)); }

    /** A proxy that carries the connection now shows which of its two readings is right. The other one goes. */
    public OpenNodes settled(String key) {
        for (Node node : nodes) if (node.key.equals(key) && node.proxy()) return nodes.stream().anyMatch(node::twin) ? only(other -> !other.twin(node)) : this;
        return this;
    }

    /** Order only the candidates that survived the current search filters. */
    public OpenNodes first(String key) {
        if (key != null) for (int i = 1; i < nodes.size(); i++) if (key.equals(nodes.get(i).key)) {
            List<Node> order = new ArrayList<>(nodes);
            order.add(0, order.remove(i));
            return new OpenNodes(order, own, subscription, mode, picked, everything, hide, quic, sites, direct, ads,
                outside, inside, only, strangers, service);
        }
        return this;
    }

    /** With these nodes and no others. */
    public OpenNodes only(Predicate<Node> wanted) {
        List<Node> rest = new ArrayList<>();
        Set<String> keys = new HashSet<>(own);
        for (Node node : nodes) {
            if (wanted.test(node)) rest.add(node);
            else keys.remove(node.key);
        }
        if (rest.isEmpty()) return withoutNodes();
        boolean kept = mode != Mode.PICKED || rest.stream().anyMatch(node -> node.key.equals(picked));
        return new OpenNodes(rest, keys, subscription, kept ? mode : Mode.AUTO, picked,
            everything, hide, quic, sites, direct, ads, outside, inside, only, strangers, service);
    }

    /** True for a node added by hand (not from a subscription or public list). */
    public boolean personal(String key) { return own.contains(key) && !strangers.contains(key); }

    /** Some servers at a new address, by their old key. The place in the list, the origin and the choice of the person stay. */
    public OpenNodes moved(Map<String, Node> change) {
        if (change.isEmpty() || nodes.isEmpty()) return this;
        List<Node> all = new ArrayList<>(nodes);
        Set<String> keys = new HashSet<>(own), marks = new HashSet<>(strangers);
        for (int i = 0; i < all.size(); i++) {
            String old = all.get(i).key;
            Node next = change.get(old);
            if (next == null) continue;
            if (keys.remove(old)) keys.add(next.key);
            if (marks.remove(old)) marks.add(next.key);
            all.set(i, next);
        }
        Node chosen = picked == null ? null : change.get(picked);
        return new OpenNodes(unique(all, 0, null).nodes, keys, subscription, mode, chosen == null ? picked : chosen.key, everything, hide, quic, sites,
            direct, ads, outside, inside, only, marks, service);
    }

    /** A subscription replaces its previous nodes and keeps those added by hand. */
    public OpenNodes subscribe(Import list, String address) {
        List<Node> all = new ArrayList<>();
        for (Node node : nodes) if (own.contains(node.key)) all.add(node);
        all.addAll(list.nodes);
        return replace(all, own, address, marks(list));
    }

    private OpenNodes replace(List<Node> all, Set<String> keys, String address, Set<String> marks) {
        // The first copy wins deduplication, even if a later personal import changed its origin.
        for (int i = 0; i < all.size(); i++) {
            Node node = all.get(i);
            if (node.shared && strangers.contains(node.key) && !marks.contains(node.key)) all.set(i, node.shared(false));
        }
        List<Node> merged = unique(all, 0, null).nodes;
        boolean kept = mode == Mode.PICKED && merged.stream().anyMatch(node -> node.key.equals(picked));
        // The first import should use the nodes that were just added.
        Mode next = kept ? Mode.PICKED : mode == Mode.ALONE && !nodes.isEmpty() ? Mode.ALONE : Mode.AUTO;
        return new OpenNodes(merged, keys, address, next, picked, everything, hide, quic, sites, direct, ads, outside, inside, only, marks, null);
    }

    /** Without a server sites see this phone, so with hide() that choice is another one: any server, or none as long as there is none. */
    public OpenNodes choose(Mode next, String key) {
        if (hide && next == Mode.ALONE && !nodes.isEmpty()) next = Mode.AUTO;
        return new OpenNodes(nodes, own, subscription, next, key, everything, hide, quic, sites, direct, ads, outside, inside, only, strangers, null);
    }

    public OpenNodes rules(boolean all, boolean allowQuic) {
        return new OpenNodes(nodes, own, subscription, mode, picked, all, all && hide, allowQuic, sites, direct, ads, outside, inside, only, strangers, service);
    }

    /**
     * The promise that no site sees the address of this phone. Then all of them go through a node, or nothing opens. WARP
     * cannot promise it: its owner may tell the address to the sites that it serves.
     */
    public OpenNodes hide(boolean on) {
        Mode next = on && (mode == Mode.ALONE || warp()) ? nodes.isEmpty() ? Mode.ALONE : Mode.AUTO : mode;
        return new OpenNodes(nodes, own, subscription, next, picked, on || everything, on, quic, sites, direct, ads, outside, inside, only, strangers, service);
    }

    /** Whether this choice would show sites the address of the phone, although it promises that none sees it. No core may start with it. */
    public boolean broken() { return hide && (mode == Mode.ALONE || warp() || used().isEmpty()); }

    public String packages() { return only ? inside : outside; }

    OpenNodes apps(boolean only, String packages) {
        return apps(only, only ? outside : packages, only ? packages : inside);
    }

    public OpenNodes apps(boolean only, String outside, String inside) {
        if (only == this.only && outside.equals(this.outside) && inside.equals(this.inside)) return this;
        return new OpenNodes(nodes, own, subscription, mode, picked, everything, hide, quic, sites, direct, ads,
            outside, inside, only, strangers, service);
    }

    /** The apps outside and the sites for the nodes. The sites past them stay as they are. */
    public OpenNodes details(String typed, String packages) { return details(typed, String.join("\n", direct), packages); }

    /** Adds this host to `sites`, keeping the exact name when `direct` lists it so `past(host)` becomes false. */
    public OpenNodes cover(String host) {
        String target = direct.contains(host) ? host : host.replaceFirst("^www\\.", "");
        return details(String.join("\n", sites) + "\n" + target, outside);
    }

    /** `through` and `past` as typed. A site in both belongs to the list where the person has just written it. */
    public OpenNodes details(String through, String past, String packages) {
        List<String> served = typed(through), free = typed(past);
        for (String site : new ArrayList<>(served)) if (free.contains(site))
            (sites.contains(site) && !direct.contains(site) ? served : free).remove(site);
        return new OpenNodes(nodes, own, subscription, mode, picked, everything, hide, quic, served, free, ads, packages, inside, only, strangers, service);
    }

    /** The length of the closest name in the list that covers this host, or 0. */
    private static int closest(List<String> list, String host) {
        int best = 0;
        for (String site : list) if (host.equals(site) || host.endsWith("." + site)) best = Math.max(best, site.length());
        return best;
    }

    /** Whether this site goes past every node now. The closest name of both lists decides, as in engine/sites.go. */
    public boolean past(String host) { return !hide && closest(direct, host) > closest(sites, host); }

    /** The switch "Block ads and trackers". */
    public OpenNodes blockAds(boolean on) {
        return new OpenNodes(nodes, own, subscription, mode, picked, everything, hide, quic, sites, direct, on, outside, inside, only, strangers, service);
    }

    /** Sites separated by spaces, commas or lines. A full address is reduced to its host. */
    public static List<String> typed(String typed) {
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
        return clean;
    }

    /**
     * Whether a session with this choice would show the person's address by going on with the next one. The key
     * is gone, or the person never wants to show the address. Only the choice to do without a server is a consent.
     */
    public boolean exposed(OpenNodes next) {
        return mode != Mode.ALONE && next.mode == Mode.ALONE && (next.nodes.isEmpty() || hide || next.hide);
    }

    OpenNodes withoutNodes() {
        return new OpenNodes(Collections.emptyList(), Collections.emptySet(), null, mode == Mode.SERVICE ? mode : Mode.ALONE, null, everything, hide,
            quic, sites, direct, ads, outside, inside, only, Collections.emptySet(), service);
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
        if (!direct.isEmpty()) document.put("direct", direct);
        if (ads) document.put("ads", true);
        document.put("outside", outside);
        if (!inside.isEmpty()) document.put("inside", inside);
        if (only) document.put("only", true);
        document.put("strangers", strangers);
        if (service != null) document.put("service", service.outbound());
        return document;
    }

    /** The transfer text, readable by parse(). */
    public String export() { return Json.text(document(false)); }

    /** The same for the chosen nodes. The subscription address stays here: it opens the whole account. */
    public String export(Set<String> keys) {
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
    public String save() {
        String text = Json.text(document(true));
        require(text.length() <= MAX_SAVED, "too_large");
        return text;
    }

    public static OpenNodes restore(String text) {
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
            (Boolean) document.get("quic"), sites, Json.strings(document, "direct"), Json.flag(document, "ads"), (String) document.get("outside"),
            (String) document.getOrDefault("inside", ""), (Boolean) document.getOrDefault("only", false),
            new HashSet<>(Json.strings(document, "strangers")), service(document.get("service")));
        // An earlier version took servers of strangers that the network can read along.
        OpenNodes safe = saved.strangers.isEmpty() ? saved : saved.only(node -> !saved.strangers.contains(node.key) || node.closed());
        return safe.broken() ? safe.hide(true) : safe; // and one could save "always hide" beside "without a server"
    }

    private static Node service(Object saved) {
        if (saved == null) return null;
        Map<String, Object> raw = Json.object(saved);
        return "tor".equals(raw.get("type")) ? TOR : Node.build(raw, Json.string(raw, "name"));
    }

    // ---- Messages of the engine ----

    /** The framed request of engine/policy.go. A check always covers the whole list. */
    public byte[] request(boolean check, List<String> resolvers) { return request(check, resolvers, null, "", false); }

    /**
     * `prefer` is the key of the node that worked last. It keeps the address that sites have already seen.
     * `country` has two letters or is empty. Approved sites of another country are then not contacted.
     * `silentDns` comes from the last report about the same network.
     */
    byte[] request(boolean check, List<String> resolvers, String prefer, String country, boolean silentDns) {
        return request(check, resolvers, prefer, country, silentDns, false, false, true, Collections.emptyMap());
    }

    /** `whole`: a server that answers in a check also has to carry more than the first kilobytes. That costs some traffic. */
    byte[] request(boolean check, List<String> resolvers, String prefer, String country, boolean silentDns, boolean whole, boolean slow) {
        return request(check, resolvers, prefer, country, silentDns, whole, slow, true, Collections.emptyMap());
    }

    /**
     * `more`: of Services.question(), {Places: true} for a check that shows which country sites see, or what only the phone knows,
     * such as the place of the program tor.
     */
    public byte[] request(boolean check, List<String> resolvers, String prefer, String country, boolean silentDns, boolean whole, boolean slow,
                   boolean allowed, Map<String, Object> more) {
        return request(check, resolvers, prefer, country, silentDns, whole, slow, allowed, Collections.emptySet(), more);
    }

    /** `refused`: keys of servers that the core must not contact, because the person has left their country out. */
    public byte[] request(boolean check, List<String> resolvers, String prefer, String country, boolean silentDns, boolean whole, boolean slow,
                   boolean allowed, Set<String> refused, Map<String, Object> more) {
        Map<String, Object> request = new LinkedHashMap<>();
        List<Object> entries = new ArrayList<>();
        // Keep report positions stable, including Pick and Double.Own. The core refuses an empty entry.
        if (mode != Mode.ALONE) for (Node node : used())
            entries.add(!allowed && strangers.contains(node.key) || refused.contains(node.key) ? Collections.emptyMap() : node.outbound());
        request.put("Nodes", entries);
        request.put("Pick", check || mode != Mode.PICKED ? -1L : (long) index());
        for (int i = 0; prefer != null && mode != Mode.ALONE && mode != Mode.SERVICE && i < nodes.size(); i++)
            if (nodes.get(i).key.equals(prefer)) request.put("Prefer", i + 1L);
        List<Object> spare = new ArrayList<>();
        for (int i = 0; mode == Mode.AUTO && i < nodes.size(); i++) if (strangers.contains(nodes.get(i).key)) spare.add((long) i);
        if (!spare.isEmpty()) request.put("Spare", spare);
        request.put("Everything", everything && !check && mode != Mode.ALONE);
        if (hide && !check) request.put("Hide", true); // the core holds that promise itself, whoever has started it
        request.put("BlockQUIC", !quic);
        request.put("Domains", sites);
        if (!direct.isEmpty() && !hide) request.put("Direct", direct); // no site may see this phone while `hide` is on
        if (ads && !check) request.put("BlockAds", true);
        request.put("Resolvers", resolvers);
        if (silentDns) request.put("SilentDNS", true);
        request.put("Country", country);
        request.put("CellularOnly", false);
        if (whole) request.put("Whole", true);
        if (slow) request.put("Slow", true); // a check in this network a moment ago needed more time for every answer
        request.putAll(more);
        byte[] body = Json.text(request).getBytes(StandardCharsets.US_ASCII);
        return ByteBuffer.allocate(4 + body.length).putInt(body.length).put(body).array();
    }

    /** Positions and times. 0 did not answer, -1 was refused by the core, -2 stopped after the first kilobytes. */
    /** One node of a report, as the core sends it back. */
    public static Map<String, Integer> delayIndex(List<Node> nodes, Map<Integer, Integer> delays) {
        Map<String, Integer> index = new HashMap<>(Math.max(16, delays.size() * 2));
        for (Map.Entry<Integer, Integer> row : delays.entrySet()) {
            int i = row.getKey();
            if (i >= 0 && i < nodes.size()) index.put(nodes.get(i).key, row.getValue());
        }
        return index;
    }

    public static final class Report {
        public final int now;                                       // the node in use, or -1
        public final int real;                                      // ms of a request that went the whole way, or 0
        public final boolean cut;                                   // connections stop after the first kilobytes
        public final String why;                                    // offline, allowed_only, keys, blocked, unclear or empty
        public final Exit exit;                                     // what sites see through the node in use, or null so far
        public final int calls;                                     // ms of a datagram through it, -1 when none came back, 0 so far
        public final boolean silentDns;                             // the encrypted resolvers do not answer in this network
        public final Map<Integer, Integer> delays;
        public final Map<Integer, Integer> sites;                   // test sites of a session without a server
        public final Map<Integer, Integer> forms;                   // how a test site opened: 0 without the bypass, else 1 to 3
        public final Set<Integer> denied = new HashSet<>();         // the server answered and refused
        public final Set<Integer> cuts = new HashSet<>();           // of a check: it answers and stops after the first kilobytes
        public final boolean slow;                                  // of a check: this line needs more time
        public final int tor;                                       // per cent of the start of the way through Tor, or 0
        public final int form;                                      // of a session without a server: the first bytes that open sites here
        public final Set<Integer> passed = new HashSet<>();         // of a check with services: all of them work through it
        public final Map<Integer, String> places = new HashMap<>(); // of a check: the country that sites see behind a server
        public final Map<Integer, Integer> udp;                     // of a check with Calls or Task: UDP answer ms (-1 when none)
        public final Map<Integer, Integer> kbps;                    // of a check with Task=video: measured kbps
        public final Map<Integer, Integer> spread;                  // of a check with Task=calls/games: UDP spread ms
        public final Map<Integer, Integer> loss;                    // of a check with Calls or Task=calls/games: loss percent (0..100)
        public final boolean taskMissed;                            // no candidate fit the requested task; fallback used
        public final Proof proof;                                   // a look at the certificates, or null. Told once
        public final boolean proving;                               // with hide(): nothing passes yet, because the address is being compared
        public final List<Integer> doubt = new ArrayList<>();       // and of these servers nobody could tell
        public final int stopped, raised;                           // connections without encryption: ended here, or sent to the encrypted page
        public final int pages;                                     // of the stopped ones: a browser was opening them
        public final List<Pairs.Found> couples;                     // of a search for two servers in a row, the best first

        public Report(String text) {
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
            calls = document.get("calls") == null ? 0 : (int) Json.number(document, "calls");
            exit = document.get("exit") == null ? null : exit(Json.object(document.get("exit")));
            why = document.get("why") == null ? "" : Json.string(document, "why");
            delays = pairs(document, "rows");
            udp = pairs(document, "udp");
            kbps = pairs(document, "kbps");
            spread = pairs(document, "spread");
            loss = pairs(document, "loss");
            taskMissed = Json.flag(document, "task_missed");
            sites = pairs(document, "sites");
            forms = pairs(document, "forms");
            for (Object position : Json.list(document, "denied")) denied.add(((Long) position).intValue());
            for (Object position : Json.list(document, "cuts")) cuts.add(((Long) position).intValue());
            slow = Json.flag(document, "slow");
            proving = Json.flag(document, "proving");
            for (Object position : Json.list(document, "doubt")) doubt.add(((Long) position).intValue());
            tor = document.get("tor") == null ? 0 : (int) Json.number(document, "tor");
            form = document.get("form") == null ? 0 : (int) Json.number(document, "form");
            for (Object position : Json.list(document, "passed")) passed.add(((Long) position).intValue());
            if (document.get("places") != null) for (Map.Entry<String, Object> row : Json.object(document.get("places")).entrySet())
                if (Flag.country(String.valueOf(row.getValue()))) places.put(Integer.valueOf(row.getKey()), (String) row.getValue());
            couples = Pairs.found(Json.list(document, "pairs"));
        }

        private static Exit exit(Map<String, Object> seen) {
            String country = seen.get("country") == null ? "" : Json.string(seen, "country"), address = Json.string(seen, "ip");
            require(literal(address), "invalid_json");
            Boolean own = (Boolean) seen.get("own");
            return new Exit(Flag.country(country) ? country : null, address, own == null ? null : !own, Json.flag(seen, "apart"), Json.flag(seen, "settled"), Json.flag(seen, "warp"));
        }

        private static Map<Integer, Integer> pairs(Map<String, Object> document, String name) {
            Map<Integer, Integer> result = new HashMap<>();
            for (Object row : Json.list(document, name)) {
                List<?> pair = (List<?>) row;
                result.put(((Long) pair.get(0)).intValue(), ((Long) pair.get(1)).intValue());
            }
            return result;
        }

        /** It has answered, and sites have seen this country behind it. What its title says counts for nothing here. */
        public boolean stands(int at, String country) { return delays.getOrDefault(at, 0) > 0 && country.equals(places.get(at)); }

        public int alive() { return (int) delays.values().stream().filter(delay -> delay > 0).count(); }

        /** Keys of the nodes that have answered in this test. */
        public Set<String> alive(OpenNodes tested) {
            Set<String> keys = new HashSet<>();
            for (Map.Entry<Integer, Integer> row : delays.entrySet())
                if (row.getValue() > 0 && row.getKey() >= 0 && row.getKey() < tested.nodes.size()) keys.add(tested.nodes.get(row.getKey()).key);
            return keys;
        }
    }

    // ---- Subscription ----

    /** One download over https. The address itself is a secret and never appears in an error. */
    public static Import fetch(String address, Updates.Source network) {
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
