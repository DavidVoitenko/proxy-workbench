// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.function.Predicate;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.zip.DeflaterOutputStream;
import java.util.zip.InflaterInputStream;
import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.OpenLinks;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Json;

/**
 * All servers of the public lists, put in order by the country that their titles claim. A title is only what somebody
 * says: it decides who is asked first, and the country counts when a check through the server has seen it.
 *
 * In memory stay a few numbers for every country. The servers themselves stay in one file as text, a sealed block for
 * every country, so a page or a search never holds ten thousand of them. No Android here.
 */
public final class Atlas {
    /** The block of servers whose titles say nothing about a country. */
    static final String NOWHERE = "";
    /** Of one list. The longest one has more than a megabyte. */
    static final int LIST_BYTES = 2 << 20;
    private static final int MAX_SERVERS = 20_000, MAX_LINE = 4096, IV = 12, TAG = 128;
    public static final Atlas EMPTY = new Atlas(0, new byte[16], Collections.emptyMap());

    /** Reads a piece of the file behind its head. */
    public interface Body { byte[] read(int offset, int length) throws IOException; }

    public final long at;                          // when the lists were read, in milliseconds
    private final byte[] key;               // of the blocks. The head that holds it is sealed by the phone
    private final Map<String, int[]> rows;  // country: servers, offset, length

    private Atlas(long at, byte[] key, Map<String, int[]> rows) {
        this.at = at;
        this.key = key;
        this.rows = rows;
    }

    /** Servers that say they stand there. */
    int count(String code) { return rows.containsKey(code) ? rows.get(code)[0] : 0; }

    /** Countries that some server claims, and how many of them do. */
    Map<String, Integer> counts() {
        Map<String, Integer> result = new TreeMap<>();
        for (Map.Entry<String, int[]> row : rows.entrySet()) if (!row.getKey().equals(NOWHERE)) result.put(row.getKey(), row.getValue()[0]);
        return result;
    }

    java.util.Collection<String> codes() { return Collections.unmodifiableSet(rows.keySet()); }

    boolean isEmpty() { return rows.isEmpty(); }

    // ---- The file ----

    public static final class Packed {
        public final String head;
        public final byte[] body;
        private Packed(String head, byte[] body) {
            this.head = head;
            this.body = body;
        }
    }

    public static Atlas open(String head) {
        Map<String, Object> document = Json.read(head);
        Map<String, int[]> rows = new LinkedHashMap<>();
        for (Object item : Json.list(document, "rows")) {
            List<?> row = (List<?>) item;
            rows.put((String) row.get(0), new int[]{((Long) row.get(1)).intValue(), ((Long) row.get(2)).intValue(), ((Long) row.get(3)).intValue()});
        }
        return new Atlas(Json.number(document, "at"), Base64.getDecoder().decode(Json.string(document, "key")), rows);
    }

    private static byte[] seal(byte[] key, byte[] iv, byte[] data, int from, int mode) throws GeneralSecurityException {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(mode, new SecretKeySpec(key, "AES"), new GCMParameterSpec(TAG, iv, 0, IV));
        return cipher.doFinal(data, from, data.length - from);
    }

    /** The links of one block. Not on the main thread. */
    List<String> lines(String code, Body body) throws IOException {
        int[] row = rows.get(code);
        if (row == null) return Collections.emptyList();
        byte[] block = body.read(row[1], row[2]);
        try (InflaterInputStream text = new InflaterInputStream(new ByteArrayInputStream(seal(key, block, block, IV, Cipher.DECRYPT_MODE)))) {
            ByteArrayOutputStream all = new ByteArrayOutputStream();
            byte[] part = new byte[8192];
            for (int size; (size = text.read(part)) > 0; ) all.write(part, 0, size);
            return Arrays.asList(new String(all.toByteArray(), StandardCharsets.UTF_8).split("\n"));
        } catch (GeneralSecurityException | IllegalArgumentException damaged) {
            throw new IOException();
        }
    }

    /** At most `most` servers of a block that this phone can use and `wanted` takes, in the order of the lists. */
    List<OpenNodes.Node> servers(String code, Body body, int most, Predicate<OpenNodes.Node> wanted) throws IOException {
        return servers(code, body, most, wanted, 0L);
    }

    /** Same, sampling in this device's order when `seed != 0`. */
    List<OpenNodes.Node> servers(String code, Body body, int most, Predicate<OpenNodes.Node> wanted, long seed) throws IOException {
        List<String> source = lines(code, body);
        if (seed != 0L && source.size() > 1) {
            source = new ArrayList<>(source);
            source.sort((a, b) -> Spread.compare(seed, a, b));
        }
        List<OpenNodes.Node> result = new ArrayList<>();
        Set<String> keys = new HashSet<>();
        for (String line : source) {
            if (result.size() >= most) break;
            OpenNodes.Node node;
            try { node = OpenLinks.parse(line); }
            catch (OpenNodes.Failure other) { continue; }
            if (!node.proxy() && node.closed() && keys.add(node.key) && wanted.test(node)) result.add(node);
        }
        return result;
    }

    // ---- From the lists ----

    /** Takes one list after another and forgets everything but the text of its servers. */
    static final class Maker {
        // What OpenLinks reads. A proxy of a stranger is not taken: he and the network could read along.
        private static final Pattern LINK = Pattern.compile("(?:vless|vmess|trojan|ss|hysteria2|hy2|tuic|anytls|wireguard|wg)://\\S.*");
        private final Map<String, StringBuilder> blocks = new TreeMap<>();
        private final Map<String, Integer> counts = new HashMap<>();
        private final Map<String, String> claims = new HashMap<>(); // most titles come again and again
        private final Set<Long> known = new HashSet<>();

