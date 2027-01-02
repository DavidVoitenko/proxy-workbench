// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.channels.Channels;
import java.nio.channels.SeekableByteChannel;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import org.proxyworkbench.vpn.state.Json;
import org.proxyworkbench.vpn.update.SpareNote;

/**
 * A file from a USB stick that brings the app and fresh servers to a place without internet, as
 * proxy_workbench/unblock/sharing/open_kit.py reads it on a computer. Two kinds:
 *
 *   .pwpack   one signed line, its signature, the list of servers, then the installers of one version for all systems
 *   a ZIP     the travel kit of a computer, in which the lists carry the signature of the project themselves
 *
 * Nobody has to be believed: the lists count with the signature of the project, and an app counts when Android finds the
 * certificate of the installed one in it. Nothing here installs or starts a file.
 */
public final class KitFile implements java.io.Closeable {
    private static final String PURPOSE = "proxy-workbench/offline-pack/v1\0", TRIP = "proxy-workbench/trip-kit/v1", TABLE = "TRIP-KIT.json", LIST = "fresh.txt";
    private static final int MAX_LINE = 64 << 10, MAX_TABLE = 256 << 10, MAX_LIST = 8 << 20, MAX_FILES = 40;
    private static final long MAX_APP = 512L << 20;
    private static final String FILE_NAME = "[A-Za-z0-9_][A-Za-z0-9._-]{0,118}[A-Za-z0-9]", SHA256 = "[0-9a-f]{64}";
    /** The file of the project has the installers of all systems, which is more than half a gigabyte. */
    public static final long MAX_KIT = 2L << 30;
    /** GitHub makes a new list every three hours. One of more than three days has hardly a server that still works. */
    public static final long FRESH = 3 * 86_400;
    private static final Pattern HEAD = Pattern.compile("(# signed 1 (\\S+) (\\d{4}-\\d\\d-\\d\\dT\\d\\d:\\d\\d:\\d\\dZ) (\\d{1,4}) ([0-9a-f,]*)) ([A-Za-z0-9+/]{86}==)");
    private static final Pattern VERSION = Pattern.compile("[0-9]{1,9}(?:\\.[0-9]{1,9}){2}");

    /** One installer. In a travel kit its sum is a word of whoever has made the kit. */
    public static final class Item {
        public final String name, sha256;
        public final long size;
        private final long start;       // in a .pwpack
        private Item(String name, long size, String sha256, long start) {
            this.name = name;
            this.size = size;
            this.sha256 = sha256;
            this.start = start;
        }
        public boolean apk() { return name.toLowerCase(Locale.ROOT).endsWith(".apk"); }
    }

    private final SeekableByteChannel source;
    public final boolean ours;          // one signature of the project over the whole file
    public final String version;
    public final long made;             // Unix time of the oldest list inside
    public final List<Item> files;
    /** The text of the proved lists without their first lines, one server in a line. */
    public final String servers;

    private static OpenNodes.Failure bad(String code) { return new OpenNodes.Failure(code); }

    private static void require(boolean valid, String code) { if (!valid) throw bad(code); }

    private static byte[] begin(SeekableByteChannel file, int size) throws IOException {
        ByteBuffer block = ByteBuffer.allocate(size);
        file.position(0);
        while (block.hasRemaining() && file.read(block) > 0) { /* A short file ends sooner. */ }
        file.position(0);
        return Arrays.copyOf(block.array(), block.position());
    }

    /** By the first bytes and not by the name. A .pwopen file is a ZIP as well, and it begins with its manifest. */
    public static boolean claims(SeekableByteChannel file) throws IOException {
        String head = new String(begin(file, 64), StandardCharsets.ISO_8859_1);
        return head.startsWith("{\"expires\":") || head.startsWith("PK\u0003\u0004") && !head.startsWith("manifest.json", 30);
    }

    /** Reads and checks everything but the installers. Each of those is compared when it is copied out. */
    public KitFile(SeekableByteChannel file) throws IOException {
        source = file;
        require(file.size() <= MAX_KIT, "bundle_too_large");
        ours = begin(file, 1).length == 1 && begin(file, 1)[0] == '{';
        try {
            Found found = ours ? pack() : trip();
            version = found.version;
            made = found.made;
            servers = found.servers.toString();
            files = Collections.unmodifiableList(found.files);
        } catch (OpenNodes.Failure failure) {
            throw failure.code.equals("invalid_json") || failure.code.equals("invalid_text") ? bad("bundle_damaged") : failure;
        } catch (RuntimeException | java.util.zip.ZipException | java.io.EOFException broken) {
            throw bad("bundle_damaged");
        }
    }

