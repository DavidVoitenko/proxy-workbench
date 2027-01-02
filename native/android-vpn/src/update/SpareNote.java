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
    static final String FORMAT = "proxy-workbench/spare/v1";
    private static final byte[] WORDS = (FORMAT + "\0").getBytes(StandardCharsets.UTF_8);
    private static final int MAX_WITHDRAWN = 32;
    private static final String SHA256 = "[0-9a-f]{64}", COMMIT = "(?:[0-9a-f]{40})?";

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
    public final Set<String> withdrawn;
    final Map<String, String> places;   // who has the files: the kind of a mirror and the commit, or an empty text
    private final Map<String, File> files = new LinkedHashMap<>();

    /** Whether this claims to be such a note. The own place of a person may have a plain `{"version": …}`. */
    static boolean claims(Map<String, Object> document) {
        return document.get("format") instanceof String && ((String) document.get("format")).startsWith("proxy-workbench/spare/");
    }

    /** Throws Failure: unverified for the word of a stranger, invalid_json for something else. */
    static SpareNote read(byte[] raw) { return new SpareNote(Json.read(OpenLinks.text(raw))); }

    SpareNote(Map<String, Object> envelope) {
        require(FORMAT.equals(envelope.get("format")));
        String text = Json.string(envelope, "text");
        byte[] signature;
        try { signature = Base64.getDecoder().decode(Json.string(envelope, "signature")); }
        catch (IllegalArgumentException broken) { throw new OpenNodes.Failure("invalid_json"); }
        if (!Signed.ours(WORDS, text.getBytes(StandardCharsets.UTF_8), signature)) throw new OpenNodes.Failure("unverified");
        Map<String, Object> document = Json.read(text), rows = Json.object(document.get("files")), kinds = Json.object(document.get("places"));
        version = Json.string(document, "version");
        List<String> gone = Json.strings(document, "withdrawn");
        require((version.isEmpty() || Updates.code(version) >= 0) && version.isEmpty() == rows.isEmpty()
            && gone.size() <= MAX_WITHDRAWN && !gone.contains(version));
        withdrawn = Collections.unmodifiableSet(new LinkedHashSet<>(gone));
        Map<String, String> found = new LinkedHashMap<>();
        for (Map.Entry<String, Object> place : kinds.entrySet()) {
            require(place.getValue() instanceof String && ((String) place.getValue()).matches(COMMIT));
            found.put(place.getKey(), (String) place.getValue());
        }
        places = Collections.unmodifiableMap(found);
        for (Map.Entry<String, Object> entry : rows.entrySet()) {
            Map<String, Object> row = Json.object(entry.getValue());
            String digest = Json.string(row, "sha256");
            long size = Json.number(row, "size");
            require(entry.getKey().contains(version) && digest.matches(SHA256) && size > 0);
            files.put(entry.getKey(), new File(size, digest, Json.list(row, "pieces").size() == 1));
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