        int size() { return known.size(); }

        void add(String text) {
            for (int from = 0, end; from < text.length(); from = end + 1) {
                end = text.indexOf('\n', from);
                if (end < 0) end = text.length();
                if (known.size() >= MAX_SERVERS) return;
                if (end - from > 10 && end - from < MAX_LINE) line(text.substring(from, end).trim());
            }
        }

        private void line(String line) {
            if (!LINK.matcher(line).matches()) return;
            int mark = line.indexOf('#');
            String server = mark < 0 ? line : line.substring(0, mark), title = mark < 0 ? "" : line.substring(mark + 1);
            if (server.startsWith("vmess://")) {
                String inside = inside(server.substring(8));
                Matcher name = NAME.matcher(inside);
                if (name.find()) {
                    title = escaped(name.group(1));
                    server = inside.substring(0, name.start()) + inside.substring(name.end());
                }
            }
            if (!known.add(hash(server))) return;
            String code = claims.computeIfAbsent(title, name -> String.valueOf(claim(plain(name))));
            if (code.equals("null")) code = NOWHERE;
            blocks.computeIfAbsent(code, key -> new StringBuilder()).append(line).append('\n');
            counts.merge(code, 1, Integer::sum);
        }

        private static final Pattern NAME = Pattern.compile("\"ps\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"");

        private static String inside(String body) {
            try { return new String(OpenLinks.base64(body), StandardCharsets.UTF_8); }
            catch (IllegalArgumentException other) { return ""; }
        }

        private static String escaped(String text) {
            try { return text.indexOf('\\') < 0 ? text : Json.string(Json.read("{\"name\":\"" + text + "\"}"), "name"); }
            catch (RuntimeException broken) { return ""; }
        }

        private static String plain(String name) {
            try { return name.indexOf('%') < 0 ? name : OpenLinks.unquote(name); }
            catch (RuntimeException broken) { return name; }
        }

        private static long hash(String text) {
            long value = 0xcbf29ce484222325L;
            for (int i = 0; i < text.length(); i++) value = (value ^ text.charAt(i)) * 0x100000001b3L;
            return value;
        }

        Packed pack(long at) {
            byte[] key = new byte[16];
            SecureRandom random = new SecureRandom();
            random.nextBytes(key);
            ByteArrayOutputStream body = new ByteArrayOutputStream();
            List<Object> rows = new ArrayList<>();
            try {
                for (Map.Entry<String, StringBuilder> block : blocks.entrySet()) {
                    ByteArrayOutputStream small = new ByteArrayOutputStream();
                    try (DeflaterOutputStream text = new DeflaterOutputStream(small)) { text.write(block.getValue().toString().getBytes(StandardCharsets.UTF_8)); }
                    byte[] iv = new byte[IV];
                    random.nextBytes(iv);
                    byte[] sealed = seal(key, iv, small.toByteArray(), 0, Cipher.ENCRYPT_MODE);
                    rows.add(Arrays.<Object>asList(block.getKey(), (long) counts.get(block.getKey()), (long) body.size(), (long) IV + sealed.length));
                    body.write(iv);
                    body.write(sealed);
                }
            } catch (IOException | GeneralSecurityException impossible) { throw new IllegalStateException(impossible); }
            Map<String, Object> head = new LinkedHashMap<>();
            head.put("at", at);
            head.put("key", Base64.getEncoder().encodeToString(key));
            head.put("rows", rows);
            return new Packed(Json.text(head), body.toByteArray());
        }
    }

    // ---- What a title says ----

    private static final Pattern LETTERS = Pattern.compile("(?<![A-Za-z])([A-Z]{2})(?=[\\u4e00-\\u9fff])"), HAN = Pattern.compile("[\\u4e00-\\u9fff]+"),
        WAY = Pattern.compile("(?:-+>|→|➡|⇒|➜)");
    private static final Map<String, String> CHINESE = new HashMap<>();
    static {
        // Many lists are written for readers of Chinese, whatever country they are opened in.
        for (String code : Locale.getISOCountries()) CHINESE.put(new Locale("", code).getDisplayCountry(Locale.CHINA), code);
        for (String row : new String[]{"香港 HK", "台湾 TW", "台灣 TW", "澳门 MO", "韩国 KR", "韓國 KR", "美國 US", "德國 DE", "英國 GB", "法國 FR", "荷蘭 NL", "新加坡 SG", "狮城 SG", "日本 JP",
                "俄罗斯 RU", "阿联酋 AE", "土耳其 TR", "沙特 SA"})
            CHINESE.put(row.split(" ")[0], row.split(" ")[1]);
    }

    /** Two letters, or null when the title says nothing. Of a way through several countries the last one is meant: that is where it ends. */
    static String claim(String title) {
        Matcher way = WAY.matcher(title);
        int last = -1;
        while (way.find()) last = way.end();
        if (last > 0) {
            String end = claim(title.substring(last));
            if (end != null) return end;
        }
        String code = Flag.code(title);
        if (code != null) return code;
        Matcher letters = LETTERS.matcher(title);
        if (letters.find() && Flag.country(letters.group(1))) return letters.group(1);
        Matcher words = HAN.matcher(title);
        while (words.find()) if (CHINESE.containsKey(words.group())) return CHINESE.get(words.group());
        return null;
    }
}