    private static final class Found {
        String version;
        long made = Long.MAX_VALUE;
        final StringBuilder servers = new StringBuilder();
        final List<Item> files = new ArrayList<>();
    }

    private static String hex(byte[] bytes) {
        StringBuilder text = new StringBuilder();
        for (byte b : bytes) text.append(String.format(Locale.ROOT, "%02x", b));
        return text.toString();
    }

    private static MessageDigest sha256() {
        try { return MessageDigest.getInstance("SHA-256"); }
        catch (GeneralSecurityException impossible) { throw new AssertionError(impossible); }
    }

    private static byte[] utf8(String text) { return text.getBytes(StandardCharsets.UTF_8); }

    // ---- A list of servers ----

    /**
     * A whole list of the project: the signature covers the name, the date and a hash of every 50 lines, see
     * proxy_workbench/unblock/nodes/signed_list.py. It may be old, the page says so.
     */
    private static void list(Found found, String name, byte[] raw) {
        int end = 0;
        while (end < raw.length && raw[end] != '\n') end++;
        require(end < raw.length && end <= MAX_LINE, "bundle_damaged");
        Matcher head = HEAD.matcher(new String(raw, 0, end, StandardCharsets.ISO_8859_1));
        require(head.matches() && head.group(2).equals(name)
            && Signed.ours(new byte[0], utf8(head.group(1)), Base64.getDecoder().decode(head.group(6))), "kit_foreign");
        int lines = Integer.parseInt(head.group(4)), count = 0, start = end + 1, block = start;
        String[] hashes = head.group(5).split(",", -1);
        int at = 0;
        for (int i = start; i < raw.length; i++) {
            if (raw[i] == '\n') count++;
            if (raw[i] == '\n' && count == lines || i == raw.length - 1) {
                MessageDigest hash = sha256();
                hash.update(raw, block, i + 1 - block);
                require(lines > 0 && at < hashes.length && hex(hash.digest()).substring(0, 32).equals(hashes[at]), "bundle_altered");
                at++;
                block = i + 1;
                count = 0;
            }
        }
        require(at == hashes.length, "bundle_altered");
        found.made = Math.min(found.made, OffsetDateTime.parse(head.group(3)).toEpochSecond());
        found.servers.append(new String(raw, start, raw.length - start, StandardCharsets.UTF_8));
        if (raw[raw.length - 1] != '\n') found.servers.append('\n');
    }

    // ---- The file of the project ----

    private byte[] at(long position, int size) throws IOException {
        ByteBuffer block = ByteBuffer.allocate(size);
        source.position(position);
        while (block.hasRemaining()) if (source.read(block) <= 0) throw new java.io.EOFException();
        return block.array();
    }

    private Found pack() throws IOException {
        Found found = new Found();
        byte[] start = begin(source, MAX_LINE + 65);
        int end = 0;
        while (end < start.length && start[end] != '\n') end++;
        require(end + 65 <= start.length, "bundle_damaged");
        byte[] line = Arrays.copyOf(start, end + 1);
        require(SpareNote.configured() && Signed.ours(SpareNote.keys, utf8(PURPOSE), line, Arrays.copyOfRange(start, end + 1, end + 65)), "kit_foreign");
        Map<String, Object> document = Json.read(OpenLinks.text(Arrays.copyOf(line, end))), rows = Json.object(document.get("files"));
        found.version = Json.string(document, "version");
        require(VERSION.matcher(found.version).matches() && rows.size() <= MAX_FILES, "bundle_damaged");
        Map<String, Object> first = Json.object(rows.get(LIST));
        long position = end + 65, size = Json.number(first, "size");
        require(size > 0 && size <= MAX_LIST, "bundle_damaged");
        long whole = position;
        for (Map.Entry<String, Object> entry : rows.entrySet()) {
            String entryName = entry.getKey();
            Map<String, Object> row = Json.object(entry.getValue());
            long entrySize = Json.number(row, "size");
            String entrySum = Json.string(row, "sha256");
            require(entrySum.matches(SHA256), "bundle_damaged");
            if (!entryName.equals(LIST)) require(entryName.matches(FILE_NAME), "bundle_damaged");
            require(entrySize > 0 && entrySize <= (entryName.equals(LIST) ? MAX_LIST : MAX_APP) && whole <= MAX_KIT - entrySize, "bundle_damaged");
            whole += entrySize;
        }
        require(whole == source.size(), "bundle_damaged");
        byte[] raw = at(position, (int) size);
        require(hex(sha256().digest(raw)).equals(first.get("sha256")), "bundle_damaged");
        list(found, LIST, raw);
        position += size;
        List<String> names = new ArrayList<>(rows.keySet());
        names.remove(LIST);
        Collections.sort(names);
        for (String name : names) {
            Map<String, Object> row = Json.object(rows.get(name));
            require(Json.number(row, "size") > 0, "bundle_damaged");
            found.files.add(new Item(name, Json.number(row, "size"), Json.string(row, "sha256"), position));
            position += Json.number(row, "size");
        }
        return found;
    }

