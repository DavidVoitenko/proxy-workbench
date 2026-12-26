// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.io.ByteArrayInputStream;
import java.io.EOFException;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.channels.SeekableByteChannel;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.zip.CRC32;
import org.proxyworkbench.vpn.state.Json;

/**
 * A .pwopen file of proxy_workbench/unblock/sharing/handoff.py: a plain ZIP with a manifest, installers and
 * keys under a password. It is read in place, so a bundle of any size fits a phone with little memory.
 *
 * Sums inside the bundle prove nothing about their author. Only the signature of an APK does, see
 * Updates.judge. Nothing here installs or starts a file.
 */
public final class Handoff implements java.io.Closeable {
    public static final String PHONE_MOVE = "phone-settings.pwb";
    static final String SUFFIX = ".pwopen";
    private static final String FORMAT = "proxy-workbench/open/v1", MANIFEST = "manifest.json", SEAL = "seal.pwb",
        KEYS = "pool.pwb", FILES = "files/";
    public static final long MAX_BUNDLE = 512L << 20;
    private static final long MAX_FILE = 256L << 20;
    private static final int MAX_FILES = 12, MAX_MANIFEST = 64 << 10, MAX_SEALED = (1 << 20) + 52;
    private static final String NAME = "[A-Za-z0-9_][A-Za-z0-9._+-]{0,118}[A-Za-z0-9_]",
        RESERVED = "(?i)(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\\..*)?", SHA256 = "[0-9a-f]{64}";
    private static final String ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"; // no I, L, O and U

    private static OpenNodes.Failure bad(String code) { return new OpenNodes.Failure(code); }

    private static void require(boolean valid) { if (!valid) throw bad("bundle_damaged"); }

    private static final class Entry {
        final long start, size, crc;
        Entry(long start, long size, long crc) {
            this.start = start;
            this.size = size;
            this.crc = crc;
        }
    }

    /** One installer inside. Its name and sum come from the bundle, so they are only a hint. */
    public static final class Item {
        public final String name, sha256;
        public final long size;
        private Item(String name, long size, String sha256) {
            this.name = name;
            this.size = size;
            this.sha256 = sha256;
        }
        public boolean apk() { return name.toLowerCase(Locale.ROOT).endsWith(".apk"); }
    }

    private final SeekableByteChannel source;
    private final Map<String, Entry> entries = new LinkedHashMap<>();
    private final byte[] manifest;
    private final String keysDigest;
    public final List<Item> files;
    public final boolean sealed;       // the password also confirms that nobody replaced a file on the way
    public final boolean hasKeys;
    public final long expires;         // Unix time or 0, kept by the app and not by the encryption

    /** Reads the directory and the manifest. No password is needed to show what is inside. */
    public Handoff(SeekableByteChannel source) throws IOException {
        this.source = source;
        try {
            directory();
            String first = entries.keySet().iterator().next();
            require(first.equals(MANIFEST) && entries.get(MANIFEST).size <= MAX_MANIFEST);
            manifest = read(MANIFEST, null);
            Map<String, Object> document = Json.read(OpenLinks.text(manifest));
            String format = Json.string(document, "format");
            if (!format.equals(FORMAT)) {
                if (format.matches("proxy-workbench/open/v[0-9]{1,4}")) throw bad("unsupported_version");
                throw bad("bundle_damaged");
            }
            require(document.keySet().equals(new HashSet<>(Arrays.asList("format", "app", "expires", "sealed", "keys", "files")))
                && document.get("sealed") instanceof Boolean && document.get("app") instanceof String);
            sealed = Json.flag(document, "sealed");
            expires = document.get("expires") == null ? 0 : Json.number(document, "expires");
            require(document.get("expires") == null || expires > 0 && expires < 1L << 40);
            hasKeys = document.get("keys") != null;
            require(!hasKeys || sealed);
            List<String> wanted = new ArrayList<>(Collections.singletonList(MANIFEST));
            if (sealed) wanted.add(SEAL);
            if (hasKeys) wanted.add(KEYS);
            keysDigest = hasKeys ? checked(KEYS, Json.object(document.get("keys"))) : null;
            List<Item> items = new ArrayList<>();
            Set<String> names = new HashSet<>();
            for (Object row : Json.list(document, "files")) {
                Map<String, Object> file = Json.object(row);
                String name = Json.string(file, "name");
                require(file.keySet().equals(new HashSet<>(Arrays.asList("name", "size", "sha256", "version"))) && name.matches(NAME)
                    && !name.matches(RESERVED) && names.add(name.toLowerCase(Locale.ROOT)));
                wanted.add(FILES + name);
                items.add(new Item(name, Json.number(file, "size"), checked(FILES + name, file)));
            }
            files = Collections.unmodifiableList(items);
            require(new ArrayList<>(entries.keySet()).equals(wanted));
            for (String name : new String[]{SEAL, KEYS}) require(!entries.containsKey(name) || entries.get(name).size <= MAX_SEALED);
        } catch (OpenNodes.Failure failure) {
            throw failure.code.equals("unsupported_version") || failure.code.equals("bundle_too_large") ? failure : bad("bundle_damaged");
        } catch (EOFException | RuntimeException broken) {
            throw bad("bundle_damaged");
        }
    }

