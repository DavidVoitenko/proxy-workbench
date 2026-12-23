// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.qr;

import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import org.proxyworkbench.vpn.servers.OpenNodes;

/**
 * QR codes, ISO/IEC 18004: what both directions share, and drawing. QrReader finds a code in a picture.
 * Android has no reader of its own without Google services, and the phones of our readers may have none.
 */
public final class Qr {
    static final int LOW = 0, MEDIUM = 1, QUARTILE = 2, HIGH = 3;
    private static final String[] CHECKS = { // error correction bytes in one block, by version
        "7 10 15 20 26 18 20 24 30 18 20 24 26 30 22 24 28 30 28 28 28 28 30 30 26 28 30 30 30 30 30 30 30 30 30 30 30 30 30 30",
        "10 16 26 18 24 16 18 22 22 26 30 22 22 24 24 28 28 26 26 26 26 28 28 28 28 28 28 28 28 28 28 28 28 28 28 28 28 28 28 28",
        "13 22 18 26 18 24 18 22 20 24 28 26 24 20 30 24 28 28 26 30 28 30 30 30 30 28 30 30 30 30 30 30 30 30 30 30 30 30 30 30",
        "17 28 22 16 22 28 26 26 24 28 24 28 22 24 24 30 28 28 26 28 30 24 30 30 30 30 30 30 30 30 30 30 30 30 30 30 30 30 30 30"};
    private static final String[] BLOCKS = {
        "1 1 1 1 1 2 2 2 2 4 4 4 4 4 6 6 6 6 7 8 8 9 9 10 12 12 12 13 14 15 16 17 18 19 19 20 21 22 24 25",
        "1 1 1 2 2 4 4 4 5 5 5 8 9 9 10 10 11 13 14 16 17 17 18 20 21 23 25 26 28 29 31 33 35 37 38 40 43 45 47 49",
        "1 1 2 2 4 4 6 6 8 8 8 10 12 16 12 17 16 18 21 20 23 23 25 27 29 34 34 35 38 40 43 45 48 51 53 56 59 62 65 68",
        "1 1 2 4 4 4 5 6 8 8 11 11 16 16 18 16 19 21 25 25 25 34 30 32 35 37 40 42 45 48 51 54 57 60 63 66 70 74 77 81"};
    /** The two format bits of a level are not in the order of strength. */
    private static final int[] LEVEL_BITS = {1, 0, 3, 2};

    static final int[] EXP = new int[512], LOG = new int[256];
    static {
        for (int i = 0, value = 1; i < 255; i++, value = value << 1 ^ (value > 127 ? 0x11d : 0)) {
            EXP[i] = EXP[i + 255] = value;
            LOG[value] = i;
        }
    }

    private Qr() { }

    static int multiply(int a, int b) { return a == 0 || b == 0 ? 0 : EXP[LOG[a] + LOG[b]]; }

    private static int entry(String[] table, int level, int version) { return Integer.parseInt(table[level].split(" ")[version - 1]); }
    static int checks(int level, int version) { return entry(CHECKS, level, version); }
    static int blocks(int level, int version) { return entry(BLOCKS, level, version); }

    /** Bytes of data and correction together. */
    static int bytes(int version) {
        int bits = (16 * version + 128) * version + 64;
        if (version > 1) {
            int marks = version / 7 + 2;
            bits -= (25 * marks - 10) * marks - 55;
            if (version > 6) bits -= 36;
        }
        return bits / 8;
    }

    static int capacity(int level, int version) { return bytes(version) - checks(level, version) * blocks(level, version); }

    static int[] alignment(int version) {
        if (version == 1) return new int[0];
        int count = version / 7 + 2, step = version == 32 ? 26 : (version * 4 + count * 2 + 1) / (count * 2 - 2) * 2;
        int[] places = new int[count];
        places[0] = 6;
        for (int i = count - 1, at = version * 4 + 10; i > 0; i--, at -= step) places[i] = at;
        return places;
    }

