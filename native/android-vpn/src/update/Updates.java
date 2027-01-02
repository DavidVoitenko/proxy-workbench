// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.update;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.proxyworkbench.vpn.servers.OpenLinks;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Json;

/**
 * A new version of this app: which one there is, whether a file is genuine, and what to do next. AutoUpdate does it.
 *
 * A mirror may lie about versions and files. That only wastes a download: an APK counts when Android
 * confirms its signature and the certificate equals the one of the installed app. The list SHA256SUMS of
 * a release is compared as well. It finds a file that was damaged or changed on its way, and proves nothing about
 * the publisher, because whoever changes a file at its source can change the list too.
 *
 * The spare places of the project have a signed note instead, see SpareNote. Only its word counts there.
 */
public final class Updates {
    public static final String PACKAGE = "org.proxyworkbench.vpn", PROJECT = "https://github.com/DavidVoitenko/proxy-workbench";
    static final long MAX_APK = 200L << 20;
    static final String SUMS = "SHA256SUMS";
    private static final int MAX_CATALOG = 64 << 10;
    private static final Pattern VERSION = Pattern.compile("([1-9][0-9]{0,3})\\.(0|[1-9][0-9]{0,2})\\.(0|[1-9][0-9]{0,2})"),
        TAG = Pattern.compile("/releases/(?:tag/)?v([0-9.]{5,12})/?$");

    /** A place with releases. `latest` redirects to the newest one, or is null for a plain folder with updates.json. */
    public static final class Mirror {
        public final String name, kind, latest, folder;
        final String catalogUrl;
        final boolean requireSums;
        private Mirror(String name, String kind, String latest, String folder, String catalogUrl, boolean requireSums) {
            this.name = name;
            this.kind = kind;
            this.latest = latest;
            this.folder = folder;
            this.catalogUrl = catalogUrl;
            this.requireSums = requireSums;
        }

        public String file(String version) { return file(version, ""); }
        /** The files of a spare place lie in a commit. It never changes, so no cache can mix two versions there. */
        String file(String version, String commit) { return file(version, commit, fileName(version)); }
        String file(String version, String commit, String name) { return folder.replace("{commit}", commit).replace("{version}", version) + name; }
        public String catalog() { return catalogUrl != null ? catalogUrl : folder + "updates.json"; }
        public String sums(String version) { return folder.replace("{version}", version) + SUMS; }
    }

    public static final Mirror GITHUB = new Mirror("github.com", "github", PROJECT + "/releases/latest",
        PROJECT + "/releases/download/v{version}/", null, true);
    public static final Mirror GITHUB_RAW = new Mirror("raw.githubusercontent.com", "github_raw", null,
        "https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/{commit}/v{version}/",
        "https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/spare/updates.json", true);
    public static final Mirror JSDELIVR = new Mirror("cdn.jsdelivr.net", "jsdelivr", null,
        "https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@{commit}/v{version}/",
        "https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@spare/updates.json", true);

    /** The address of a GitLab project, as in mirrors() of proxy_workbench/unblock/sharing/handoff.py. */
    public static Mirror gitlab(String project) {
        String base = folder(project);
        return new Mirror(java.net.URI.create(base).getHost(), "custom", base + "-/releases/permalink/latest",
            base + "-/releases/v{version}/downloads/", null, false);
    }

    /** Any https folder with updates.json and the APK of one version. */
    public static Mirror own(String address) {
        String base = folder(address);
        return new Mirror(java.net.URI.create(base).getHost(), "custom", null, base, null, false);
    }

    private static String folder(String address) {
        String text = address.trim();
        if (text.length() > 2048 || !text.matches("https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?(?:/[\\x21-\\x7e&&[^?#{}\\\\\"<>^`|]]*)?")
                || Arrays.asList(text.split("/")).contains("..")) throw new OpenNodes.Failure("invalid_link");
        return text.replaceFirst("/+$", "") + "/";
    }

    /** The processor in the name of a file, as in release.py. There is one package for each. */
    private static volatile String kind = "arm64";

    /**
     * Which package is installed here, from the folder of its core. The phone may understand more than one kind, and an update must
     * be of the same kind as the app that it replaces. ShareFiles says it before anything else of the app runs.
     */
    public static void installed(String libraries) {
        String folder = libraries == null ? "" : libraries.substring(libraries.lastIndexOf('/') + 1);
        kind = folder.equals("arm") ? "armv7" : folder.equals("x86_64") ? "x86_64" : "arm64";
    }

