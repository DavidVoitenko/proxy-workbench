// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.io.ByteArrayInputStream;
import java.nio.charset.StandardCharsets;
import java.security.KeyFactory;
import java.security.PrivateKey;
import java.security.Signature;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.security.spec.PKCS8EncodedKeySpec;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Collections;
import java.util.Date;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * A client file of OpenVPN, as in proxy_workbench/unblock/nodes/openvpn.py. Nothing of it is run or opened, and what the core
 * cannot do is refused instead of being left out.
 */
public final class OvpnFile {
    private static final int MAX = 256 * 1024, MAX_REMOTES = 32, PACKET = 1400;
    private static final List<String> AEAD = Arrays.asList("AES-256-GCM", "AES-128-GCM", "CHACHA20-POLY1305");
    private static final Set<String> CIPHERS = words("AES-256-GCM AES-128-GCM CHACHA20-POLY1305 AES-192-GCM AES-128-CBC AES-192-CBC AES-256-CBC"),
        DIGESTS = words("MD5 SHA1 SHA256 SHA384 SHA512"), TLS_KEYS = words("tls-auth tls-crypt tls-crypt-v2"),
        BLOCKS = words("ca cert key tls-auth tls-crypt tls-crypt-v2"),
        INLINE = words("ca cert key tls-auth tls-crypt tls-crypt-v2 auth-user-pass secret pkcs12 extra-certs dh crl-verify connection"
            + " http-proxy-user-pass peer-fingerprint verify-hash");
    /** What would start a program. No such file is taken. */
    private static final Set<String> SCRIPTS = words("up down ipchange route-up route-pre-down tls-verify auth-user-pass-verify client-connect"
        + " client-disconnect client-crresponse learn-address plugin tls-crypt-v2-verify iproute tls-export-cert");
    /** What changes the way of the packets, and what the core does not know. */
    private static final Set<String> OTHERS = words("secret server server-bridge server-ipv6 tls-server ifconfig-pool dh pkcs12 pkcs11-id"
        + " pkcs11-id-management pkcs11-providers cryptoapicert management-external-key management-external-cert http-proxy socks-proxy"
        + " http-proxy-user-pass static-challenge fragment scramble obfuscate xormethod no-replay no-iv prng peer-fingerprint verify-hash"
        + " extra-certs");
    private static final Set<String> HARMLESS = words("client tls-client pull nobind bind lport local persist-key persist-tun persist-remote-ip"
        + " persist-local-ip resolv-retry remote-random remote-random-hostname verb mute mute-replay-warnings status status-version log"
        + " log-append syslog errors-to-stderr suppress-timestamps user group nice daemon float sndbuf rcvbuf socket-flags txqueuelen mssfix"
        + " mtu-disc mtu-test link-mtu tun-mtu-extra tun-mtu-max connect-retry connect-retry-max connect-timeout server-poll-timeout"
        + " hand-window tls-timeout tls-exit single-session reneg-sec reneg-bytes reneg-pkts replay-window replay-persist"
        + " explicit-exit-notify ping-exit ping-timer-rem inactive session-timeout auth-nocache auth-retry auth-token auth-token-user"
        + " allow-compression route route-ipv6 route-method route-delay route-metric route-gateway route-nopull route-noexec"
        + " redirect-gateway redirect-private pull-filter topology ifconfig ifconfig-ipv6 ifconfig-noexec ifconfig-nowarn dhcp-renew"
        + " dhcp-release dhcp-pre-release register-dns block-outside-dns block-ipv6 ip-win32 tap-sleep show-net-up windows-driver win-sys"
        + " service disable-dco tls-version-min tls-version-max tls-cipher tls-ciphersuites tls-groups tls-cert-profile ecdh-curve"
        + " ns-cert-type remote-cert-ku remote-cert-eku remote-cert-tls script-security up-delay up-restart down-pre setenv-safe"
        + " push-peer-info engine fast-io multihome max-routes ignore-unknown-option management management-client management-hold"
        + " management-query-passwords management-query-remote management-query-proxy management-signal management-forget-disconnect"
        + " management-log-cache machine-readable-output echo parameter keysize dev-node lladdr compat-mode providers mark bind-dev chroot"
        + " cd writepid passtos allow-pull-fqdn allow-recursive-routing vlan-tagging dns tls-cert-verify capath crl-verify x509-track"
        + " test-crypto disable-occ opt-verify remap-usr1 http-proxy-retry http-proxy-timeout http-proxy-option socks-proxy-retry askpass mode"
        + " tun-ipv6 ncp-disable comp-noadapt pause-exit mlock shaper tmp-dir verify-x509-name tls-remote setenv");
    /** Anybody gets a certificate of these, so a file with one of them proves no server. */
    private static final String[] PUBLIC = {"Internet Security Research Group", "Let's Encrypt", "Digital Signature Trust", "DigiCert",
        "GlobalSign", "Sectigo", "COMODO", "The USERTRUST Network", "AddTrust", "Google Trust Services", "Amazon", "GoDaddy", "Starfield",
        "Entrust", "Baltimore", "Buypass", "ZeroSSL", "SSL Corporation", "Actalis", "Certum", "QuoVadis", "IdenTrust", "VeriSign", "thawte",
        "GeoTrust", "Microsoft Corporation", "T-Systems", "SwissSign", "WISeKey", "TWCA", "GEANT"};
    private static final Pattern REMOTE = Pattern.compile("(?m)^[ \\t]*(?:--)?remote[ \\t]+[^\\s#;]"),
        CLIENT = Pattern.compile("(?m)^[ \\t]*(?:--)?(?:client|tls-client|dev|dev-type|proto|ca|cert|secret|auth-user-pass|nobind"
            + "|<(?:ca|cert|connection|secret|tls-auth|tls-crypt|tls-crypt-v2)>)(?=[ \\t]|$)"),
        BLANK = Pattern.compile("(?i)<.*>|(?:your|my)[_-]?(?:server|vpn|public|external|wan)?[_-]?(?:ip|address|host|hostname|domain|server)(?:[_-]?\\d+)?"),
        OPENED = Pattern.compile("<([a-z0-9-]{1,40})>"), PROTO = Pattern.compile("(udp|tcp)[46]?(?:-client)?"),
        CERTIFICATE = Pattern.compile("-----BEGIN CERTIFICATE-----([A-Za-z0-9+/=\\s]+)-----END CERTIFICATE-----"),
        PRIVATE = Pattern.compile("-----BEGIN ((?:RSA |EC )?PRIVATE KEY)-----([A-Za-z0-9+/=\\s]+)-----END \\1-----"),
        STATIC = Pattern.compile("(?s)-----BEGIN OpenVPN Static key V1-----(.*?)-----END OpenVPN Static key V1-----"),
        CLIENT_KEY = Pattern.compile("-----BEGIN OpenVPN tls-crypt-v2 client key-----([A-Za-z0-9+/=\\s]+)-----END OpenVPN tls-crypt-v2 client key-----"),
        ENCRYPTED_KEY = Pattern.compile("-----BEGIN ENCRYPTED PRIVATE KEY-----|(?m)^Proc-Type:[ \\t]*4,[ \\t]*ENCRYPTED\\b"),
        OLD_CIPHER = Pattern.compile("(?:BF|DES|DES-EDE3|DES-EDE|DESX|CAST5|RC2|RC2-40|RC2-64|IDEA|SEED|CAMELLIA-(?:128|192|256)|AES-(?:128|192|256))-(?:CBC|CFB|CFB1|CFB8|OFB)");