    private String checked(String entry, Map<String, Object> row) {
        long size = Json.number(row, "size");
        String digest = Json.string(row, "sha256");
        require(entries.containsKey(entry) && size > 0 && size <= MAX_FILE && entries.get(entry).size == size && digest.matches(SHA256));
        return digest;
    }

    private ByteBuffer at(long position, int size) throws IOException {
        ByteBuffer block = ByteBuffer.allocate(size).order(ByteOrder.LITTLE_ENDIAN);
        source.position(position);
        while (block.hasRemaining()) if (source.read(block) <= 0) throw new EOFException();
        block.flip();
        return block;
    }

    /** The layout that the desktop writes and no other one: stored entries without a gap where something could hide. */
    private void directory() throws IOException {
        long length = source.size();
        if (length > MAX_BUNDLE) throw bad("bundle_too_large");
        require(length > 22);
        ByteBuffer end = at(length - 22, 22);
        int count = end.getShort(10), size = end.getInt(12);
        long offset = end.getInt(16) & 0xffffffffL;
        require(end.getInt(0) == 0x06054b50 && end.getInt(4) == 0 && end.getShort(8) == count && end.getShort(20) == 0
            && count >= 1 && count <= MAX_FILES + 3 && size > 0 && size <= 16 << 10 && offset + size == length - 22);
        ByteBuffer table = at(offset, size);
        long position = 0;
        for (int i = 0; i < count; i++) {
            int from = table.position();
            require(table.remaining() >= 46 && table.getInt(from) == 0x02014b50);
            int flags = table.getShort(from + 8), method = table.getShort(from + 10), nameSize = table.getShort(from + 28);
            long crc = table.getInt(from + 16) & 0xffffffffL, packed = table.getInt(from + 20) & 0xffffffffL,
                plain = table.getInt(from + 24) & 0xffffffffL, place = table.getInt(from + 42) & 0xffffffffL;
            require(flags == 0 && method == 0 && packed == plain && place == position && nameSize > 0 && nameSize <= 200
                && table.getInt(from + 30) == 0 && table.getInt(from + 38) == (0100600 << 16) && table.remaining() >= 46 + nameSize);
            byte[] raw = new byte[nameSize];
            table.position(from + 46);
            table.get(raw);
            String name = new String(raw, StandardCharsets.US_ASCII);
            ByteBuffer local = at(position, 30 + nameSize);
            require(local.getInt(0) == 0x04034b50 && local.getShort(6) == 0 && local.getShort(8) == 0
                && (local.getInt(14) & 0xffffffffL) == crc && (local.getInt(18) & 0xffffffffL) == packed
                && (local.getInt(22) & 0xffffffffL) == plain && local.getShort(26) == nameSize && local.getShort(28) == 0
                && Arrays.equals(raw, Arrays.copyOfRange(local.array(), 30, 30 + nameSize)));
            require(entries.put(name, new Entry(position + 30 + nameSize, plain, crc)) == null);
            position += 30 + nameSize + plain;
        }
        require(position == offset && !table.hasRemaining());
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

    /** Copies an entry and compares both sums. The caller deletes the copy after a failure. */
    private void copy(String name, String digest, OutputStream target) throws IOException {
        Entry entry = entries.get(name);
        MessageDigest hash = sha256();
        CRC32 sum = new CRC32();
        for (long done = 0; done < entry.size;) {
            ByteBuffer block = at(entry.start + done, (int) Math.min(64 << 10, entry.size - done));
            hash.update(block.array());
            sum.update(block.array());
            target.write(block.array());
            done += block.capacity();
        }
        if (sum.getValue() != entry.crc) throw bad("bundle_damaged"); // a bad USB stick
        if (digest != null && !hex(hash.digest()).equals(digest)) throw bad("bundle_altered"); // not a bad stick
    }

    private byte[] read(String name, String digest) throws IOException {
        java.io.ByteArrayOutputStream copy = new java.io.ByteArrayOutputStream();
        copy(name, digest, copy);
        return copy.toByteArray();
    }

    public void copy(Item item, OutputStream target) throws IOException { copy(FILES + item.name, item.sha256, target); }

    /** A bundle that comes as a stream. Its author must not fill the storage of the phone. */
    public static void receive(java.io.InputStream source, OutputStream target, long limit) throws IOException {
        byte[] block = new byte[64 << 10];
        long left = limit;
        for (int size; (size = source.read(block)) >= 0; ) {
            require(size > 0);
            if ((left -= size) < 0) throw bad("bundle_too_large");
            target.write(block, 0, size);
        }
    }

    public boolean expired(long unixTime) { return expires > 0 && unixTime >= expires; }

    public boolean hasPhoneMove() {
        if (!sealed) return false;
        for (Item item : files) if (PHONE_MOVE.equals(item.name)) return true;
        return false;
    }

    /**
     * Checks the seal and returns {keysText_or_null, settingsText} for a phone move bundle.
     * Slow on purpose: call it on another thread. The password is erased.
     */
    public String[] unlockMove(char[] password, long unixTime) throws IOException {
        char[] right = null;
        try {
            if (!sealed) throw bad("not_encrypted");
            Item moveItem = null;
            for (Item item : files) if (PHONE_MOVE.equals(item.name)) moveItem = item;
            if (moveItem == null) throw bad("bundle_damaged");
            String seal = null;
            byte[] box = read(SEAL, null);
            for (char[] spelling : spellings(password)) {
                if (seal != null) break;
                right = spelling;
                seal = open(box, spelling);
            }
            if (seal == null) throw bad("wrong_password");
            Map<String, Object> document;
            try {
                document = Json.read(seal);
                Json.number(document, "created");
            } catch (OpenNodes.Failure broken) {
                throw bad("bundle_damaged");
            }
            if (!hex(sha256().digest(manifest)).equals(document.get("manifest"))) throw bad("bundle_altered");
            String keysText = null;
            if (hasKeys && !expired(unixTime)) {
                keysText = open(read(KEYS, keysDigest), right);
                if (keysText == null) throw bad("wrong_password");
            }
            String settingsText = open(read(FILES + PHONE_MOVE, moveItem.sha256), right);
            if (settingsText == null) throw bad("wrong_password");
            return new String[]{keysText, settingsText};
        } finally {
            Arrays.fill(password, '\0');
            if (right != null) Arrays.fill(right, '\0');
        }
    }

    /**
     * Checks the seal and returns the text of the keys for OpenNodes.parse, or null when the bundle holds
     * none or they have expired. A file is compared with the sealed sums when it is copied out.
     * Slow on purpose: call it on another thread. The password is erased.
     */
    public String unlock(char[] password, long unixTime) throws IOException {
        try {
            if (!sealed) throw bad("not_encrypted"); // somebody may have removed the protection
            char[] right = null;
            String seal = null;
            byte[] box = read(SEAL, null);
            for (char[] spelling : spellings(password)) {
                if (seal != null) break;
                right = spelling;
                seal = open(box, spelling);
            }
            if (seal == null) throw bad("wrong_password");
            Map<String, Object> document;
            try {
                document = Json.read(seal);
                Json.number(document, "created");
            } catch (OpenNodes.Failure broken) {
                throw bad("bundle_damaged");
            }
            if (!hex(sha256().digest(manifest)).equals(document.get("manifest"))) throw bad("bundle_altered");
            if (!hasKeys || expired(unixTime)) return null;
            String text = open(read(KEYS, keysDigest), right);
            Arrays.fill(right, '\0');
            if (text == null) throw bad("wrong_password");
            return text;
        } finally {
            Arrays.fill(password, '\0');
        }
    }

    @Override public void close() throws IOException { source.close(); }

    private static String open(byte[] box, char[] password) throws IOException {
        PoolFile file;
        try { file = new PoolFile(new ByteArrayInputStream(box), true); }
        catch (IllegalArgumentException broken) { throw bad("bundle_damaged"); }
        if (file.open != null || file.version != 2) throw bad(file.version == 1 ? "unsupported_version" : "bundle_damaged");
        try { return file.unlockOpen(password.clone()); }
        catch (GeneralSecurityException | IllegalArgumentException wrong) { return null; }
    }

    /** The password as typed and, for one of ours, as it was printed: no spaces, dashes or similar letters matter. */
    public static List<char[]> spellings(char[] typed) {
        List<char[]> result = new ArrayList<>();
        result.add(typed.clone());
        char[] plain = new char[20];
        int size = 0;
        for (char c : typed) {
            if (c == '-' || Character.isWhitespace(c)) continue;
            c = Character.toUpperCase(c);
            c = c == 'I' || c == 'L' ? '1' : c == 'O' ? '0' : c;
            if (size == plain.length || ALPHABET.indexOf(c) < 0) return result;
            plain[size++] = c;
        }
        if (size < plain.length) return result;
        char[] printed = new char[23];
        for (int i = 0, at = 0; i < plain.length; i++) {
            if (i > 0 && i % 5 == 0) printed[at++] = '-';
            printed[at++] = plain[i];
        }
        if (!Arrays.equals(printed, typed)) result.add(printed);
        Arrays.fill(plain, '\0');
        return result;
    }

    /** Twenty symbols, 100 random bits, easy to read out by phone. */
    public static String newPassword(java.security.SecureRandom random) {
        StringBuilder text = new StringBuilder();
        for (int i = 0; i < 20; i++) text.append(i > 0 && i % 5 == 0 ? "-" : "").append(ALPHABET.charAt(random.nextInt(32)));
        return text.toString();
    }
}
