// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** A link of TrustTunnel, `tt://?` and one packed row of fields, as `_trust_link` in proxy_workbench/unblock/nodes/links.py. */
final class TrustLink {
    private static final int VERSION = 0, HOST = 1, ADDRESS = 2, SNI = 3, USER = 5, PASSWORD = 6, UNCHECKED = 7, CERTIFICATE = 8, PROTOCOL = 9,
        PREFIX = 11, NAME = 12, SUBSCRIPTION = 14, SECRET = 15, HELLO = 16;
    private static final String[] HELLOS = {"chrome", "chrome", "safari", "firefox", "android", "none", "none"};

    private final byte[] raw;
    private int at;

    private TrustLink(byte[] raw) { this.raw = raw; }

    private static OpenNodes.Failure bad(String code) { return new OpenNodes.Failure(code); }

    /** Sizes are written as in QUIC. */
    private long number() {
        int size = 1 << ((raw[at] & 255) >> 6);
        long value = raw[at++] & 63;
        while (--size > 0) value = value << 8 | raw[at++] & 255;
        return value;
    }

    private Map<Long, List<byte[]>> fields() {
        Map<Long, List<byte[]>> result = new HashMap<>();
        while (at < raw.length) {
            long tag = number(), size = number();
            if (size > raw.length - at) throw bad("invalid_link");
            result.computeIfAbsent(tag, key -> new ArrayList<>()).add(Arrays.copyOfRange(raw, at, at += (int) size));
        }
        return result;
    }

    private static byte[] last(Map<Long, List<byte[]>> given, int field) {
        List<byte[]> values = given.get((long) field);
        return values == null ? new byte[0] : values.get(values.size() - 1);
    }

    private static String text(Map<Long, List<byte[]>> given, int field) { return OpenLinks.text(last(given, field)); }

    /** One for every address of the server. */
    static List<OpenNodes.Node> read(String link) {
        try { return servers(link); }
        catch (OpenNodes.Failure known) { throw known; }
        catch (RuntimeException broken) { throw bad("invalid_link"); }
    }

    private static List<OpenNodes.Node> servers(String link) {
        String body = link.trim().replaceFirst("(?i)^tt://\\??", ""), name = "";
        int mark = body.indexOf('#');
        if (mark >= 0) {
            name = OpenLinks.unquote(body.substring(mark + 1));
            body = body.substring(0, mark);
        }
        Map<Long, List<byte[]>> given = new TrustLink(OpenLinks.base64(body)).fields();
        byte[] version = last(given, VERSION);
        if (version.length > 0 && (version.length > 1 || (version[0] & 255) > 2)) throw bad("unsupported_version");
        for (int field : new int[]{HOST, ADDRESS, USER, PASSWORD})
            if (!given.containsKey((long) field)) throw bad(given.containsKey((long) SUBSCRIPTION) ? "unsupported_type" : "invalid_credentials");
        if (given.containsKey((long) PREFIX) || given.containsKey((long) SECRET)) throw bad("unsupported_field");
        byte[] protocol = last(given, PROTOCOL), hello = last(given, HELLO);
        if (given.containsKey((long) PROTOCOL) && (protocol.length != 1 || protocol[0] != 1 && protocol[0] != 2))
            throw bad("unsupported_type");
        if (given.containsKey((long) HELLO) && (hello.length != 1 || (hello[0] & 255) >= HELLOS.length))
            throw bad("invalid_link");
        boolean quic = protocol.length == 1 && protocol[0] == 2;
        String host = text(given, HOST), sni = text(given, SNI);
        Map<String, Object> o = OpenLinks.map("type", "trusttunnel", "username", text(given, USER), "password", text(given, PASSWORD),
            "sni", sni.isEmpty() ? host : sni, "health-check", true, "udp", true);
        if (((String) o.get("username")).indexOf(':') >= 0) throw bad("invalid_credentials");
        if (quic) o.put("quic", true);
        else if (!HELLOS[hello.length == 0 ? 0 : hello[0] & 255].equals("none")) o.put("client-fingerprint", HELLOS[hello.length == 0 ? 0 : hello[0] & 255]);
        if (!sni.isEmpty() && !sni.equals(host)) o.put("name-cert-verify", host);
        if (Arrays.equals(last(given, UNCHECKED), new byte[]{1})) o.put("skip-cert-verify", true);
        else if (last(given, CERTIFICATE).length > 0) o.put("fingerprint", pin(last(given, CERTIFICATE)));
        List<OpenNodes.Node> result = new ArrayList<>();
        Set<String> places = new LinkedHashSet<>();
        for (byte[] address : given.get((long) ADDRESS)) places.add(OpenLinks.text(address));
        for (String place : places) {
            int colon = place.endsWith("]") ? -1 : place.lastIndexOf(':');
            String port = colon < 0 ? "443" : place.substring(colon + 1);
            o.put("server", colon < 0 ? place : place.substring(0, colon));
            o.put("port", port.isEmpty() ? "443" : port);
            result.add(OpenNodes.Node.build(o, !name.isEmpty() ? name : given.containsKey((long) NAME) ? text(given, NAME) : host));
            if (result.size() == 64) break;
        }
        return result;
    }

    /** Certificates one after another. A single one is pinned itself, of a chain the one that signs the others. */
    private static String pin(byte[] der) {
        int start = 0;
        for (int next = 0; next < der.length; ) {
            start = next;
            if (next + 1 >= der.length || der[start] != 48) throw bad("invalid_pin");
            int first = der[next + 1] & 255;
            if (first == 0x80) throw bad("invalid_pin");
            int more = first > 127 ? first & 127 : 0;
            if (more > 3 || next + 2 + more > der.length) throw bad("invalid_pin");
            int size = more == 0 ? first : 0;
            for (int i = 0; i < more; i++) size = size << 8 | der[next + 2 + i] & 255;
            next += 2 + more + size;
            if (next > der.length || next <= start) throw bad("invalid_pin");
        }
        try {
            StringBuilder text = new StringBuilder();
            for (byte b : MessageDigest.getInstance("SHA-256").digest(Arrays.copyOfRange(der, start, der.length)))
                text.append(Character.forDigit(b >> 4 & 15, 16)).append(Character.forDigit(b & 15, 16));
            return text.toString();
        } catch (java.security.NoSuchAlgorithmException impossible) { throw new AssertionError(impossible); }
    }
}