    /** A name and a password have to be asked for. */
    public final boolean login;
    /** Leads perhaps only to addresses of a closed network. */
    public final boolean inside;
    private final Map<String, Object> options;
    private final List<String[]> places;
    private final String title;

    private OvpnFile(Map<String, Object> options, List<String[]> places, String title, boolean login, boolean inside) {
        this.options = options;
        this.places = places;
        this.title = title;
        this.login = login;
        this.inside = inside;
    }

    private static Set<String> words(String text) { return Collections.unmodifiableSet(new HashSet<>(Arrays.asList(text.split(" ")))); }

    private static OpenNodes.Failure bad(String code) { return new OpenNodes.Failure(code); }

    /** What a text holds: null when it is no such file, its servers, or the file itself when the person has to be asked first. */
    public static Object take(String text) {
        if (!looks(text)) return null;
        OvpnFile file = read(text);
        return file.login || file.inside ? file : OpenNodes.own(file.nodes("", ""));
    }

    static boolean looks(String text) {
        return text.length() <= OpenNodes.MAX_BYTES && !text.trim().startsWith("{") && REMOTE.matcher(text).find() && CLIENT.matcher(text).find();
    }

    /** One server for every place in the file, with the answers of the person. */
    public List<OpenNodes.Node> nodes(String user, String password) {
        Map<String, Object> o = new LinkedHashMap<>(options);
        if (login) {
            if (user.trim().isEmpty() || password.isEmpty()) throw bad("ovpn_login");
            o.put("username", user.trim());
            o.put("password", password);
        }
        List<OpenNodes.Node> result = new ArrayList<>();
        for (String[] place : places) {
            o.put("server", place[0]);
            o.put("port", place[1]);
            o.put("proto", place[2]);
            String where = place[0] + ":" + place[1] + " " + place[2].toUpperCase(Locale.ROOT);
            result.add(OpenNodes.Node.build(o, title.isEmpty() || places.size() == 1 ? title : title + " (" + where + ")"));
        }
        return result;
    }

