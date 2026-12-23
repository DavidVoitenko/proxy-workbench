// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.qr;

import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.List;
import java.util.Locale;
import java.util.TreeMap;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.zip.CRC32;
import java.util.zip.DataFormatException;
import java.util.zip.Deflater;
import java.util.zip.Inflater;
import org.proxyworkbench.vpn.servers.OpenNodes;

/**
 * Keys in a series of QR codes, qr_chunks and join_chunks of proxy_workbench/unblock/sharing/handoff.py:
 * PWQ1/(set)/(number)/(total)/(checksum)/(data). Codes may be scanned in any order and twice.
 */
public final class QrSeries {
    public static final int MAX = 16 << 10, SIZE = 240; // the size of one part is read from a screen without trouble
    private static final int MAX_PARTS = 200, MAX_RAW = MAX + 64;
    private static final Pattern CODE = Pattern.compile("(PWQ(1|M1)/([0-9a-f]{16})/([1-9][0-9]{0,2})/([1-9][0-9]{0,2})/)([0-9a-f]{8})/([A-Za-z0-9_-]+)");

    /** What a scanned code changed. */
    public enum Seen { NEW, AGAIN, DAMAGED, OTHER_SERIES, NEWER_VERSION, NOT_A_PART }

    private final TreeMap<Integer, byte[]> parts = new TreeMap<>();
    private String ident;
    private String kind;
    private int total;
    private int received;

    private static OpenNodes.Failure bad(String code) { return new OpenNodes.Failure(code); }

    public static boolean recognized(String text) { return text.trim().startsWith("PWQ"); }

    public boolean isMove() { return "M1".equals(kind); }
    public int total() { return total; }
    public int have() { return parts.size(); }
    public boolean complete() { return total > 0 && parts.size() == total; }

    /** Numbers to show: "codes 3 and 5 are left". */
    public List<Integer> missing() {
        List<Integer> result = new ArrayList<>();
        for (int number = 1; number <= total; number++) if (!parts.containsKey(number)) result.add(number);
        return result;
    }

    public Seen add(String text) {
        text = text.trim();
        if (!text.startsWith("PWQ")) return Seen.NOT_A_PART;
        if (!text.startsWith("PWQ1/") && !text.startsWith("PWQM1/")) return Seen.NEWER_VERSION;
        Matcher code = CODE.matcher(text);
        byte[] part;
        try {
            if (!code.matches() || !checksum(code.group(1) + code.group(7)).equals(code.group(6))) return Seen.DAMAGED;
            part = Base64.getUrlDecoder().decode(code.group(7));
        } catch (IllegalArgumentException broken) {
            return Seen.DAMAGED;
        }
        String tag = code.group(2), id = code.group(3);
        int number = Integer.parseInt(code.group(4)), count = Integer.parseInt(code.group(5));
        if (number > count || count > MAX_PARTS || part.length == 0 || part.length > MAX_RAW) return Seen.DAMAGED;
        if (ident != null && (!tag.equals(kind) || !ident.equals(id) || total != count)) return Seen.OTHER_SERIES;
        byte[] known = parts.get(number);
        if (known != null) return Arrays.equals(known, part) ? Seen.AGAIN : Seen.OTHER_SERIES;
        if (received + part.length > MAX_RAW) return Seen.DAMAGED;
        kind = tag;
        ident = id;
        total = count;
        parts.put(number, part);
        received += part.length;
        return Seen.NEW;
    }

    /** The joined bytes: the text of pool version 2, or a protected pool.pwb. */
    public byte[] join() {
        if (!complete()) throw bad("chunks_missing");
        ByteArrayOutputStream body = new ByteArrayOutputStream();
        for (byte[] part : parts.values()) body.write(part, 0, part.length);
        byte[] raw = body.toByteArray();
        if (raw.length == 0 || (raw[0] != 'r' && raw[0] != 'z')) throw bad("chunk_damaged");
        byte[] data = Arrays.copyOfRange(raw, 1, raw.length);
        if (raw[0] == 'z') data = inflate(data);
        if (data.length == 0 || data.length > MAX || !name(data).equals(ident)) throw bad("chunk_damaged");
        return data;
    }

    private static byte[] inflate(byte[] packed) {
        Inflater inflater = new Inflater();
        try {
            inflater.setInput(packed);
            byte[] data = new byte[MAX + 1];
            int size = 0;
            while (size < data.length && !inflater.finished()) {
                int count = inflater.inflate(data, size, data.length - size);
                if (count == 0 && (inflater.needsInput() || inflater.needsDictionary())) break;
                size += count;
            }
            return Arrays.copyOf(data, size);
        } catch (DataFormatException broken) {
            throw bad("chunk_damaged");
        } finally {
            inflater.end();
        }
    }

    /** Texts for codes on the screen of this phone. */
    public static List<String> split(byte[] data) { return split(data, "1"); }

    /** Texts for a phone move bundle (PWQM1). Older apps refuse it immediately as newer version. */
    public static List<String> splitMove(byte[] data) { return split(data, "M1"); }

    private static List<String> split(byte[] data, String tag) {
        if (data.length == 0 || data.length > MAX) throw bad(data.length == 0 ? "nothing_to_share" : "too_large_for_qr");
        Deflater deflater = new Deflater(9);
        deflater.setInput(data);
        deflater.finish();
        byte[] packed = new byte[data.length + 64];
        int size = deflater.deflate(packed);
        boolean smaller = deflater.finished() && size < data.length;
        deflater.end();
        byte[] body = new byte[1 + (smaller ? size : data.length)];
        body[0] = (byte) (smaller ? 'z' : 'r');
        System.arraycopy(smaller ? packed : data, 0, body, 1, body.length - 1);
        int count = (body.length + SIZE - 1) / SIZE;
        List<String> codes = new ArrayList<>();
        for (int number = 1; number <= count; number++) {
            String head = "PWQ" + tag + "/" + name(data) + "/" + number + "/" + count + "/", text = Base64.getUrlEncoder().withoutPadding()
                .encodeToString(Arrays.copyOfRange(body, (number - 1) * SIZE, Math.min(body.length, number * SIZE)));
            codes.add(head + checksum(head + text) + "/" + text);
        }
        return codes;
    }

    private static String checksum(String text) {
        CRC32 sum = new CRC32();
        byte[] raw = text.getBytes(StandardCharsets.US_ASCII);
        sum.update(raw, 0, raw.length);
        return String.format(Locale.ROOT, "%08x", sum.getValue());
    }

    private static String name(byte[] data) {
        try {
            byte[] hash = MessageDigest.getInstance("SHA-256").digest(data);
            StringBuilder text = new StringBuilder();
            for (int i = 0; i < 8; i++) text.append(String.format(Locale.ROOT, "%02x", hash[i]));
            return text.toString();
        } catch (GeneralSecurityException impossible) {
            throw new AssertionError(impossible);
        }
    }
}
