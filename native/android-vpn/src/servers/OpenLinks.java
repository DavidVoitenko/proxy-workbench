// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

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
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.proxyworkbench.vpn.state.Json;

/**
 * Share links. The options equal those of parse_link in proxy_workbench/unblock/nodes/links.py, so one node
 * has one key on both devices. The core checks the values again and reports what it refuses.
 */
public final class OpenLinks {
    private OpenLinks() { }

    private static OpenNodes.Failure bad(String code) { return new OpenNodes.Failure(code); }

    public static byte[] base64(String text) {
        return Base64.getDecoder().decode(trimEnd(text.replaceAll("\\s+", "").replace('-', '+').replace('_', '/'), "="));
    }

    /** Without the given characters at the end. An expression such as "=+$" needs hours for a long hostile line. */
    static String trimEnd(String text, String marks) {
        int end = text.length();
        while (end > 0 && marks.indexOf(text.charAt(end - 1)) >= 0) end--;
        return text.substring(0, end);
    }

    public static String text(byte[] bytes) {
        try { return StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(bytes)).toString(); }
        catch (CharacterCodingException invalid) { throw bad("invalid_text"); }
    }

    /** Percent escapes only. A literal plus is common in keys. */
    public static String unquote(String text) {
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

    static Map<String, Object> map(Object... pairs) {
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

    static String first(Map<String, String> q, String... keys) {
        for (String key : keys) if (has(q, key)) return q.get(key);
        return null;
    }

    private static String low(Map<String, String> q, String key) {
        return has(q, key) ? q.get(key).toLowerCase(Locale.ROOT) : "";
    }

    // ---- Types of the options ----

    static final class Shape extends HashMap<String, Object> {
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
    static final Shape AMNEZIA = new Shape()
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
            + " remote-dns-resolve udp-over-stream disable-reuse").of("texts", "dns allowed-ips").of("raw", "reserved");
    private static final Shape OPTIONS = new Shape()
        .of("map", "headers").of("text", "type server uuid username password token cipher flow encryption network servername sni client-fingerprint"
            + " fingerprint name-cert-verify plugin ip ipv6").of("number", "alterId").of("flag", "tls skip-cert-verify quic health-check").of("texts", "alpn")
        .of("raw", "port plugin-opts").with("reality-opts", REALITY).with("ech-opts", ECH)
        .with("shadow-tls-opts", new Shape().of("text", "password").of("number", "version"))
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

    static void tls(Map<String, Object> o) {
        Map<String, Object> reality = nested(o, "reality-opts"), ech = nested(o, "ech-opts");
        if (empty(reality.get("public-key"))) o.remove("reality-opts");
        else {
            reality.put("public-key", key(reality.get("public-key"), "invalid_reality", true));
            if (!String.valueOf(reality.getOrDefault("short-id", "")).matches("(?:[0-9a-fA-F]{2}){0,8}")) throw bad("invalid_reality");
            o.put("tls", true);
            o.putIfAbsent("client-fingerprint", "chrome"); // REALITY needs the hello of a browser.
        }
        String pin = (String) o.get("fingerprint");
        if (o.containsKey("shadow-tls-opts") && BROWSERS.contains(pin)) {
            o.putIfAbsent("client-fingerprint", o.remove("fingerprint"));
        } else if (pin != null && !pin.isEmpty()) {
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
        if (!o.containsKey("shadow-tls-opts")) tls(o); // ShadowTls.check also covers pools and saved nodes.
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

    static OpenNodes.Node make(Map<String, Object> raw, String name) {
        String kind = (String) raw.get("type");
        raw.values().removeIf(value -> value == null || value.equals("")); // `false` is kept only for UDP
        Object udp = raw.get("udp");
        for (String field : new String[]{"fingerprint", "reality-opts", "mkcp-opts", "shadow-tls-opts"}) // Never lose a setting silently.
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
        if (mode.equals("shadowtls") && OpenNodes.FIELDS.get(kind).contains("shadow-tls-opts")) {
            if (has(q, "pbk")) throw bad("unsupported_security");
            for (Map.Entry<String, String> entry : q.entrySet()) {
                String key = entry.getKey().toLowerCase(Locale.ROOT).replace("-", "").replace("_", "");
                if (Arrays.asList("pqv", "mldsa65verify", "mldsa65", "mldsa65publickey").contains(key) && !empty(entry.getValue())
                        || key.equals("supportx25519mlkem768") && on(entry.getValue())) throw bad("unsupported_security");
            }
            if (!has(q, "shadow-tls-password")) throw bad("invalid_plugin");
            o.put("shadow-tls-opts", map("password", q.get("shadow-tls-password"), "version", q.getOrDefault("shadow-tls-version", "3")));
        } else if (!Arrays.asList("", "none", "tls", "reality").contains(mode) || mode.equals("none") && kind.equals("trojan")
                || has(q, "shadow-tls-password") || has(q, "shadow-tls-version"))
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
                    path = trimEnd(size.replaceAll(""), "?&");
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
                    try { opts = xhttp(Json.read(q.get("extra"))); }
                    catch (OpenNodes.Failure form) { opts = xhttp(Json.read(q.get("extra").replace('+', ' '))); }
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
            Map<String, Object> outer = Json.read(text(base64(q.get("shadow-tls"))));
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
                "path", trimEnd(EARLY.matcher(q.getOrDefault("path", "")).replaceAll(""), "?&"), "mux", false,
                "tls", mode.equals("tls"), "v2ray-http-upgrade", net.equals("httpupgrade"),
                "skip-cert-verify", on(q.get("allowInsecure")) || on(q.get("insecure"))));
        }
        o.put("client-fingerprint", q.get("fp"));
    }

    // ---- Reading ----

    /** Every server of one link. Only a link of TrustTunnel holds several. */
    static List<OpenNodes.Node> all(String link) {
        return link.toLowerCase(Locale.ROOT).startsWith("tt://") ? TrustLink.read(link) : Collections.singletonList(parse(link));
    }

    public static OpenNodes.Node parse(String link) {
        try { return read(link); }
        catch (OpenNodes.Failure known) { throw known; }
        catch (RuntimeException broken) { throw bad("invalid_link"); }
    }

    private static OpenNodes.Node read(String link) {
        int mark = link.indexOf("://");
        if (mark <= 0 || link.length() > 65536) throw bad("invalid_link");
        String scheme = link.substring(0, mark).toLowerCase(Locale.ROOT);
        boolean meeting = scheme.matches("(?:hy2|hysteria2)\\+realm(?:\\+http)?");
        if (scheme.equals("tt")) return TrustLink.read(link).get(0);
        String kind = scheme.equals("hy2") || meeting ? "hysteria2" : scheme.equals("wg") ? "wireguard" : scheme.equals("https") ? "http"
            : scheme.equals("socks") || scheme.equals("socks5h") ? "socks5" : scheme;
        boolean proxy = kind.equals("http") || kind.equals("socks5");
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
        // A web page or the address of a list, and no proxy.
        if (kind.equals("http") && !body.substring(at + 1).matches("[^/]*:[0-9]+/?")) throw bad("invalid_link");
        if (at < 0 && (kind.equals("vless") || kind.equals("vmess") || kind.equals("ss") || kind.equals("socks5") && body.indexOf(':') < 0)) {
            body = text(base64(unquote(body).replaceFirst("/$", "")));
            if (body.trim().startsWith("{")) return vmess(body, name);
            if (!kind.equals("ss")) shadowrocket(q);
            at = body.lastIndexOf('@');
            if (at >= 0) user = body.substring(0, at).replace("%", "%25"); // It has no escapes.
        } else if (at >= 0) {
            user = body.substring(0, at);
        }
        if (at < 0 && !proxy && !kind.equals("hysteria2") && !kind.equals("wireguard")) throw bad("invalid_credentials");
        Map<String, Object> o = map("type", kind);
        endpoint(o, body.substring(at + 1).replaceFirst("/.*$", ""), kind.equals("wireguard") ? "51820"
            : Arrays.asList("hysteria2", "tuic", "anytls").contains(kind) ? "443" : "");
        String number = (String) o.get("port");
        if (kind.equals("hysteria2") && !number.matches("[0-9]+")) {
            o.put("ports", number);
            o.put("port", number.split("[,;:-]")[0]);
        }
        if (proxy && (scheme.equals("https") || on(q.get("tls")))) o.put("tls", true);
        if (at >= 0) account(o, kind, user, q);
        return finish(o, q, name);
    }

    /** The part before "@". Passwords may hold a colon, so only the first one splits. */
    private static void account(Map<String, Object> o, String kind, String user, Map<String, String> q) {
        String plain = unquote(user);
        if (user.indexOf(':') < 0 && (kind.equals("ss") || kind.equals("tuic") || kind.equals("socks5"))) {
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
        } else if (kind.equals("socks5") || kind.equals("http")) {
            o.put("username", first);
            o.put("password", second);
        } else {
            o.put(kind.equals("wireguard") ? "private-key" : "password", plain);
        }
    }

    /** Names of Shadowrocket and old Quantumult links. A name of the common form wins. */
    private static void shadowrocket(Map<String, String> q) {
        String host = q.getOrDefault("obfsParam", ""), net = low(q, "obfs");
        if (host.startsWith("{")) host = String.valueOf(Json.read(host).getOrDefault("Host", ""));
        if (!host.isEmpty()) q.putIfAbsent("host", host);
        if (net.equals("http")) q.putIfAbsent("headerType", "http");
        q.putIfAbsent("type", net.isEmpty() || net.equals("none") || net.equals("http") ? "tcp" : net);
        q.putIfAbsent("security", !on(q.get("tls")) ? "none" : has(q, "pbk") ? "reality" : "tls");
        if ("2".equals(q.get("xtls"))) q.putIfAbsent("flow", "xtls-rprx-vision");
    }

    private static OpenNodes.Node vmess(String text, String name) {
        Map<String, String> q = new LinkedHashMap<>();
        for (Map.Entry<String, Object> entry : Json.read(text).entrySet())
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
        boolean proxy = kind.equals("socks5") || kind.equals("http");
        if (stream || !kind.equals("ss") && !kind.equals("wireguard") && (!proxy || Boolean.TRUE.equals(o.get("tls")))) security(o, q);
        if (stream) transport(o, q);
        if (q.getOrDefault("fm", "").trim().startsWith("{")) masks(o, Json.read(q.get("fm")));
        for (Map.Entry<String, String> entry : q.entrySet()) {
            String key = entry.getKey().toLowerCase(Locale.ROOT).replace('_', '-');
            key = NAMES.getOrDefault(key, key);
            if (COPIED.containsKey(key) && OpenNodes.FIELDS.get(kind).contains(key) && entry.getValue() != null
                    && !entry.getValue().isEmpty()) o.putIfAbsent(key, entry.getValue());
        }
        if (!proxy) o.putIfAbsent("udp", true); // sellers' proxies carry TCP, and an app that knows it at once does not wait
        if (kind.equals("vmess")) o.putIfAbsent("packet-encoding", "xudp");
        return make(o, name != null && !name.isEmpty() ? name : first(q, "remarks", "remark"));
    }

    /** The other entries of this line are search domains. The core asks these servers inside the tunnel. */
    static void resolvers(Map<String, Object> o, String text) {
        List<Object> servers = new ArrayList<>();
        for (String item : text.split("[,\\s]+")) if (OpenNodes.literal(item)) servers.add(item);
        o.put("dns", servers);
        o.put("remote-dns-resolve", !servers.isEmpty());
    }

    static void addresses(Map<String, Object> o, String text) {
        for (String address : text.split("[,\\s]+"))
            if (!address.isEmpty()) o.putIfAbsent(address.indexOf(':') < 0 ? "ip" : "ipv6", address);
    }
}
