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
    private static final int MAX_SERVERS = 20_000, MAX_LINE = 4096, MAX_CLAIMS = 8_192, IV = 12, TAG = 128;
    public static final Atlas EMPTY = new Atlas(0, new byte[16], Collections.emptyMap());

    /** Reads a piece of the file behind its head. */
    public interface Body { byte[] read(int offset, int length) throws IOException; }

    public final long at;                          // when the lists were read, in milliseconds
    private final byte[] key;               // of the blocks. The head that holds it is sealed by the phone
    private final Map<String, int[]> rows;  // country: servers, offset, length
    private final Map<String, Integer> counts;

    private Atlas(long at, byte[] key, Map<String, int[]> rows) {
        this.at = at;
        this.key = key;
        this.rows = rows;
        Map<String, Integer> cached = new TreeMap<>();
        for (Map.Entry<String, int[]> row : rows.entrySet())
            if (!row.getKey().equals(NOWHERE)) cached.put(row.getKey(), row.getValue()[0]);
        this.counts = Collections.unmodifiableMap(cached);
    }

    /** Servers that say they stand there. */
    int count(String code) { return rows.containsKey(code) ? rows.get(code)[0] : 0; }

    /** Countries that some server claims, and how many of them do. */
    Map<String, Integer> counts() { return counts; }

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
        private static final String[] SCHEMES = {"vless://", "vmess://", "trojan://", "ss://", "hysteria2://", "hy2://", "tuic://", "anytls://", "wireguard://", "wg://"};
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

        private static String scheme(String line) {
            for (String prefix : SCHEMES) if (line.startsWith(prefix)) return prefix;
            return null;
        }

        private static boolean usable(String scheme, String server) {
            int bodyStart = scheme.length();
            if (bodyStart >= server.length() || Character.isWhitespace(server.charAt(bodyStart))) return false;
            int queryAt = server.indexOf('?', bodyStart);
            int pathAt = server.indexOf('/', bodyStart);
            int authEnd = server.length();
            if (pathAt >= 0 && pathAt < authEnd) authEnd = pathAt;
            if (queryAt >= 0 && queryAt < authEnd) authEnd = queryAt;
            String authority = server.substring(bodyStart, authEnd);
            int at = authority.lastIndexOf('@');
            String userInfo = at >= 0 ? authority.substring(0, at) : "";
            String hostPort = at >= 0 ? authority.substring(at + 1) : authority;
            if (hostPort.isEmpty()) return false;
            String host;
            int port = -1;
            if (hostPort.charAt(0) == '[') {
                int close = hostPort.indexOf(']');
                if (close < 0) return false;
                host = hostPort.substring(1, close);
                if (close + 1 < hostPort.length()) {
                    if (hostPort.charAt(close + 1) != ':') return false;
                    port = parsePort(hostPort.substring(close + 2));
                    if (port < 1) return false;
                }
            } else {
                int colon = hostPort.lastIndexOf(':');
                if (colon >= 0) {
                    host = hostPort.substring(0, colon);
                    port = parsePort(hostPort.substring(colon + 1));
                    if (port < 1) return false;
                } else {
                    host = hostPort;
                }
            }
            if (!remoteHost(host)) return false;
            String query = queryAt >= 0 ? server.substring(queryAt + 1) : "";
            if (scheme.equals("vless://")) {
                if (!safeVlessQuery(query)) return false;
            } else if (scheme.equals("hysteria2://") || scheme.equals("hy2://")) {
                if (hasQueryParam(query, "realm") || hasQueryParam(query, "realm-opts")) return false;
            } else if (scheme.equals("ss://")) {
                if (!safeSsCipher(userInfo)) return false;
            }
            return true;
        }

        private static boolean safeVlessQuery(String query) {
            if (query.isEmpty()) return false;
            boolean encrypted = false;
            int pos = 0;
            while (pos < query.length()) {
                int amp = query.indexOf('&', pos);
                int end = amp < 0 ? query.length() : amp;
                int eq = query.indexOf('=', pos);
                if (eq > pos && eq < end) {
                    String k = query.substring(pos, eq).toLowerCase(Locale.ROOT);
                    String v = query.substring(eq + 1, end).toLowerCase(Locale.ROOT);
                    if (k.equals("security")) {
                        if (v.equals("none")) return false;
                        if (v.equals("tls") || v.equals("reality") || v.equals("xtls")) encrypted = true;
                    } else if (k.equals("encryption")) {
                        if (!v.isEmpty() && !v.equals("none")) encrypted = true;
                    }
                }
                if (amp < 0) break;
                pos = amp + 1;
            }
            return encrypted;
        }

        private static boolean hasQueryParam(String query, String name) {
            int pos = 0;
            while (pos < query.length()) {
                int amp = query.indexOf('&', pos);
                int end = amp < 0 ? query.length() : amp;
                int eq = query.indexOf('=', pos);
                int keyEnd = eq >= pos && eq < end ? eq : end;
                if (query.regionMatches(true, pos, name, 0, name.length()) && keyEnd - pos == name.length()) return true;
                if (amp < 0) break;
                pos = amp + 1;
            }
            return false;
        }

        private static boolean safeSsCipher(String userInfo) {
            if (userInfo.isEmpty()) return true;
            String decoded = userInfo;
            if (userInfo.indexOf(':') < 0) {
                try { decoded = new String(OpenLinks.base64(plain(userInfo)), StandardCharsets.UTF_8); }
                catch (IllegalArgumentException bad) { return false; }
            }
            int colon = decoded.indexOf(':');
            if (colon <= 0) return false;
            String cipher = decoded.substring(0, colon).toLowerCase(Locale.ROOT);
            return !cipher.equals("none") && !cipher.equals("plain") && !cipher.equals("dummy");
        }

        private static int parsePort(String text) {
            if (text.isEmpty() || text.length() > 5) return -1;
            int value = 0;
            for (int i = 0; i < text.length(); i++) {
                char c = text.charAt(i);
                if (c < '0' || c > '9') return -1;
                value = value * 10 + (c - '0');
            }
            return value >= 1 && value <= 65535 ? value : -1;
        }

        private static boolean remoteHost(String raw) {
            if (raw == null || raw.isEmpty()) return false;
            String host = raw.toLowerCase(Locale.ROOT);
            if (host.endsWith(".")) host = host.substring(0, host.length() - 1);
            if (host.isEmpty() || host.equals("localhost") || host.equals("::1") || host.equals("::")) return false;
            if (host.endsWith(".localhost") || host.endsWith(".local") || host.endsWith(".localdomain")
                || host.endsWith(".internal") || host.endsWith(".lan") || host.endsWith(".home") || host.endsWith(".home.arpa")) return false;
            if (host.indexOf(':') >= 0) return true;
            if (host.indexOf('.') < 0) return false;
            if (host.startsWith("127.") || host.startsWith("0.") || host.startsWith("10.")
                || host.startsWith("192.168.") || host.startsWith("198.18.") || host.startsWith("198.19.")
                || host.startsWith("169.254.")) return false;
            if (host.startsWith("172.")) {
                int dot = host.indexOf('.', 4);
                if (dot > 4) {
                    int second = parsePort(host.substring(4, dot));
                    if (second >= 16 && second <= 31) return false;
                }
            }
            return true;
        }

        private static String jsonField(String json, String name) {
            String key = "\"" + name + "\"";
            int idx = json.indexOf(key);
            if (idx < 0) return null;
            int colon = json.indexOf(':', idx + key.length());
            if (colon < 0) return null;
            int i = colon + 1;
            while (i < json.length() && Character.isWhitespace(json.charAt(i))) i++;
            if (i >= json.length()) return null;
            if (json.charAt(i) == '"') {
                int end = json.indexOf('"', i + 1);
                while (end > 0 && json.charAt(end - 1) == '\\') end = json.indexOf('"', end + 1);
                return end < 0 ? null : json.substring(i + 1, end);
            }
            int end = i;
            while (end < json.length() && ",}".indexOf(json.charAt(end)) < 0) end++;
            return json.substring(i, end).trim();
        }

        private static boolean usableVmess(String inside) {
            if (inside.isEmpty() || inside.charAt(0) != '{') return false;
            String add = jsonField(inside, "add");
            String portStr = jsonField(inside, "port");
            String id = jsonField(inside, "id");
            if (add == null || portStr == null || id == null || id.isEmpty()) return false;
            if (!remoteHost(add) || parsePort(portStr) < 1) return false;
            String tls = jsonField(inside, "tls");
            String scy = jsonField(inside, "scy");
            if (scy == null) scy = jsonField(inside, "cipher");
            boolean noTls = tls == null || tls.isEmpty() || tls.equalsIgnoreCase("none");
            boolean weak = scy != null && (scy.equalsIgnoreCase("none") || scy.equalsIgnoreCase("zero"));
            return !(noTls && weak);
        }

        private void line(String line) {
            String prefix = scheme(line);
            if (prefix == null) return;
            int mark = line.indexOf('#');
            String server = mark < 0 ? line : line.substring(0, mark), title = mark < 0 ? "" : line.substring(mark + 1);
            if (prefix.equals("vmess://")) {
                String inside = inside(server.substring(8));
                if (!usableVmess(inside)) return;
                Matcher name = NAME.matcher(inside);
                if (name.find()) {
                    title = escaped(name.group(1));
                    server = inside.substring(0, name.start()) + inside.substring(name.end());
                } else {
                    server = inside;
                }
            } else {
                if (!usable(prefix, server)) return;
            }
            if (!known.add(hash(server))) return;
            String code = claims.get(title);
            if (code == null) {
                code = String.valueOf(claim(plain(title)));
                if (claims.size() < MAX_CLAIMS) claims.put(title, code);
            }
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
        if (title.isEmpty()) return null;
        if (hasArrow(title)) {
            Matcher way = WAY.matcher(title);
            int last = -1;
            while (way.find()) last = way.end();
            if (last > 0) {
                String end = claim(title.substring(last));
                if (end != null) return end;
            }
        }
        String code = Flag.code(title);
        if (code != null) return code;
        if (hasHan(title)) {
            Matcher letters = LETTERS.matcher(title);
            if (letters.find() && Flag.country(letters.group(1))) return letters.group(1);
            Matcher words = HAN.matcher(title);
            while (words.find()) if (CHINESE.containsKey(words.group())) return CHINESE.get(words.group());
        }
        return null;
    }

    private static boolean hasArrow(String title) {
        for (int i = 0; i < title.length(); i++) {
            char c = title.charAt(i);
            if (c == '>' || c == '\u2192' || c == '\u27A1' || c == '\u21D2' || c == '\u279C') return true;
        }
        return false;
    }

    private static boolean hasHan(String title) {
        for (int i = 0; i < title.length(); i++) {
            char c = title.charAt(i);
            if (c >= '\u4e00' && c <= '\u9fff') return true;
        }
        return false;
    }
}
