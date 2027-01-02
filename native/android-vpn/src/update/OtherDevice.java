// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.update;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.function.BiConsumer;
import org.proxyworkbench.vpn.servers.OpenLinks;
import org.proxyworkbench.vpn.servers.OpenNodes;

/**
 * The package of this same version for another kind of device: a phone holds only its own, and a TV box refuses that one. It is
 * fetched once, only by a tap, from the places of the updates and with their checks: the checksum of the release, the signature
 * that Android confirms, and the certificate of the installed app. Then it stays until the next version.
 */
public final class OtherDevice {
    /** One package for each processor, as release.py builds them. */
    public enum Kind {
        PHONE("arm64", "arm64-v8a"),        // nearly every phone of the last years
        BOX("armv7", "armeabi-v7a"),        // most televisions and their boxes, and old phones
        CHROMEBOOK("x86_64", "x86_64");     // also boxes with a processor of Intel or AMD

        /** The part of the file name. */
        public final String file;
        final String folder;

        Kind(String file, String folder) {
            this.file = file;
            this.folder = folder;
        }

        /** The name of its text: for which devices it is. */
        public String text() { return this == BOX ? "give_box" : this == CHROMEBOOK ? "give_chromebook" : "give_phone"; }
    }

    private static final int MAX_SUMS = 64 << 10;

    private OtherDevice() { }

    public static String name(String version, Kind kind) { return "workbench-vpn-" + version + "-android-" + kind.file + ".apk"; }

    /** The kind of a file with the name of a release, or null. */
    public static Kind of(String name) {
        if (name == null || !name.startsWith("workbench-vpn-")) return null;
        for (Kind kind : Kind.values()) {
            String tail = "-android-" + kind.file + ".apk";
            if (name.endsWith(tail) && name.length() > 14 + tail.length()) {
                String version = name.substring(14, name.length() - tail.length());
                if (version.matches("[0-9]+(?:\\.[0-9]+){1,2}")) return kind;
            }
        }
        return null;
    }

    /** The kind of the installed app, whose updates have the same one. */
    public static Kind here() { return of(Updates.fileName("1.0.0")); }

    public static File file(File folder, String version, Kind kind) { return new File(folder, name(version, kind)); }

    /** After an update these files belong to the version before. */
    public static void clean(File folder, String version) {
        File[] files = folder.listFiles();
        if (files == null) return;
        for (File file : files) {
            Kind kind = of(file.getName());
            if (kind == null || !file.getName().equals(name(version, kind))) file.delete();
        }
    }

    /** Of the publisher of the installed app, of exactly its version, and for nothing but this kind of device. */
    static boolean fits(Updates.Apk own, Updates.Apk file, Kind kind) {
        return Updates.judge(own, file) == Updates.Verdict.OTHER_DEVICE && file.code == own.code
            && file.processors.equals(Collections.singleton(kind.folder));
    }

    /** The same look at a file that has been here for days. One that fails is deleted. */
    public static boolean genuine(File file, Kind kind, Updates.Apk own, Updates.Inspector inspector) {
        if (file.isFile() && fits(own, inspector.inspect(file), kind)) return true;
        file.delete();
        return false;
    }

    /** The checksum in the list of the release. A place of the project without such a list is not complete. */
    private static String expected(Updates.Mirror mirror, String version, Kind kind, Updates.Source source) throws IOException {
        java.io.ByteArrayOutputStream text = new java.io.ByteArrayOutputStream();
        String found = null;
        try {
            source.download(mirror.sums(version), MAX_SUMS, text);
            found = Updates.sum(OpenLinks.text(text.toByteArray()), name(version, kind));
        } catch (IOException | OpenNodes.Failure missing) {
            OpenNodes.Failure.passOn(missing);
        }
        if (found == null && mirror.requireSums) throw new IOException();
        return found;
    }

    /**
     * Fetches the file from the first place that has a genuine one. Any other file is deleted. Throws Failure: unverified when some
     * place gave a file of a stranger, else mirrors_failed.
     */
    public static File take(File folder, String version, Kind kind, Updates.Apk own, List<Updates.Mirror> mirrors, Updates.Source source,
            Updates.Inspector inspector) throws IOException {
        return take(folder, version, kind, own, mirrors, source, inspector, Collections.emptySet(), 0L, null);
    }