    /** The first server, for the page that asks for the name and the password. */
    public String place() { return places.get(0)[0] + ":" + places.get(0)[1]; }

    public String title() { return title; }

    // ---- Reading ----

    private static final class Row {
        final String name, block;       // the block between <name> and </name>, or null
        final List<String> values;
        final boolean may;              // "setenv opt": whoever does not know it may go on
        Row(String name, List<String> values, String block, boolean may) {
            this.name = name;
            this.values = values;
            this.block = block;
            this.may = may;
        }
        String first() { return values.isEmpty() ? "" : values.get(0); }
    }

    /** One line in the words of OpenVPN: quotes, backslashes and comments. */
    private static List<String> split(String line) {
        List<String> result = new ArrayList<>();
        int at = 0;
        while (at < line.length()) {
            char c = line.charAt(at);
            if (Character.isWhitespace(c)) { at++; continue; }
            if (c == '#' || c == ';') break;
            char mark = c == '"' || c == '\'' ? c : 0;
            if (mark != 0) at++;
            StringBuilder word = new StringBuilder();
            while (at < line.length() && (mark != 0 ? line.charAt(at) != mark : !Character.isWhitespace(line.charAt(at)))) {
                if (line.charAt(at) == '\\' && mark != '\'' && at + 1 < line.length()) at++;
                word.append(line.charAt(at++));
            }
            if (mark != 0 && at++ >= line.length()) throw bad("ovpn_damaged");
            result.add(word.toString());
        }
        return result;
    }

    private static List<Row> rows(String text) {
        List<Row> result = new ArrayList<>();
        String[] lines = text.split("\n", -1);
        for (int at = 0; at < lines.length; at++) {
            Matcher opened = OPENED.matcher(lines[at].trim());
            if (opened.matches()) {
                StringBuilder block = new StringBuilder();
                String end = "</" + opened.group(1) + ">";
                for (at++; at < lines.length && !lines[at].trim().equals(end); at++)
                    block.append(opened.group(1).equals("auth-user-pass") ? lines[at] : lines[at].trim()).append('\n');
                if (at == lines.length) throw bad("ovpn_damaged");
                result.add(new Row(opened.group(1), Collections.emptyList(), block.toString(), false));
                continue;
            }
            List<String> words = split(lines[at]);
            if (words.isEmpty()) continue;
            String name = words.get(0).replaceFirst("^--", "").toLowerCase(Locale.ROOT);
            boolean may = name.equals("setenv") && words.size() > 2 && words.get(1).equals("opt");
            if (may) result.add(new Row(words.get(2).toLowerCase(Locale.ROOT), words.subList(3, words.size()), null, true));
            else result.add(new Row(name, words.subList(1, words.size()), null, false));
        }
        return result;
    }