    /** Modules that carry no data: patterns, format and version. */
    static boolean[][] reserved(int version) {
        int size = version * 4 + 17;
        boolean[][] used = new boolean[size][size];
        for (int y = 0; y < size; y++) for (int x = 0; x < size; x++)
            used[y][x] = x == 6 || y == 6 || x < 9 && y < 9 || x < 9 && y >= size - 8 || x >= size - 8 && y < 9
                || version > 6 && (x < 6 && y >= size - 11 || y < 6 && x >= size - 11);
        int[] marks = alignment(version);
        for (int a : marks) for (int b : marks) {
            if (a == 6 && b == 6 || a == 6 && b == size - 7 || a == size - 7 && b == 6) continue;
            for (int y = a - 2; y <= a + 2; y++) for (int x = b - 2; x <= b + 2; x++) used[y][x] = true;
        }
        return used;
    }

    static boolean masked(int mask, int x, int y) {
        switch (mask) {
            case 0: return (x + y) % 2 == 0;
            case 1: return y % 2 == 0;
            case 2: return x % 3 == 0;
            case 3: return (x + y) % 3 == 0;
            case 4: return (x / 3 + y / 2) % 2 == 0;
            case 5: return x * y % 2 + x * y % 3 == 0;
            case 6: return (x * y % 2 + x * y % 3) % 2 == 0;
            default: return ((x + y) % 2 + x * y % 3) % 2 == 0;
        }
    }

    static int format(int level, int mask) {
        int data = LEVEL_BITS[level] << 3 | mask, rest = data;
        for (int i = 0; i < 10; i++) rest = rest << 1 ^ (rest >> 9) * 0x537;
        return (data << 10 | rest) ^ 0x5412;
    }

    /** Places of the 15 format bits, the lowest first. Each bit is written twice. */
    static int[][] formatPlaces(int size, boolean second) {
        int[][] places = new int[15][];
        for (int i = 0; i < 15; i++) {
            if (second) places[i] = i < 8 ? new int[]{size - 1 - i, 8} : new int[]{8, size - 15 + i};
            else places[i] = i < 6 ? new int[]{8, i} : i < 8 ? new int[]{8, i + 1} : i == 8 ? new int[]{7, 8} : new int[]{14 - i, 8};
        }
        return places;
    }

    interface Visit { void at(int x, int y); }

    /** Data modules in the order of their bits: pairs of columns from the right, up and down. */
    static void walk(int version, Visit visit) {
        int size = version * 4 + 17;
        boolean[][] used = reserved(version);
        for (int right = size - 1; right > 0; right -= 2) {
            if (right == 6) right = 5;
            for (int step = 0; step < size; step++) {
                int y = (right + 1 & 2) == 0 ? size - 1 - step : step;
                for (int x = right; x > right - 2; x--) if (!used[y][x]) visit.at(x, y);
            }
        }
    }

    // ---- Drawing ----

    /** The smallest version with this level, or 0 when the text is too long. */
    private static int version(int length, int level) {
        for (int version = 1; version <= 40; version++)
            if (12 + (version > 9 ? 8 : 0) + length * 8 <= capacity(level, version) * 8) return version;
        return 0;
    }

    /** A code of more than 25 versions has modules too small for an old camera. */
    public static boolean fits(String text) {
        int version = version(text.getBytes(StandardCharsets.UTF_8).length, MEDIUM);
        return version > 0 && version <= 25;
    }

    /** Dark modules [y][x] without the white border. Draw at least four white modules around them. */
    public static boolean[][] draw(String text) { return draw(text, MEDIUM, -1); }