    // ---- The travel kit ----

    private interface Entries { void entry(String name, InputStream content) throws IOException; }

    private void walk(Entries taker) throws IOException {
        source.position(0);
        ZipInputStream zip = new ZipInputStream(Channels.newInputStream(source));    // closing it would close the source
        int count = 0;
        for (ZipEntry entry; (entry = zip.getNextEntry()) != null; ) {
            require(++count <= MAX_FILES, "bundle_damaged");
            taker.entry(entry.getName(), zip);
        }
        require(count > 0, "bundle_damaged");
    }

    private static byte[] small(InputStream content, int limit) throws IOException {
        ByteArrayOutputStream copy = new ByteArrayOutputStream();
        Handoff.receive(content, copy, limit);
        return copy.toByteArray();
    }

    private Found trip() throws IOException {
        Found found = new Found();
        Map<String, String> sums = new LinkedHashMap<>();
        Map<String, Long> sizes = new LinkedHashMap<>();
        byte[][] table = {null};
        walk((name, content) -> {
            require(!sums.containsKey(name) && !name.contains("..") && !name.startsWith("/"), "bundle_damaged");
            MessageDigest hash = sha256();
            long size = 0;
            if (name.equals(TABLE)) table[0] = small(content, MAX_TABLE);
            else if (name.matches("servers/(?:fresh|[A-Z]{2})\\.txt")) {
                byte[] raw = small(content, MAX_LIST);
                list(found, name.equals("servers/" + LIST) ? LIST : name, raw);
                hash.update(raw);
                size = raw.length;
            } else {
                byte[] block = new byte[64 << 10];
                for (int read; (read = content.read(block)) >= 0; size += read) hash.update(block, 0, read);
            }
            sums.put(name, hex(hash.digest()));
            sizes.put(name, size);
        });
        require(table[0] != null && found.made != Long.MAX_VALUE, "bundle_damaged");
        Map<String, Object> document = Json.read(OpenLinks.text(table[0]));
        require(TRIP.equals(document.get("format")), "unsupported_version");
        found.version = Json.string(document, "version");
        Set<String> told = new HashSet<>(Collections.singletonList(TABLE));
        for (Object item : Json.list(document, "files")) {
            Map<String, Object> row = Json.object(item);
            String name = Json.string(row, "path");
            require(told.add(name) && Json.string(row, "sha256").equals(sums.get(name)) && Json.number(row, "size") == sizes.get(name), "bundle_damaged");
            if (name.matches("installers/[A-Za-z0-9][A-Za-z0-9._-]{0,118}")) found.files.add(new Item(name.substring(11), sizes.get(name), sums.get(name), -1));
        }
        require(told.equals(sums.keySet()), "bundle_damaged");
        return found;
    }

    // ---- Out of both ----

    /** Copies an installer and compares it. The caller deletes the copy after a failure. One at a time: the file has one position. */
    public synchronized void copy(Item item, OutputStream target) throws IOException {
        MessageDigest hash = sha256();
        if (ours) {
            for (long done = 0; done < item.size; ) {
                byte[] block = at(item.start + done, (int) Math.min(64 << 10, item.size - done));
                hash.update(block);
                target.write(block);
                done += block.length;
            }
        } else {
            boolean[] there = {false};
            walk((name, content) -> {
                if (!name.equals("installers/" + item.name)) return;
                there[0] = true;
                byte[] block = new byte[64 << 10];
                for (int read; (read = content.read(block)) >= 0; ) {
                    hash.update(block, 0, read);
                    target.write(block, 0, read);
                }
            });
            require(there[0], "bundle_damaged");
        }
        require(hex(hash.digest()).equals(item.sha256), "bundle_damaged");
    }

    public boolean fresh(long unixTime) { return unixTime >= made && unixTime - made < FRESH; }

    /** Whether the lists are of a day that this clock has not seen yet. Then the clock is wrong, and nobody knows their age. */
    public boolean ahead(long unixTime) { return unixTime < made; }

    /** How many lines of the lists are servers. Two lists may have the same one. */
    public int count() {
        Set<String> lines = new HashSet<>();
        for (String line : servers.split("\n")) if (line.contains("://")) lines.add(line.replaceFirst("#.*", ""));
        return lines.size();
    }

    @Override public void close() throws IOException { source.close(); }
}