    private static long number(Row row, int at, long low, long high) {
        String text = row.values.size() > at ? row.values.get(at) : "";
        if (!text.matches("[0-9]{1,9}") || Long.parseLong(text) < low || Long.parseLong(text) > high) throw bad("ovpn_setting");
        return Long.parseLong(text);
    }

    private static String proto(String text) {
        Matcher found = PROTO.matcher(text.trim().toLowerCase(Locale.ROOT));
        if (!found.matches()) throw bad("ovpn_setting");
        return found.group(1);
    }

    static OvpnFile read(String input) {
        if (input.length() > MAX) throw bad("too_large");
        String text = input.replace("\uFEFF", "").replaceAll("\r\n?", "\n");
        if (text.indexOf('\0') >= 0) throw bad("ovpn_damaged");
        Map<String, Object> o = new LinkedHashMap<>();
        Map<String, String> seen = new HashMap<>();
        List<List<Row>> parts = new ArrayList<>();
        Set<String> resolvers = new LinkedHashSet<>(), names = new HashSet<>();
        List<String> offered = null;
        String title = "";
        Matcher named = Pattern.compile("(?m)^#[ \\t]*OVPN_ACCESS_SERVER_(?:FRIENDLY_NAME|PROFILE)=(.*)$").matcher(text);
        if (named.find()) title = named.group(1).trim();
        for (Row row : rows(text)) {
            String name = row.name, first = row.first(), low = first.toLowerCase(Locale.ROOT);
            names.add(name);
            if (SCRIPTS.contains(name)) throw bad("ovpn_script");
            if (OTHERS.contains(name) || name.equals("mode") && low.equals("server") || row.block != null && !INLINE.contains(name)) {
                if (row.may && !name.equals("secret")) continue;
                throw bad("ovpn_setting");
            }
            if (name.equals("connection") && row.block != null) parts.add(rows(row.block));
            else if (name.equals("remote")) parts.add(Collections.singletonList(row));
            else if (BLOCKS.contains(name)) {
                if (row.block != null) o.put(name, row.block);
                else if (!first.equals("[inline]")) throw bad("ovpn_files");
                if (row.block == null && name.equals("tls-auth") && row.values.size() > 1) seen.put("key-direction", row.values.get(1));
            } else if (name.equals("auth-user-pass")) {
                seen.put(name, "");
                String[] lines = row.block == null ? new String[0] : row.block.split("\n", -1);
                if (lines.length > 1 && !lines[0].trim().isEmpty() && !lines[1].isEmpty()) {
                    o.put("username", lines[0].trim());
                    o.put("password", lines[1]);
                }
            } else if (name.equals("dev") || name.equals("dev-type")) {
                if (low.startsWith("tap")) throw bad("ovpn_setting");
            } else if (words("proto port rport cipher auth data-ciphers-fallback key-direction").contains(name)) {
                if (first.isEmpty()) throw bad("ovpn_setting");
                seen.put(name, first);
            } else if (name.equals("data-ciphers") || name.equals("ncp-ciphers")) {
                offered = new ArrayList<>();
                for (String item : first.toUpperCase(Locale.ROOT).split(":")) {
                    item = item.replaceFirst("^\\?", "");
                    if (item.equals("DEFAULT")) offered.addAll(AEAD); // a word of 2.7
                    else offered.add(item);
                }
            } else if (name.equals("comp-lzo") || name.equals("compress") && low.equals("lzo")) {
                o.put("comp-lzo", "yes"); // every packet carries one more byte, and the core writes it only with "yes"
            } else if (name.equals("compress")) {
                if (!low.equals("stub-v2") && !low.equals("migrate")) throw bad("ovpn_setting");
            } else if (name.equals("keepalive")) {
                seen.put("ping", String.valueOf(number(row, 0, 1, 3600)));
                seen.put("ping-restart", String.valueOf(number(row, 1, 1, 86400)));
            } else if (name.equals("ping") || name.equals("ping-restart")) {
                seen.put(name, String.valueOf(number(row, 0, 0, 86400)));
            } else if (name.equals("tran-window")) o.put(name, Math.max(1, number(row, 0, 0, 100_000_000)));
            else if (name.equals("tun-mtu")) seen.put(name, String.valueOf(number(row, 0, 68, 65535)));
            else if (name.equals("dhcp-option")) {
                if (row.values.size() > 1 && (low.equals("dns") || low.equals("dns6")) && OpenNodes.literal(row.values.get(1)) && resolvers.size() < 4)
                    resolvers.add(row.values.get(1));
            } else if (name.equals("setenv")) {
                if (row.values.size() > 1 && first.equals("FRIENDLY_NAME") && title.isEmpty()) title = row.values.get(1);
            } else if (!HARMLESS.contains(name) && !row.may) throw bad("ovpn_setting");
        }
        List<String[]> places = places(parts, seen);
        String digest = seen.getOrDefault("auth", "SHA1").toUpperCase(Locale.ROOT).replaceFirst("^RSA-", "").replace("SHA-", "SHA");
        if (!DIGESTS.contains(digest)) throw bad("ovpn_setting");
        o.put("auth", digest);
        String direction = seen.getOrDefault("key-direction", "bidirectional");
        if (o.containsKey("tls-auth") && !direction.equals("bidirectional")) {
            if (!direction.equals("0") && !direction.equals("1")) throw bad("ovpn_setting");
            o.put("key-direction", direction);
        }
        ciphers(o, seen, offered);
        o.put("mtu", Math.max(576L, Math.min(Long.parseLong(seen.getOrDefault("tun-mtu", "1400")), PACKET)));
        o.put("ping", usual(seen.get("ping"), 10, 3600));
        o.put("ping-restart", usual(seen.get("ping-restart"), 120, 86400));
        o.put("handshake-timeout", 30L);
        if (!resolvers.isEmpty()) {
            o.put("dns", new ArrayList<Object>(resolvers));
            o.put("remote-dns-resolve", true);
        }
        o.put("type", "openvpn");
        o.put("udp", true);
        keys(o);
        boolean ask = seen.containsKey("auth-user-pass") && !o.containsKey("username");
        if (!ask && !o.containsKey("cert") && !o.containsKey("username")) throw bad("ovpn_login");
        boolean inside = names.contains("route-nopull") || (names.contains("route") || names.contains("route-ipv6")) && !names.contains("redirect-gateway");
        return new OvpnFile(o, places, title, ask, inside);
    }

