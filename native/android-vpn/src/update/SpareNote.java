// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.update;

import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.proxyworkbench.vpn.servers.OpenLinks;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.Signed;
import org.proxyworkbench.vpn.state.Json;

/**
 * The signed note of the spare places: the newest version, its files and the versions that were taken back. A place that is
 * not GitHub can say anything, so nothing in the note counts before its signature does. Written by
 * packaging/spare_places.py, the rule is in proxy_workbench/delivery/spare_note.py.
 */
public final class SpareNote {
    /** Whoever signs a new version has the first. The second lies apart, for the day when the first is lost. */
    public static final String[] KEYS = {
        "a6fdcbd0eee456c5e81a724982192a04c028c7be28a3a6f9c181409a82f86656",
        "f0ee59caa09ecd0f5f6333f4085f1d014438d55e37f369b7679bbfc09c219adc"
    };
    /** A test on the JVM puts its own here. */
    public static volatile String[] keys = KEYS;

    static final String FORMAT = "proxy-workbench/spare/v1";
    static final int MAX_NOTE = 64 << 10;
    private static final byte[] WORDS = (FORMAT + "\0").getBytes(StandardCharsets.UTF_8);
    private static final int MAX_WITHDRAWN = 32, MAX_FILES = 40, MAX_PIECES = 99;
    private static final long MAX_MADE = 1L << 40, MAX_FILE = 512L << 20, MAX_PIECE = 48L << 20;
    private static final String SHA256 = "[0-9a-f]{64}", COMMIT = "(?:[0-9a-f]{40})?",
        FILE_NAME = "[A-Za-z0-9_][A-Za-z0-9._-]{0,118}[A-Za-z0-9]";

    public static boolean configured() {
        String[] current = keys;
        if (current == null || current.length == 0) return false;
        for (String key : current) if (!Signed.isHexKey(key)) return false;
        return true;
    }

    static final class File {
        final long size;
        final String sha256;
        final boolean whole;    // the phone takes no file in pieces, and the publisher does not cut one for it
        private File(long size, String sha256, boolean whole) {
            this.size = size;
            this.sha256 = sha256;
            this.whole = whole;
        }
    }

    public final String version;        // empty when the note only takes versions back
    public final long made;
    public final Set<String> withdrawn;
    final Map<String, String> places;   // who has the files: the kind of a mirror and the commit, or an empty text
    private final Map<String, File> files = new LinkedHashMap<>();

    /** Whether this claims to be such a note. The own place of a person may have a plain `{"version": …}`. */
    static boolean claims(Map<String, Object> document) {
        return document.get("format") instanceof String && ((String) document.get("format")).startsWith("proxy-workbench/spare/");
    }

    /** Throws Failure: unverified for the word of a stranger, invalid_json for something else. */
    static SpareNote read(byte[] raw) {
        require(raw != null && raw.length <= MAX_NOTE);
        return new SpareNote(Json.read(OpenLinks.text(raw)));
    }

    SpareNote(Map<String, Object> envelope) {
        require(FORMAT.equals(envelope.get("format")));
        String text = Json.string(envelope, "text");
        byte[] signature;
        try { signature = Base64.getDecoder().decode(Json.string(envelope, "signature")); }
        catch (IllegalArgumentException broken) { throw new OpenNodes.Failure("invalid_json"); }
        if (!configured() || signature.length != 64 || !Signed.ours(keys, WORDS, text.getBytes(StandardCharsets.UTF_8), signature)) {
            throw new OpenNodes.Failure("unverified");
        }
        Map<String, Object> document = Json.read(text), rows = Json.object(document.get("files")), kinds = Json.object(document.get("places"));
        version = Json.string(document, "version");
        made = Json.number(document, "made");
        List<String> gone = Json.strings(document, "withdrawn");
        require(made > 0 && made <= MAX_MADE && (version.isEmpty() || Updates.code(version) >= 0)
            && version.isEmpty() == rows.isEmpty() && rows.size() <= MAX_FILES
            && gone.size() <= MAX_WITHDRAWN && !gone.contains(version));
        for (String item : gone) require(Updates.code(item) >= 0);
        withdrawn = Collections.unmodifiableSet(new LinkedHashSet<>(gone));
        Map<String, String> found = new LinkedHashMap<>();
        for (Map.Entry<String, Object> place : kinds.entrySet()) {
            require(place.getValue() instanceof String && ((String) place.getValue()).matches(COMMIT));
            if (place.getKey().equals("github_raw") || place.getKey().equals("jsdelivr")) {
                found.put(place.getKey(), (String) place.getValue());
            }
        }
        places = Collections.unmodifiableMap(found);
        for (Map.Entry<String, Object> entry : rows.entrySet()) {
            String name = entry.getKey();
            Map<String, Object> row = Json.object(entry.getValue());
            String digest = Json.string(row, "sha256");
            long size = Json.number(row, "size");
            List<?> pieces = Json.list(row, "pieces");
            require(name.matches(FILE_NAME) && name.contains(version) && digest.matches(SHA256)
                && size > 0 && size <= MAX_FILE && !pieces.isEmpty() && pieces.size() <= MAX_PIECES);
            long total = 0;
            String firstDigest = null;
            for (Object item : pieces) {
                require(item instanceof List<?>);
                List<?> pair = (List<?>) item;
                require(pair.size() == 2 && pair.get(0) instanceof Long && pair.get(1) instanceof String);
                long length = (Long) pair.get(0);
                String partDigest = (String) pair.get(1);
                require(length > 0 && length <= MAX_PIECE && partDigest.matches(SHA256));
                if (firstDigest == null) firstDigest = partDigest;
                total += length;
                require(total <= size);
            }
            require(total == size && (pieces.size() > 1 || digest.equals(firstDigest)));
            files.put(name, new File(size, digest, pieces.size() == 1));
        }
    }

    private static void require(boolean valid) { if (!valid) throw new OpenNodes.Failure("invalid_json"); }

    /** The package for this phone, or null. */
    File file() { return file(Updates.fileName(version)); }

    /** The package with this release name, or null. */
    File file(String name) {
        File found = version.isEmpty() ? null : files.get(name);
        return found != null && found.whole && found.size <= Updates.MAX_APK ? found : null;
    }
}
