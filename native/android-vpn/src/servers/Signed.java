// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.math.BigInteger;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Arrays;

/**
 * Whether the project has signed something: Ed25519 of RFC 8032, only the check and never a signature. Android itself knows
 * it since version 13, and this app also runs on 8. Everything here is public, so the time it takes tells nobody anything.
 *
 * The same keys stand in engine/signed.go and in proxy_workbench/unblock/nodes/signed_list.py. Each kind of text begins with
 * other words, so a list of servers never passes for a program.
 */
public final class Signed {
    /** Whoever signs has the first. The second lies apart, for the day when the first is lost. */
    static final String[] KEYS = {"5c17fd1c5b7dd65399b428a45fb2413a8f8482d8c7f8febe8c2016ab551586b9",
        "0f5715a28186e765c98cbfc10b465622171488831e56ac52f8fb87f9614f96dc"};
    /** A test on the JVM puts its own here. */
    public static volatile String[] keys = KEYS;

    private static final BigInteger ONE = BigInteger.ONE, TWO = BigInteger.valueOf(2),
        P = TWO.pow(255).subtract(BigInteger.valueOf(19)),
        L = TWO.pow(252).add(new BigInteger("27742317777372353535851937790883648493")),
        D = BigInteger.valueOf(-121665).multiply(BigInteger.valueOf(121666).modInverse(P)).mod(P),
        ROOT = TWO.modPow(P.subtract(ONE).shiftRight(2), P);
    private static final BigInteger[] ZERO = {BigInteger.ZERO, ONE, ONE, BigInteger.ZERO};
    private static final BigInteger[] BASE = point(number(hex("5866666666666666666666666666666666666666666666666666666666666666"), 32), false);

    private Signed() { }

    static byte[] hex(String text) {
        byte[] result = new byte[text.length() / 2];
        for (int i = 0; i < result.length; i++) result[i] = (byte) Integer.parseInt(text.substring(2 * i, 2 * i + 2), 16);
        return result;
    }

    /** The first bytes as a number, the smallest digit first. */
    private static BigInteger number(byte[] bytes, int size) {
        byte[] turned = new byte[size];
        for (int i = 0; i < size; i++) turned[i] = bytes[size - 1 - i];
        return new BigInteger(1, turned);
    }

    /** The point with this height, or null when the curve has none. As X, Y, Z and T = XY/Z. */
    private static BigInteger[] point(BigInteger y, boolean odd) {
        if (y.compareTo(P) >= 0) return null;
        BigInteger square = y.multiply(y).mod(P), wanted = square.subtract(ONE).multiply(D.multiply(square).add(ONE).modInverse(P)).mod(P);
        BigInteger x = wanted.modPow(P.add(BigInteger.valueOf(3)).shiftRight(3), P);
        if (!x.multiply(x).mod(P).equals(wanted)) x = x.multiply(ROOT).mod(P);
        if (!x.multiply(x).mod(P).equals(wanted) || x.signum() == 0 && odd) return null;
        if (x.testBit(0) != odd) x = P.subtract(x);
        return new BigInteger[]{x, y, ONE, x.multiply(y).mod(P)};
    }

    private static BigInteger[] add(BigInteger[] a, BigInteger[] b) {
        BigInteger low = a[1].subtract(a[0]).multiply(b[1].subtract(b[0])).mod(P), high = a[1].add(a[0]).multiply(b[1].add(b[0])).mod(P),
            c = a[3].multiply(b[3]).mod(P).multiply(D).shiftLeft(1).mod(P), d = a[2].multiply(b[2]).shiftLeft(1).mod(P),
            e = high.subtract(low), f = d.subtract(c), g = d.add(c), h = high.add(low);
        return new BigInteger[]{e.multiply(f).mod(P), g.multiply(h).mod(P), f.multiply(g).mod(P), e.multiply(h).mod(P)};
    }

    static boolean verify(byte[] key, byte[] message, byte[] signature) {
        if (key.length != 32 || signature.length != 64) return false;
        BigInteger s = number(Arrays.copyOfRange(signature, 32, 64), 32), y = number(key, 32).clearBit(255);
        BigInteger[] signer = point(y, (key[31] & 0x80) != 0);
        if (signer == null || s.compareTo(L) >= 0) return false;
        byte[] hash;
        try {
            MessageDigest sha = MessageDigest.getInstance("SHA-512");
            sha.update(signature, 0, 32);
            sha.update(key);
            hash = sha.digest(message);
        } catch (NoSuchAlgorithmException impossible) { throw new AssertionError(impossible); }
        BigInteger h = number(hash, 64).mod(L);
        BigInteger[] less = {P.subtract(signer[0]).mod(P), signer[1], ONE, P.subtract(signer[3]).mod(P)}, both = add(BASE, less), sum = ZERO;
        for (int bit = 252; bit >= 0; bit--) {
            sum = add(sum, sum);
            boolean first = s.testBit(bit), second = h.testBit(bit);
            if (first || second) sum = add(sum, first && second ? both : first ? BASE : less);
        }
        BigInteger inverse = sum[2].modInverse(P), x = sum[0].multiply(inverse).mod(P), height = sum[1].multiply(inverse).mod(P);
        byte[] expected = new byte[32];
        for (int i = 0; i < 32; i++) expected[i] = height.shiftRight(8 * i).byteValue();
        if (x.testBit(0)) expected[31] |= (byte) 0x80;
        return MessageDigest.isEqual(expected, Arrays.copyOf(signature, 32));
    }

    /** Whether text is a 64-character lowercase hexadecimal Ed25519 public key (and not a placeholder). */
    public static boolean isHexKey(String text) {
        return text != null && text.matches("[0-9a-f]{64}");
    }

    /** Whether one of `publicKeys` has signed `message` after these words. Placeholders never match. */
    public static boolean ours(String[] publicKeys, byte[] words, byte[] message, byte[] signature) {
        if (publicKeys == null) return false;
        byte[] whole = Arrays.copyOf(words, words.length + message.length);
        System.arraycopy(message, 0, whole, words.length, message.length);
        for (String key : publicKeys) if (isHexKey(key) && verify(hex(key), whole, signature)) return true;
        return false;
    }

    /** Whether one of the server-list keys of the project has signed `message` after these words. */
    public static boolean ours(byte[] words, byte[] message, byte[] signature) {
        return ours(keys, words, message, signature);
    }
}