    private static long usual(String text, long usual, long most) {
        long value = text == null ? 0 : Long.parseLong(text);
        return value < 1 || value > most ? usual : value;
    }

    private static List<String[]> places(List<List<Row>> parts, Map<String, String> seen) {
        Map<String, String[]> result = new LinkedHashMap<>();
        for (List<Row> part : parts) {
            Map<String, String> common = new HashMap<>();
            for (Row row : part) {
                if (SCRIPTS.contains(row.name)) throw bad("ovpn_script");
                if (OTHERS.contains(row.name) || row.name.equals("mode") && row.first().toLowerCase(Locale.ROOT).equals("server"))
                    throw bad("ovpn_setting");
                if (words("proto port rport").contains(row.name)) {
                    if (row.values.isEmpty()) throw bad("ovpn_setting");
                    common.put(row.name, row.first());
                } else if (!words("remote tun-mtu").contains(row.name) && !row.may && !HARMLESS.contains(row.name))
                    throw bad("ovpn_setting"); // a key of its own for one place: without it that place would only stay silent
            }
            for (Row row : part) {
                if (!row.name.equals("remote")) continue;
                if (row.values.isEmpty() || BLANK.matcher(row.first()).matches()) throw bad("ovpn_damaged");
                String port = row.values.size() > 1 ? row.values.get(1)
                    : common.containsKey("port") ? common.get("port")
                    : common.containsKey("rport") ? common.get("rport")
                    : seen.containsKey("port") ? seen.get("port")
                    : seen.getOrDefault("rport", "1194");
                String[] place = {OpenNodes.host(row.first()), String.valueOf(OpenNodes.port(port)),
                    proto(row.values.size() > 2 ? row.values.get(2) : common.getOrDefault("proto", seen.getOrDefault("proto", "udp")))};
                if (result.size() < MAX_REMOTES) result.putIfAbsent(String.join(" ", place), place);
            }
        }
        if (result.isEmpty()) throw bad("ovpn_damaged");
        return new ArrayList<>(result.values());
    }