    public static String fileName(String version) { return "workbench-vpn-" + version + "-android-" + kind + ".apk"; }

    /** versionCode of release.py, or -1. */
    public static long code(String version) {
        Matcher parts = VERSION.matcher(version);
        if (!parts.matches()) return -1;
        long value = Long.parseLong(parts.group(1)) * 1_000_000 + Long.parseLong(parts.group(2)) * 1000
            + Long.parseLong(parts.group(3));
        return value <= 2_100_000_000L ? value : -1;
    }

    /** The network. On a phone the core downloads, because it can go around a block. */
    public interface Source {
        /** The address of the first redirect, or null. */
        String redirect(String address) throws IOException;
        void download(String address, long limit, OutputStream target) throws IOException;
    }

    public static final class Found {
        public final String version;           // null: every mirror that answered has nothing newer
        public final List<Mirror> mirrors;     // that may have its file, in their order
        public final int answered;             // mirrors that named a version. Zero: nothing is known
        public final String source;            // closed kind of the mirror that answered (empty when answered == 0)
        public final Set<String> withdrawn;    // what signed notes take back, now or before
        public final long spareMade;           // highest `made` timestamp accepted from a signed note
        public final boolean github;           // it has answered itself
        private final List<SpareNote> notes;
        private Found(String version, List<Mirror> mirrors, int answered, String source, Set<String> withdrawn, long spareMade, boolean github, List<SpareNote> notes) {
            this.version = version;
            this.mirrors = Collections.unmodifiableList(mirrors);
            this.answered = answered;
            this.source = source == null ? "" : source;
            this.withdrawn = Collections.unmodifiableSet(withdrawn);
            this.spareMade = spareMade;
            this.github = github;
            this.notes = notes;
        }
    }

    /** A place of the project beside GitHub, which only somebody who has switched it on gets. */
    static boolean spare(Mirror mirror) { return mirror.requireSums && mirror != GITHUB; }

    static boolean hasCommit(SpareNote note, Mirror mirror) {
        String commit = note.places.get(mirror.kind);
        return commit != null && commit.matches("[0-9a-f]{40}");
    }

    /** The signed note of a spare place, or null if it is not a spare place, unconfigured, unreachable, or invalid. */
    static SpareNote spareNote(Mirror mirror, Source source) {
        if (!spare(mirror) || !SpareNote.configured()) return null;
        Object word = newest(mirror, source);
        return word instanceof SpareNote ? (SpareNote) word : null;
    }

    public static Found check(long installed, List<Mirror> mirrors, Source source) {
        return check(installed, mirrors, source, Collections.emptySet(), 0L);
    }

    public static Found check(long installed, List<Mirror> mirrors, Source source, Set<String> gone) {
        return check(installed, mirrors, source, gone, 0L);
    }

    /**
     * Asks every mirror, so one that hides a new version is not believed alone. The spare places see the address of this phone, and
     * the page promises that they are asked only when GitHub does not answer. When it does, they stay for a download that fails there.
     * `gone`: versions that a signed note has taken back before. Their numbers never return.
     * `lastMade`: highest `made` timestamp previously seen in a signed note; older notes are rejected as replays.
     */
    public static Found check(long installed, List<Mirror> mirrors, Source source, Set<String> gone, long lastMade) {
        Map<Mirror, Object> named = new LinkedHashMap<>();
        List<SpareNote> notes = new ArrayList<>();
        Set<String> withdrawn = new LinkedHashSet<>(gone);
        long floor = Math.max(0L, lastMade);
        boolean github = false;
        for (Mirror mirror : mirrors) {
            if (github && spare(mirror)) continue;
            if (spare(mirror) && !SpareNote.configured()) continue;
            Object word = newest(mirror, source);
            if (word == null) continue;
            if (word instanceof SpareNote) {
                SpareNote note = (SpareNote) word;
                notes.add(note);
                withdrawn.addAll(note.withdrawn);
                if (note.made > floor) floor = note.made;
            }
            named.put(mirror, word);
            github |= mirror == GITHUB;
        }
        String best = null, first = "";
        List<Mirror> places = new ArrayList<>();
        for (Map.Entry<Mirror, Object> row : named.entrySet()) {
            Mirror mirror = row.getKey();
            Object word = row.getValue();
            if (first.isEmpty() && mirror.kind != null) first = mirror.kind;
            if (word instanceof SpareNote && ((SpareNote) word).made < floor) continue;
            String version = word instanceof SpareNote ? ((SpareNote) word).version : (String) word;
            // TLS proves the word of GitHub. A mirror that names a still newer version could only hide the real one.
            if (code(version) <= installed || withdrawn.contains(version) || places.contains(GITHUB) && code(version) > code(best)) continue;
            if (best == null || code(version) > code(best)) {
                best = version;
                places.clear();
            }
            if (version.equals(best)) places.add(mirror);
        }
        String told = places.isEmpty() ? first : places.get(0).kind;
        List<SpareNote> freshNotes = new ArrayList<>();
        for (SpareNote note : notes) if (note.made >= floor) freshNotes.add(note);
        if (best != null) {
            // Who tells about a version and who has its file are different questions for the spare places.
            boolean own = places.contains(GITHUB);
            places.removeIf(Updates::spare);
            for (Mirror mirror : mirrors) {
                if (spare(mirror) && SpareNote.configured() && (own || holds(freshNotes, best, mirror))) places.add(mirror);
            }
        }
        return new Found(best, places, named.size(), told, withdrawn, floor, github, freshNotes);
    }

