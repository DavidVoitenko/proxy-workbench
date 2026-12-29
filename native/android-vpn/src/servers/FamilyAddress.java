// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.math.BigInteger;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import javax.crypto.Cipher;
import javax.crypto.Mac;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;
import org.proxyworkbench.vpn.state.Json;

/**
 * The new address of a shared server in one message for all its members, as proxy_workbench/unblock/sharing/family_address.py
 * writes it. The owner has signed it with the key of the server, and only an account that he still serves opens it. Here is
 * nothing but reading: Android has no Ed25519 before version 13, and checking a signature needs no secret.
 */
public final class FamilyAddress {
    /** The sealed file with the time of the last message of every server, see `check` and `remember`. */
    public static final String FILE = "family-v1";
    private static final String PREFIX = "PWADDR1-";
    private static final Pattern TOKEN = Pattern.compile("PWADDR1-[A-Za-z0-9_-]{150,1400}(?![A-Za-z0-9_-])"), PIN = Pattern.compile("[0-9a-f]{32}");
    private static final byte[] CONTEXT = "proxy-workbench/family-address/v1\0".getBytes(StandardCharsets.US_ASCII);
    private static final int HEAD = 17, SLOT = 16, SIGNATURE = 64, MOST = 32;

    public final String issuer;     // a short hash of the public key of the server
    public final String place;      // the new address as people write it
    public final long at;           // seconds
    /** The key of a saved server and the same server at its new address, and the way back. */
    public final Map<String, OpenNodes.Node> moved, back;

    private FamilyAddress(String issuer, String place, long at, Map<String, OpenNodes.Node> moved, Map<String, OpenNodes.Node> back) {
        this.issuer = issuer;
        this.place = place;
        this.at = at;
        this.moved = Collections.unmodifiableMap(moved);
        this.back = Collections.unmodifiableMap(back);
    }

    /** The message inside a text with other words around it, or null. */
    public static String find(String text) {
        Matcher token = TOKEN.matcher(text);
        return token.find() ? token.group() : null;
    }

    /** What the message changes in these servers. Fails unless the owner of one of them has signed it. */
    public static FamilyAddress read(String text, List<OpenNodes.Node> nodes) throws GeneralSecurityException {
        String token = find(text);
        if (token == null) throw new OpenNodes.Failure("invalid_link");
        byte[] raw;
        try { raw = Base64.getUrlDecoder().decode(token.substring(PREFIX.length())); }
        catch (IllegalArgumentException damaged) { throw new OpenNodes.Failure("invalid_link"); }
        int count = raw[HEAD - 1] & 255, start = HEAD + count * SLOT, end = raw.length - SIGNATURE;
        if (count < 1 || count > MOST || end - start < 17) throw new OpenNodes.Failure("invalid_link");
        byte[] signed = joined(CONTEXT, Arrays.copyOf(raw, end)), signature = Arrays.copyOfRange(raw, end, raw.length);
        byte[] nonce = Arrays.copyOfRange(raw, 4, 16);

        byte[] owner = null;
        for (OpenNodes.Node node : nodes) {
            byte[] key = key(node);
            if (key == null || owner != null) continue;
            if (verify(key, signed, signature)) owner = key;
        }
        if (owner == null) throw new OpenNodes.Failure("family_foreign");
        List<OpenNodes.Node> mine = new ArrayList<>();
        LinkedHashSet<String> accounts = new LinkedHashSet<>();
        for (OpenNodes.Node node : nodes) {
            byte[] key = key(node);
            if (key == null || !Arrays.equals(key, owner)) continue;
            mine.add(node);
            accounts.add(String.valueOf(node.options.get("uuid")));
        }
        byte[] body = null;
        for (String account : accounts) {
            byte[] pad = pad(account, nonce);
            for (int at = HEAD; at < start && body == null; at += SLOT) {
                byte[] secret = new byte[SLOT];
                for (int i = 0; i < SLOT; i++) secret[i] = (byte) (raw[at + i] ^ pad[i]);
                body = open(secret, nonce, raw, start, end);
            }
        }
        if (body == null) throw new OpenNodes.Failure("family_foreign"); // signed, and closed for this account: the owner has removed it

        Map<String, Object> row = Json.read(new String(body, StandardCharsets.US_ASCII));
        String server = OpenNodes.host(row.get("server")), pin = Json.string(row, "pin");
        long port = OpenNodes.port(row.get("port"));
        if (!PIN.matcher(pin).matches()) throw new OpenNodes.Failure("invalid_link");
        Map<String, OpenNodes.Node> moved = new LinkedHashMap<>(), back = new LinkedHashMap<>();
        for (OpenNodes.Node node : mine) move(node, server, port, nodes, moved, back);
        if (row.get("hysteria") != null) {
            long second = OpenNodes.port(row.get("hysteria"));
            for (OpenNodes.Node node : nodes)
                if (node.kind().equals("hysteria2") && String.valueOf(node.options.get("fingerprint")).replace(":", "").toLowerCase(Locale.ROOT).startsWith(pin))
                    move(node, server, second, nodes, moved, back);
        }
        return new FamilyAddress(hex(MessageDigest.getInstance("SHA-256").digest(owner)).substring(0, 16),
            (server.indexOf(':') < 0 ? server : "[" + server + "]") + ":" + port, ByteBuffer.wrap(raw).getInt() & 0xFFFFFFFFL, moved, back);
    }