    /**
     * What is offered to the server. OpenVPN since 2.5 offers the cipher of the file next to the modern ones. It stands first:
     * the core announces the first one, and SoftEther and old servers, which name none, take what was announced.
     */
    private static void ciphers(Map<String, Object> o, Map<String, String> seen, List<String> offered) {
        String single = seen.getOrDefault("cipher", "").toUpperCase(Locale.ROOT);
        if (!single.isEmpty() && !CIPHERS.contains(single)) {
            if (!OLD_CIPHER.matcher(single).matches()) throw bad("ovpn_setting");
            single = "";
        }
        Set<String> others = new LinkedHashSet<>(offered == null ? AEAD : offered);
        others.retainAll(CIPHERS);
        if (others.isEmpty() && single.isEmpty()) throw bad("ovpn_setting");
        String fallback = seen.getOrDefault("data-ciphers-fallback", "").toUpperCase(Locale.ROOT);
        if (!fallback.isEmpty()) {
            if (CIPHERS.contains(fallback)) {
                o.put("data-ciphers-fallback", fallback);
                single = fallback;
            } else if (!OLD_CIPHER.matcher(fallback).matches()) {
                throw bad("ovpn_setting");
            }
        }
        Set<String> list = new LinkedHashSet<>();
        if (!single.isEmpty()) list.add(single);
        list.addAll(others);
        o.put("data-ciphers", new ArrayList<Object>(list));
        o.put("cipher", list.iterator().next());
    }

    // ---- Keys and certificates, in the spelling of the desktop ----

    private static String pem(String kind, byte[] body) {
        return "-----BEGIN " + kind + "-----\n" + Base64.getMimeEncoder(64, new byte[]{'\n'}).encodeToString(body) + "\n-----END " + kind + "-----";
    }

    private static byte[] plain(String text, String code) {
        try { return Base64.getDecoder().decode(text.replaceAll("\\s", "")); }
        catch (IllegalArgumentException broken) { throw bad(code); }
    }

    private static List<X509Certificate> certificates(Object text) {
        List<X509Certificate> result = new ArrayList<>();
        Matcher found = CERTIFICATE.matcher(String.valueOf(text));
        while (found.find()) {
            try {
                result.add((X509Certificate) CertificateFactory.getInstance("X.509").generateCertificate(
                    new ByteArrayInputStream(plain(found.group(1), "ovpn_damaged"))));
            } catch (java.security.cert.CertificateException broken) { throw bad("ovpn_damaged"); }
        }
        if (result.isEmpty()) throw bad("ovpn_damaged");
        return result;
    }

    private static String pem(List<X509Certificate> list) {
        StringBuilder text = new StringBuilder();
        for (X509Certificate item : list) {
            try { text.append(text.length() == 0 ? "" : "\n").append(pem("CERTIFICATE", item.getEncoded())); }
            catch (java.security.cert.CertificateException broken) { throw bad("ovpn_damaged"); }
        }
        return text.toString();
    }

    private static void keys(Map<String, Object> o) {
        Set<String> wraps = new HashSet<>(o.keySet());
        wraps.retainAll(TLS_KEYS);
        if (wraps.size() > 1) throw bad("ovpn_setting");
        for (String name : wraps) o.put(name, shared((String) o.get(name), name));
        if (!o.containsKey("ca") || o.containsKey("cert") != o.containsKey("key")) throw bad("ovpn_files");
        Date now = new Date();
        List<X509Certificate> authorities = certificates(o.get("ca"));
        if (authorities.stream().allMatch(item -> item.getNotAfter().before(now))) throw bad("ovpn_expired");
        o.put("ca", pem(authorities));
        if (!o.containsKey("cert")) return;
        List<X509Certificate> own = certificates(o.get("cert"));
        if (own.get(0).getNotAfter().before(now)) throw bad("ovpn_expired");
        o.put("cert", pem(own));
        String key = (String) o.get("key");
        if (ENCRYPTED_KEY.matcher(key).find()) throw bad("ovpn_locked");
        Matcher found = PRIVATE.matcher(key);
        if (!found.find()) throw bad("ovpn_damaged");
        byte[] body = plain(found.group(2), "ovpn_damaged");
        String kind = found.group(1);
        if (kind.startsWith("RSA")) { // the older frame of the same key
            body = packed(body);
            kind = "PRIVATE KEY";
        }
        if (!kind.startsWith("EC") && !fits(body, own.get(0))) throw bad("ovpn_damaged");
        o.put("key", pem(kind, body));
    }