    private static boolean holds(List<SpareNote> notes, String version, Mirror mirror) {
        for (SpareNote note : notes) if (note.version.equals(version) && hasCommit(note, mirror)) return true;
        return false;
    }

    /** A version, or the note of a spare place. Null: no answer, or one that proves nothing. */
    private static Object newest(Mirror mirror, Source source) {
        try {
            String version = null;
            if (mirror.latest != null) {
                String target = source.redirect(mirror.latest);
                Matcher tag = TAG.matcher(target == null ? "" : target);
                if (tag.find()) version = tag.group(1);
            } else {
                java.io.ByteArrayOutputStream text = new java.io.ByteArrayOutputStream();
                source.download(mirror.catalog(), MAX_CATALOG, text);
                Map<String, Object> document = Json.read(OpenLinks.text(text.toByteArray()));
                if (spare(mirror) || SpareNote.claims(document)) return new SpareNote(document);
                if (document.get("version") instanceof String) version = (String) document.get("version");
            }
            return version == null || code(version) < 0 ? null : version;
        } catch (IOException | OpenNodes.Failure unreachable) {
            OpenNodes.Failure.passOn(unreachable);
            return null;
        }
    }

    // ---- The file ----

    /** What Android read from an APK whose signature it has verified. */
    public static final class Apk {
        final String name;
        public final long code;
        public final String version;
        public final Set<String> signers;      // SHA-256 of the certificates
        final boolean test;
        public final Set<String> processors;   // the folders of lib/ in the file
        public Apk(String name, long code, String version, Set<String> signers, boolean test) { this(name, code, version, signers, test, Collections.emptySet()); }
        public Apk(String name, long code, String version, Set<String> signers, boolean test, Set<String> processors) {
            this.processors = processors;
            this.name = name;
            this.code = code;
            this.version = version;
            this.signers = signers;
            this.test = test;
        }
    }

    public interface Inspector {
        /** null for a file that is not an APK or whose signature is wrong. */
        Apk inspect(File file);
    }

    public enum Verdict {
        NEWER,              // of the same publisher: Android will offer to update
        SAME, OLDER,        // of the same publisher, nothing to install
        OTHER_DEVICE,       // of the same publisher, for another processor
        OTHER_PUBLISHER,    // the name of this app and another certificate: never install it
        OTHER_APP,          // some other app, nothing is known about it
        DAMAGED             // not an APK, or changed after it was signed
    }

    public static Verdict judge(Apk own, Apk file) {
        if (file == null || file.signers.isEmpty()) return Verdict.DAMAGED;
        // The disposable test build looks like this app and has another name and key.
        if (!file.name.equals(own.name)) return file.name.startsWith(PACKAGE) ? Verdict.OTHER_PUBLISHER : Verdict.OTHER_APP;
        if (own.signers.isEmpty() || !file.signers.equals(own.signers) || file.test != own.test) return Verdict.OTHER_PUBLISHER;
        if (!file.processors.equals(own.processors)) return Verdict.OTHER_DEVICE;
        return file.code > own.code ? Verdict.NEWER : file.code == own.code ? Verdict.SAME : Verdict.OLDER;
    }