    private static void move(OpenNodes.Node node, String server, long port, List<OpenNodes.Node> nodes,
                             Map<String, OpenNodes.Node> moved, Map<String, OpenNodes.Node> back) {
        Map<String, Object> options = new LinkedHashMap<>(node.options);
        options.put("server", server);
        options.put("port", port);
        OpenNodes.Node next = OpenNodes.Node.build(options, node.name);
        if (!next.closed()) throw new OpenNodes.Failure("invalid_server"); // never this phone or the home network
        for (OpenNodes.Node known : nodes) if (known.key.equals(next.key)) return;
        if (back.containsKey(next.key)) return;
        moved.put(node.key, next);
        back.put(next.key, node);
    }

    // ---- An old message must not lead back to an old address. The file has one line for a server: hash and seconds. ----

    public void check(String file) {
        if (last(file, issuer) > at) throw new OpenNodes.Failure("family_old");
    }

    private static long last(String file, String issuer) {
        if (file != null) for (String line : file.split("\n"))
            if (line.matches("[0-9a-f]{16} [0-9]{1,10}") && line.startsWith(issuer)) return Long.parseLong(line.substring(17));
        return 0;
    }

    public String remember(String file) {
        StringBuilder text = new StringBuilder(issuer).append(' ').append(at).append('\n');
        if (file != null) for (String line : file.split("\n")) if (!line.isEmpty() && !line.startsWith(issuer)) text.append(line).append('\n');
        return text.toString();
    }

    // ---- Keys ----

    private static byte[] key(OpenNodes.Node node) {
        Object reality = node.options.get("reality-opts");
        if (!node.kind().equals("vless") || !(reality instanceof Map)) return null;
        Object text = ((Map<?, ?>) reality).get("public-key");
        if (!(text instanceof String)) return null;
        try {
            byte[] key = Base64.getUrlDecoder().decode((String) text);
            return key.length == 32 ? key : null;
        } catch (IllegalArgumentException other) { return null; }
    }