    /** PKCS #8 around an RSA key. */
    private static byte[] packed(byte[] key) {
        byte[] head = {2, 1, 0, 48, 13, 6, 9, 42, (byte) 134, 72, (byte) 134, (byte) 247, 13, 1, 1, 1, 5, 0}, inner = framed(4, key);
        byte[] all = Arrays.copyOf(head, head.length + inner.length);
        System.arraycopy(inner, 0, all, head.length, inner.length);
        return framed(48, all);
    }

    private static byte[] framed(int tag, byte[] body) {
        int size = body.length, more = size < 128 ? 0 : size < 256 ? 1 : size < 65536 ? 2 : 3;
        byte[] all = new byte[2 + more + size];
        all[0] = (byte) tag;
        all[1] = (byte) (more == 0 ? size : 128 + more);
        for (int i = 0; i < more; i++) all[2 + i] = (byte) (size >> 8 * (more - 1 - i));
        System.arraycopy(body, 0, all, 2 + more, size);
        return all;
    }

    /** Whether the key belongs to the certificate. A kind that this phone does not know is left to the core. */
    private static boolean fits(byte[] key, X509Certificate certificate) {
        String kind = certificate.getPublicKey().getAlgorithm();
        try {
            PrivateKey own = KeyFactory.getInstance(kind).generatePrivate(new PKCS8EncodedKeySpec(key));
            Signature sign = Signature.getInstance("RSA".equals(kind) ? "SHA256withRSA" : "EC".equals(kind) ? "SHA256withECDSA" : kind);
            byte[] text = "proxy-workbench".getBytes(StandardCharsets.US_ASCII);
            sign.initSign(own);
            sign.update(text);
            byte[] signed = sign.sign();
            sign.initVerify(certificate.getPublicKey());
            sign.update(text);
            return sign.verify(signed);
        } catch (java.security.NoSuchAlgorithmException unknown) {
            return true;
        } catch (java.security.GeneralSecurityException | RuntimeException broken) {
            return false;
        }
    }

    private static String shared(String text, String name) {
        if (name.equals("tls-crypt-v2")) {
            Matcher found = CLIENT_KEY.matcher(text);
            byte[] raw = found.find() ? plain(found.group(1), "ovpn_damaged") : new byte[0];
            if (raw.length <= 256 || raw.length > 2048) throw bad("ovpn_damaged");
            return pem("OpenVPN tls-crypt-v2 client key", raw);
        }
        Matcher found = STATIC.matcher(text);
        String body = found.find() ? found.group(1).replaceAll("(?m)^[ \\t]*#.*$", "").replaceAll("\\s", "").toLowerCase(Locale.ROOT) : "";
        if (!body.matches("[0-9a-f]{512}")) throw bad("ovpn_damaged");
        return "-----BEGIN OpenVPN Static key V1-----\n" + body.replaceAll("(.{32})", "$1\n") + "-----END OpenVPN Static key V1-----";
    }

    /** Whether anybody could get a certificate that this server would be taken for. */
    public static boolean anybody(OpenNodes.Node node) {
        Matcher found = CERTIFICATE.matcher(String.valueOf(node.options.get("ca")));
        while (found.find()) {
            String body = new String(plain(found.group(1), "ovpn_damaged"), StandardCharsets.ISO_8859_1);
            for (String name : PUBLIC) if (body.contains(name)) return true;
        }
        return false;
    }
}