    /** Same as take(), enforcing saved withdrawals and spare_made floor and reporting newly seen note state. */
    public static File take(File folder, String version, Kind kind, Updates.Apk own, List<Updates.Mirror> mirrors, Updates.Source source,
            Updates.Inspector inspector, Set<String> gone, long lastMade, BiConsumer<Set<String>, Long> observed) throws IOException {
        Set<String> withdrawn = gone == null ? new LinkedHashSet<>() : new LinkedHashSet<>(gone);
        if (withdrawn.contains(version)) throw new OpenNodes.Failure("mirrors_failed");
        if (!folder.isDirectory() && !folder.mkdirs()) throw new IOException();
        File target = file(folder, version, kind), part = new File(folder, target.getName() + ".part");
        boolean strange = false, withdrawnVersion = false;
        List<SpareNote> notes = null;
        long floor = Math.max(0L, lastMade);
        for (Updates.Mirror mirror : mirrors) {
            boolean kept = false;
            try {
                SpareNote note = null;
                SpareNote.File noteFile = null;
                if (Updates.spare(mirror)) {
                    if (!SpareNote.configured()) continue;
                    if (notes == null) {
                        notes = new ArrayList<>();
                        for (Updates.Mirror other : mirrors) {
                            SpareNote word = Updates.spareNote(other, source);
                            if (word != null) {
                                notes.add(word);
                                withdrawn.addAll(word.withdrawn);
                                if (word.made > floor) floor = word.made;
                                if (withdrawn.contains(version)) {
                                    withdrawnVersion = true;
                                    break;
                                }
                            }
                        }
                        if (observed != null && (!withdrawn.isEmpty() || floor > lastMade)) {
                            observed.accept(Collections.unmodifiableSet(new LinkedHashSet<>(withdrawn)), floor);
                        }
                    }
                    if (withdrawn.contains(version)) {
                        withdrawnVersion = true;
                        break;
                    }
                    for (SpareNote each : notes) {
                        SpareNote.File candidate = each.made >= floor && each.version.equals(version) && Updates.hasCommit(each, mirror)
                            ? each.file(target.getName()) : null;
                        if (candidate != null) {
                            note = each;
                            noteFile = candidate;
                        }
                    }
                    if (note == null) continue;
                }
                String sum = noteFile != null ? noteFile.sha256 : expected(mirror, version, kind, source);
                String address = note != null ? mirror.file(version, note.places.get(mirror.kind), target.getName())
                    : mirror.file(version, "", target.getName());
                long limit = noteFile != null ? noteFile.size : Updates.MAX_APK;
                try (FileOutputStream file = new FileOutputStream(part)) {
                    source.download(address, limit, file);
                    file.getFD().sync();
                }
                if (noteFile != null && part.length() != noteFile.size) continue;
                if (sum != null && !java.security.MessageDigest.isEqual(sum.getBytes(StandardCharsets.US_ASCII),
                    Updates.sha256(part).getBytes(StandardCharsets.US_ASCII))) continue;
                Updates.Apk apk = inspector.inspect(part);
                if (fits(own, apk, kind)) {
                    try {
                        Files.move(part.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
                    } catch (AtomicMoveNotSupportedException fallback) {
                        Files.move(part.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING);
                    }
                    kept = true;
                    return target;
                }
                Updates.Verdict verdict = Updates.judge(own, apk);
                strange |= verdict == Updates.Verdict.OTHER_PUBLISHER || verdict == Updates.Verdict.OTHER_APP;
            } catch (IOException | OpenNodes.Failure unreachable) {
                OpenNodes.Failure.passOn(unreachable); // else the next place may work
            } finally {
                if (!kept) part.delete();
            }
        }
        if (withdrawnVersion) throw new OpenNodes.Failure("mirrors_failed");
        throw new OpenNodes.Failure(strange ? "unverified" : "mirrors_failed");
    }
}