    private static byte[] pad(String account, byte[] nonce) throws GeneralSecurityException {
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(account.getBytes(StandardCharsets.US_ASCII), "HmacSHA256"));
        mac.update(CONTEXT);
        return Arrays.copyOf(mac.doFinal(nonce), SLOT);
    }

    /** Null when this is not the key. */
    private static byte[] open(byte[] secret, byte[] nonce, byte[] raw, int start, int end) {
        try {
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.DECRYPT_MODE, new SecretKeySpec(secret, "AES"), new GCMParameterSpec(128, nonce));
            cipher.updateAAD(CONTEXT);
            cipher.updateAAD(raw, 0, start);
            return cipher.doFinal(raw, start, end - start);
        } catch (GeneralSecurityException other) { return null; }
    }

    private static byte[] joined(byte[]... parts) {
        int size = 0;
        for (byte[] part : parts) size += part.length;
        ByteBuffer all = ByteBuffer.allocate(size);
        for (byte[] part : parts) all.put(part);
        return all.array();
    }

    private static String hex(byte[] bytes) {
        StringBuilder text = new StringBuilder();
        for (byte b : bytes) text.append(Character.forDigit(b >> 4 & 15, 16)).append(Character.forDigit(b & 15, 16));
        return text.toString();
    }

    // ---- Edwards25519, RFC 8032 section 5.1. A point is {X, Y, Z, T}. Everything here is public. ----

    private static final BigInteger ONE = BigInteger.ONE, ZERO = BigInteger.ZERO, TWO = BigInteger.valueOf(2),
        P = ONE.shiftLeft(255).subtract(BigInteger.valueOf(19)), Q = ONE.shiftLeft(252).add(new BigInteger("27742317777372353535851937790883648493")),
        D = BigInteger.valueOf(-121665).multiply(BigInteger.valueOf(121666).modInverse(P)).mod(P), ROOT = TWO.modPow(P.subtract(ONE).shiftRight(2), P),
        X = new BigInteger("15112221349535400772501151409588531511454012693041857206046113283949847762202"),
        Y = BigInteger.valueOf(4).multiply(BigInteger.valueOf(5).modInverse(P)).mod(P);
    private static final BigInteger[] BASE = {X, Y, ONE, X.multiply(Y).mod(P)};

    private static BigInteger[] add(BigInteger[] a, BigInteger[] b) {
        BigInteger first = a[1].subtract(a[0]).multiply(b[1].subtract(b[0])).mod(P), second = a[1].add(a[0]).multiply(b[1].add(b[0])).mod(P);
        BigInteger third = TWO.multiply(D).multiply(a[3]).mod(P).multiply(b[3]).mod(P), fourth = TWO.multiply(a[2]).multiply(b[2]).mod(P);
        BigInteger e = second.subtract(first), f = fourth.subtract(third), g = fourth.add(third), h = second.add(first);
        return new BigInteger[]{e.multiply(f).mod(P), g.multiply(h).mod(P), f.multiply(g).mod(P), e.multiply(h).mod(P)};
    }

    private static BigInteger[] times(BigInteger[] point, BigInteger number) {
        BigInteger[] result = {ZERO, ONE, ONE, ZERO};
        for (int i = number.bitLength() - 1; i >= 0; i--) {
            result = add(result, result);
            if (number.testBit(i)) result = add(result, point);
        }
        return result;
    }

    /** The first number of the array is the lowest one. */
    private static BigInteger little(byte[] bytes) {
        byte[] turned = new byte[bytes.length];
        for (int i = 0; i < bytes.length; i++) turned[i] = bytes[bytes.length - 1 - i];
        return new BigInteger(1, turned);
    }

    private static byte[] little(BigInteger number) {
        byte[] big = number.toByteArray(), result = new byte[32];
        for (int i = 0; i < 32 && i < big.length; i++) result[i] = big[big.length - 1 - i];
        return result;
    }

    /** XEdDSA: the X25519 key of the server stands for the point of Ed25519 with an even x. */
    static boolean verify(byte[] key, byte[] message, byte[] signature) throws GeneralSecurityException {
        BigInteger u = little(key).clearBit(255);
        if (signature.length != SIGNATURE || u.compareTo(P.subtract(ONE)) >= 0) return false;
        BigInteger y = u.subtract(ONE).multiply(u.add(ONE).modInverse(P)).mod(P), square = y.multiply(y).mod(P);
        BigInteger wanted = square.subtract(ONE).multiply(D.multiply(square).add(ONE).modInverse(P)).mod(P);
        BigInteger x = wanted.modPow(P.add(BigInteger.valueOf(3)).shiftRight(3), P);
        if (!x.multiply(x).mod(P).equals(wanted)) x = x.multiply(ROOT).mod(P);
        if (!x.multiply(x).mod(P).equals(wanted)) return false; // no such point
        if (!x.testBit(0)) x = P.subtract(x).mod(P); // the other one of the two, because it is subtracted below
        byte[] point = Arrays.copyOf(signature, 32);
        BigInteger s = little(Arrays.copyOfRange(signature, 32, 64));
        if (s.compareTo(Q) >= 0) return false;
        BigInteger h = little(MessageDigest.getInstance("SHA-512").digest(joined(point, little(y), message))).mod(Q);
        BigInteger[] sum = add(times(BASE, s), times(new BigInteger[]{x, y, ONE, x.multiply(y).mod(P)}, h));
        BigInteger scale = sum[2].modInverse(P), left = sum[0].multiply(scale).mod(P), up = sum[1].multiply(scale).mod(P);
        return MessageDigest.isEqual(little(left.testBit(0) ? up.setBit(255) : up), point);
    }
}