    /** The line of sha256sum for one file: 64 digits, a space, a space or a star, and the name. Null without such a line. */
    static String sum(String list, String file) {
        String found = null;
        for (String line : list.split("\r?\n")) {
            if (line.length() != 66 + file.length() || !line.endsWith(file)) continue;
            if (found != null || line.charAt(64) != ' ' || (line.charAt(65) != ' ' && line.charAt(65) != '*')
                    || !line.substring(0, 64).matches("[0-9a-fA-F]{64}")) return null;
            found = line.substring(0, 64).toLowerCase(java.util.Locale.ROOT);
        }
        return found;
    }

    /**
     * Whether a file may come from this mirror, and with which checksum: null without a list. Official project mirrors always
     * have one, so without it the release is not complete. A user mirror may have no list, but if one is present it must match.
     */
    private static String expected(Mirror mirror, String version, SpareNote note, Source source) throws IOException {
        if (note != null) return note.file().sha256;
        java.io.ByteArrayOutputStream text = new java.io.ByteArrayOutputStream();
        String found = null;
        try {
            source.download(mirror.sums(version), MAX_CATALOG, text);
            found = sum(OpenLinks.text(text.toByteArray()), fileName(version));
        } catch (IOException | OpenNodes.Failure missing) {
            OpenNodes.Failure.passOn(missing);
        }
        if (found == null && mirror.requireSums) throw new IOException();
        return found;
    }