    static boolean[][] draw(String text, int level, int fixedMask) {
        byte[] raw = text.getBytes(StandardCharsets.UTF_8);
        int version = version(raw.length, level);
        if (version == 0) throw new OpenNodes.Failure("too_large_for_qr");
        byte[] stream = interleave(fill(raw, level, version), level, version);
        int size = version * 4 + 17;
        boolean[][] plain = new boolean[size][size], used = reserved(version);
        for (int[] corner : new int[][]{{3, 3}, {size - 4, 3}, {3, size - 4}})
            for (int y = -3; y <= 3; y++) for (int x = -3; x <= 3; x++) {
                int ring = Math.max(Math.abs(x), Math.abs(y));
                plain[corner[1] + y][corner[0] + x] = ring != 2;
            }
        int[] marks = alignment(version);
        for (int a : marks) for (int b : marks) {
            if (a == 6 && b == 6 || a == 6 && b == size - 7 || a == size - 7 && b == 6) continue;
            for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) plain[a + y][b + x] = Math.max(Math.abs(x), Math.abs(y)) != 1;
        }
        for (int i = 8; i < size - 8; i++) plain[6][i] = plain[i][6] = i % 2 == 0;
        if (version > 6) {
            int rest = version;
            for (int i = 0; i < 12; i++) rest = rest << 1 ^ (rest >> 11) * 0x1f25;
            int bits = version << 12 | rest;
            for (int i = 0; i < 18; i++) plain[i / 3][size - 11 + i % 3] = plain[size - 11 + i % 3][i / 3] = (bits >> i & 1) == 1;
        }
        int[] at = {0};
        walk(version, (x, y) -> {
            int bit = at[0]++;
            plain[y][x] = bit < stream.length * 8 && (stream[bit / 8] >> 7 - bit % 8 & 1) == 1;
        });
        boolean[][] best = null;
        int lowest = Integer.MAX_VALUE;
        for (int mask = 0; mask < 8; mask++) {
            if (fixedMask >= 0 && mask != fixedMask) continue;
            boolean[][] code = new boolean[size][];
            for (int y = 0; y < size; y++) {
                code[y] = plain[y].clone();
                for (int x = 0; x < size; x++) if (!used[y][x]) code[y][x] ^= masked(mask, x, y);
            }
            int bits = format(level, mask);
            for (boolean second : new boolean[]{false, true}) {
                int[][] places = formatPlaces(size, second);
                for (int i = 0; i < 15; i++) code[places[i][1]][places[i][0]] = (bits >> i & 1) == 1;
            }
            code[size - 8][8] = true;
            int score = penalty(code);
            if (score < lowest) {
                lowest = score;
                best = code;
            }
        }
        return best;
    }

    private static byte[] fill(byte[] raw, int level, int version) {
        byte[] data = new byte[capacity(level, version)];
        int[] at = {0};
        append(data, at, 4, 4);
        append(data, at, raw.length, version > 9 ? 16 : 8);
        for (byte b : raw) append(data, at, b & 255, 8);
        at[0] = Math.min(data.length * 8, at[0] + 4 + 7 & ~7);
        for (int i = at[0] / 8, pad = 0xec; i < data.length; i++, pad ^= 0xec ^ 0x11) data[i] = (byte) pad;
        return data;
    }

    private static void append(byte[] data, int[] at, int value, int bits) {
        for (int i = bits - 1; i >= 0; i--, at[0]++) if ((value >> i & 1) == 1) data[at[0] / 8] |= (byte) (128 >> at[0] % 8);
    }

    private static byte[] interleave(byte[] data, int level, int version) {
        int count = blocks(level, version), checks = checks(level, version), total = bytes(version);
        int shorter = count - total % count, size = total / count - checks;
        byte[][] blocks = new byte[count][], sums = new byte[count][];
        for (int i = 0, from = 0; i < count; i++) {
            int length = size + (i < shorter ? 0 : 1);
            blocks[i] = Arrays.copyOfRange(data, from, from += length);
            sums[i] = correction(blocks[i], checks);
        }
        byte[] result = new byte[total];
        int at = 0;
        for (int i = 0; i <= size; i++) for (byte[] block : blocks) if (i < block.length) result[at++] = block[i];
        for (int i = 0; i < checks; i++) for (byte[] sum : sums) result[at++] = sum[i];
        return result;
    }

    private static byte[] correction(byte[] data, int size) {
        int[] divisor = new int[size]; // without the leading one, the highest power first
        divisor[size - 1] = 1;
        for (int i = 0; i < size; i++) for (int j = 0; j < size; j++)
            divisor[j] = multiply(divisor[j], EXP[i]) ^ (j + 1 < size ? divisor[j + 1] : 0);
        int[] rest = new int[size];
        for (byte b : data) {
            int factor = (b & 255) ^ rest[0];
            for (int j = 0; j < size; j++) rest[j] = (j + 1 < size ? rest[j + 1] : 0) ^ multiply(divisor[j], factor);
        }
        byte[] result = new byte[size];
        for (int i = 0; i < size; i++) result[i] = (byte) rest[i];
        return result;
    }

    /** Rules 1 to 4 of the standard. A low score is easy to read. */
    private static int penalty(boolean[][] code) {
        int size = code.length, score = 0, dark = 0;
        for (int turn = 0; turn < 2; turn++) for (int y = 0; y < size; y++) {
            int run = 0, history = 0;
            for (int x = 0; x < size; x++) {
                boolean now = turn == 0 ? code[y][x] : code[x][y];
                run = x > 0 && now == (turn == 0 ? code[y][x - 1] : code[x - 1][y]) ? run + 1 : 1;
                if (run == 5) score += 3;
                else if (run > 5) score++;
                history = history << 1 & 0x7ff | (now ? 1 : 0);
                if (x >= 10 && (history == 0x5d0 || history == 0x05d)) score += 40;
                if (turn == 0 && now) dark++;
                if (turn == 0 && x > 0 && y > 0 && now == code[y][x - 1] && now == code[y - 1][x] && now == code[y - 1][x - 1]) score += 3;
            }
        }
        return score + Math.abs(dark * 20 - size * size * 10) / (size * size) * 10;
    }

    // ---- Reading the modules ----

    /** The text of a complete grid of modules, or null. */
    static String text(boolean[][] code) {
        String text = decode(code);
        if (text != null) return text;
        boolean[][] mirrored = new boolean[code.length][code.length]; // seen from behind or by a front camera
        for (int y = 0; y < code.length; y++) for (int x = 0; x < code.length; x++) mirrored[x][y] = code[y][x];
        return decode(mirrored);
    }

    private static String decode(boolean[][] code) {
        int size = code.length, version = (size - 17) / 4, best = 4, level = -1, mask = 0;
        if (version < 1 || version > 40 || size != version * 4 + 17) return null;
        for (boolean second : new boolean[]{false, true}) {
            int found = 0;
            int[][] places = formatPlaces(size, second);
            for (int i = 0; i < 15; i++) if (code[places[i][1]][places[i][0]]) found |= 1 << i;
            for (int l = 0; l < 4; l++) for (int m = 0; m < 8; m++) {
                int errors = Integer.bitCount(found ^ format(l, m));
                if (errors < best) {
                    best = errors;
                    level = l;
                    mask = m;
                }
            }
        }
        if (level < 0) return null;
        byte[] stream = new byte[bytes(version)];
        int[] at = {0};
        int chosen = mask;
        walk(version, (x, y) -> {
            int bit = at[0]++;
            if (bit < stream.length * 8 && code[y][x] != masked(chosen, x, y)) stream[bit / 8] |= (byte) (128 >> bit % 8);
        });
        byte[] data = collect(stream, level, version);
        return data == null ? null : segments(data, version);
    }

    private static byte[] collect(byte[] stream, int level, int version) {
        int count = blocks(level, version), checks = checks(level, version), shorter = count - stream.length % count,
            size = stream.length / count - checks;
        int[][] blocks = new int[count][];
        for (int i = 0; i < count; i++) blocks[i] = new int[size + (i < shorter ? 0 : 1) + checks];
        int at = 0;
        for (int i = 0; i <= size; i++) for (int[] block : blocks) if (i < block.length - checks) block[i] = stream[at++] & 255;
        for (int i = 0; i < checks; i++) for (int[] block : blocks) block[block.length - checks + i] = stream[at++] & 255;
        byte[] data = new byte[capacity(level, version)];
        at = 0;
        for (int[] block : blocks) {
            if (!repair(block, checks)) return null;
            for (int i = 0; i < block.length - checks; i++) data[at++] = (byte) block[i];
        }
        return data;
    }

    /** Reed-Solomon correction with the algorithm of Berlekamp and Massey. False when too much is lost. */
    static boolean repair(int[] block, int checks) {
        int[] signs = new int[checks];
        boolean clean = true;
        for (int i = 0; i < checks; i++) {
            for (int value : block) signs[i] = multiply(signs[i], EXP[i]) ^ value;
            clean &= signs[i] == 0;
        }
        if (clean) return true;
        int[] locator = new int[checks + 1], before = new int[checks + 1];
        locator[0] = before[0] = 1;
        int errors = 0, shift = 1, last = 1;
        for (int n = 0; n < checks; n++) {
            int gap = signs[n];
            for (int i = 1; i <= errors; i++) gap ^= multiply(locator[i], signs[n - i]);
            if (gap == 0) {
                shift++;
                continue;
            }
            int[] copy = locator.clone();
            int factor = multiply(gap, EXP[255 - LOG[last]]);
            for (int i = 0; i + shift <= checks; i++) locator[i + shift] ^= multiply(factor, before[i]);
            if (2 * errors <= n) {
                errors = n + 1 - errors;
                before = copy;
                last = gap;
                shift = 1;
            } else {
                shift++;
            }
        }
        if (errors * 2 > checks) return false;
        int found = 0;
        for (int place = 0; place < block.length; place++) {
            int power = block.length - 1 - place, inverse = (255 - power) % 255, value = 0, slope = 0, top = 0;
            for (int i = 0; i <= errors; i++) {
                int term = multiply(locator[i], EXP[inverse * i % 255]);
                value ^= term;
                if (i % 2 == 1) slope ^= term;
            }
            if (value != 0) continue;
            for (int i = 0; i < errors; i++) { // the value of the error polynomial, Forney
                int sum = 0;
                for (int j = 0; j <= i; j++) sum ^= multiply(locator[j], signs[i - j]);
                top ^= multiply(sum, EXP[inverse * i % 255]);
            }
            if (slope == 0) return false;
            // The first root is one, so a power of the place stays in the numerator, and slope holds it already.
            block[place] ^= multiply(top, EXP[255 - LOG[slope]]);
            found++;
        }
        if (found != errors) return false;
        for (int i = 0; i < checks; i++) {
            int sign = 0;
            for (int value : block) sign = multiply(sign, EXP[i]) ^ value;
            if (sign != 0) return false;
        }
        return true;
    }

    private static final class Bits {
        private final byte[] data;
        private int at;
        Bits(byte[] data) { this.data = data; }
        int left() { return data.length * 8 - at; }
        int take(int count) {
            int value = 0;
            for (int i = 0; i < count; i++, at++) value = value << 1 | data[at / 8] >> 7 - at % 8 & 1;
            return value;
        }
    }

    private static final String LETTERS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:";

    private static String segments(byte[] data, int version) {
        Bits bits = new Bits(data);
        List<Byte> result = new ArrayList<>();
        int large = version > 26 ? 2 : version > 9 ? 1 : 0;
        while (bits.left() >= 4) {
            int mode = bits.take(4);
            if (mode == 0) break;
            if (mode == 7) { // the name of an encoding: what this app reads is always UTF-8
                if (bits.left() < 8) return null;
                int first = bits.take(8), more = first < 128 ? 0 : first < 192 ? 8 : 16;
                if (bits.left() < more) return null;
                bits.take(more);
                continue;
            }
            int width = mode == 1 ? 10 + 2 * large : mode == 2 ? 9 + 2 * large : mode == 4 ? large == 0 ? 8 : 16 : 0;
            if (width == 0 || bits.left() < width) return null;
            int count = bits.take(width);
            if (mode == 4) {
                if (bits.left() < count * 8) return null;
                for (int i = 0; i < count; i++) result.add((byte) bits.take(8));
            } else if (mode == 2) {
                for (; count > 0; count -= 2) {
                    if (bits.left() < (count > 1 ? 11 : 6)) return null;
                    int pair = bits.take(count > 1 ? 11 : 6);
                    if (pair >= (count > 1 ? 45 * 45 : 45)) return null;
                    if (count > 1) result.add((byte) LETTERS.charAt(pair / 45));
                    result.add((byte) LETTERS.charAt(pair % 45));
                }
            } else {
                for (; count > 0; count -= 3) {
                    int size = Math.min(3, count), need = size * 3 + 1;
                    if (bits.left() < need) return null;
                    String digits = String.valueOf(bits.take(need));
                    if (digits.length() > size) return null;
                    for (int i = digits.length(); i < size; i++) result.add((byte) '0');
                    for (char c : digits.toCharArray()) result.add((byte) c);
                }
            }
        }
        byte[] raw = new byte[result.size()];
        for (int i = 0; i < raw.length; i++) raw[i] = result.get(i);
        if (raw.length == 0) return null;
        try { return StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(raw)).toString(); }
        catch (CharacterCodingException old) { return new String(raw, StandardCharsets.ISO_8859_1); }
    }
}