    public static String sha256(File file) throws IOException {
        try (FileInputStream input = new FileInputStream(file)) {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] block = new byte[64 << 10];
            for (int n; (n = input.read(block)) > 0; ) digest.update(block, 0, n);
            return hex(digest.digest());
        } catch (java.security.NoSuchAlgorithmException impossible) {
            throw new AssertionError(impossible);
        }
    }

    public static void copyVerified(File source, OutputStream target, String expectedSha256) throws IOException {
        if (expectedSha256 == null || expectedSha256.isEmpty()) throw new OpenNodes.Failure("unverified");
        try (FileInputStream input = new FileInputStream(source)) {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] block = new byte[64 << 10];
            for (int n; (n = input.read(block)) > 0; ) {
                digest.update(block, 0, n);
                target.write(block, 0, n);
            }
            String actual = hex(digest.digest());
            if (!MessageDigest.isEqual(expectedSha256.getBytes(StandardCharsets.UTF_8), actual.getBytes(StandardCharsets.UTF_8))) {
                throw new OpenNodes.Failure("unverified");
            }
        } catch (java.security.NoSuchAlgorithmException impossible) {
            throw new AssertionError(impossible);
        }
    }

    private static String hex(byte[] bytes) {
        StringBuilder text = new StringBuilder(bytes.length * 2);
        for (byte b : bytes) text.append(String.format(java.util.Locale.ROOT, "%02x", b));
        return text.toString();
    }

    /** Verified APK together with the mirror that supplied it. */
    public static final class Taken {
        public final Apk apk;
        public final Mirror mirror;
        public final Set<String> withdrawn;
        public final long spareMade;
        Taken(Apk apk, Mirror mirror, Set<String> withdrawn, long spareMade) {
            this.apk = apk;
            this.mirror = mirror;
            this.withdrawn = Collections.unmodifiableSet(new LinkedHashSet<>(withdrawn));
            this.spareMade = spareMade;
        }
    }

    /**
     * Takes the file from the first mirror that has a genuine one. `target` then holds exactly the
     * judged bytes. Any other file is deleted. Throws Failure: unverified when some mirror gave
     * a file of a stranger, else mirrors_failed.
     */
    public static Apk download(Found found, Apk own, File target, Source source, Inspector inspector) {
        return downloadFrom(found, own, target, source, inspector).apk;
    }

    /** Same as download(), also returning the mirror that supplied the verified APK. */
    public static Taken downloadFrom(Found found, Apk own, File target, Source source, Inspector inspector) {
        return downloadFrom(found, own, target, source, inspector, null);
    }

    /** Same as downloadFrom(), notifying `observed` of any newly seen withdrawals or spare_made floor even on failure. */
    public static Taken downloadFrom(Found found, Apk own, File target, Source source, Inspector inspector,
            java.util.function.BiConsumer<Set<String>, Long> observed) {
        boolean strange = false, withdrawnVersion = false;
        File part = new File(target.getParentFile(), target.getName() + ".part");
        List<SpareNote> notes = found.notes.isEmpty() ? null : found.notes;
        Set<String> withdrawn = new LinkedHashSet<>(found.withdrawn);
        long floor = found.spareMade;
        for (Mirror mirror : found.mirrors) {
            boolean kept = false;
            try {
                SpareNote note = null;
                if (spare(mirror)) {
                    if (!SpareNote.configured()) continue;
                    // GitHub has named the version and did not give the file, so nobody has asked for a note yet.
                    if (notes == null) {
                        notes = new ArrayList<>();
                        for (Mirror other : found.mirrors) {
                            SpareNote word = spareNote(other, source);
                            if (word != null) {
                                notes.add(word);
                                withdrawn.addAll(word.withdrawn);
                                if (word.made > floor) floor = word.made;
                                if (withdrawn.contains(found.version)) {
                                    withdrawnVersion = true;
                                    break;
                                }
                            }
                        }
                        if (observed != null && (!withdrawn.isEmpty() || floor > found.spareMade)) {
                            observed.accept(Collections.unmodifiableSet(new LinkedHashSet<>(withdrawn)), floor);
                        }
                    }
                    if (withdrawn.contains(found.version)) {
                        withdrawnVersion = true;
                        break;
                    }
                    for (SpareNote each : notes) {
                        if (each.made >= floor && each.version.equals(found.version) && hasCommit(each, mirror) && each.file() != null) note = each;
                    }
                    if (note == null) continue;     // It tells about versions and has no files.
                }
                String sum = expected(mirror, found.version, note, source);
                try (FileOutputStream file = new FileOutputStream(part)) {
                    source.download(note == null ? mirror.file(found.version) : mirror.file(found.version, note.places.get(mirror.kind)),
                        note == null ? MAX_APK : note.file().size, file);
                    file.getFD().sync();
                }
                if (note != null && part.length() != note.file().size) continue;
                if (sum != null && !sum.equals(sha256(part))) continue;
                Apk apk = inspector.inspect(part);
                Verdict verdict = judge(own, apk);
                if (verdict == Verdict.NEWER && apk.code == code(found.version)) {
                    try {
                        Files.move(part.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
                    } catch (AtomicMoveNotSupportedException fallback) {
                        Files.move(part.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING);
                    }
                    kept = true;
                    return new Taken(apk, mirror, withdrawn, floor);
                }
                strange |= verdict == Verdict.OTHER_PUBLISHER || verdict == Verdict.OTHER_APP;
            } catch (IOException | OpenNodes.Failure unreachable) {
                OpenNodes.Failure.passOn(unreachable); // else the next mirror may work
            } finally {
                if (!kept) part.delete();
            }
        }
        if (withdrawnVersion) throw new OpenNodes.Failure("mirrors_failed");
        throw new OpenNodes.Failure(strange ? "unverified" : "mirrors_failed");
    }

    // ---- Without a question ----

    public enum Step {
        NOTHING,    // now
        TAKE,       // download it
        TELL,       // it is there, and only the person can decide about mobile data
        NIGHT,      // Android may install it without a question, so it waits until nobody uses the phone
        ASK         // it is ready, and Android wants to hear it from the person
    }

    static final long PATIENCE_MS = 2 * 24 * 60 * 60_000L;

    /**
     * What comes next for a newer version. `here`: its checked file is on the phone, since `waits` milliseconds. `free`: a network
     * without a data limit. `silent`: Android 12 or newer. An installation ends the app and with it the VPN, so nothing
     * happens while a connection is being made.
     */
    public static Step next(boolean newer, boolean here, long waits, boolean free, boolean silent, boolean connecting) {
        if (!newer || connecting) return Step.NOTHING;
        if (!here) return free ? Step.TAKE : Step.TELL;
        return silent && waits < PATIENCE_MS ? Step.NIGHT : Step.ASK;
    }

    /**
     * Whether the night may do it. A few seconds without the VPN show the address of the phone, and somebody who wants it hidden
     * always has to agree first. The private pool needs a review for every start and would not come back.
     */
    public static boolean unseen(boolean silent, boolean session, boolean open, boolean hide) { return silent && (!session || open && !hide); }
}
