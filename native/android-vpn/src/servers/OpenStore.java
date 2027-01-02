// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import android.content.Context;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.AtomicFile;
import java.io.File;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.security.MessageDigest;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;
import org.proxyworkbench.vpn.AutoNetWatch;
import org.proxyworkbench.vpn.PauseAlarm;
import org.proxyworkbench.vpn.QuickStore;
import org.proxyworkbench.vpn.check.Checkup;
import org.proxyworkbench.vpn.search.Atlas;
import org.proxyworkbench.vpn.search.Finds;
import org.proxyworkbench.vpn.search.Known;
import org.proxyworkbench.vpn.search.Reserve;
import org.proxyworkbench.vpn.search.ReserveKeeper;
import org.proxyworkbench.vpn.search.Tor;
import org.proxyworkbench.vpn.search.Warp;
import org.proxyworkbench.vpn.search.Where;

/** The encrypted files of the open mode. The private pool keeps its own file and key. */
public final class OpenStore {
    private static final String ALIAS = "open-nodes-v2";
    private static final String NODES = "open-v2", RESERVE = "reserve-v1", LIST = "list-v1", FOUND = "found-v1", ATLAS = "atlas-v1";
    private static final int MAX = 4 << 20;
    private static volatile OpenStore cached;
    private static long cachedMtime, cachedLength;
    public final OpenNodes state;
    private final byte[] revision;

    private OpenStore(OpenNodes state, byte[] revision) {
        this.state = state;
        this.revision = revision;
    }

    public byte[] identity() { return revision.clone(); }

    private static AtomicFile file(Context context, String name) {
        return new AtomicFile(new File(context.getNoBackupFilesDir(), name));
    }

    private static KeyStore keys() throws Exception {
        KeyStore keys = KeyStore.getInstance("AndroidKeyStore");
        keys.load(null);
        return keys;
    }

    /** The sealed bytes of one file, or null without it. */
    private static byte[] sealed(Context context, String name) throws Exception {
        AtomicFile file = file(context, name);
        byte[] data;
        try {
            data = file.readFully();
        } catch (FileNotFoundException absent) {
            // Never take an unreadable list, or the backup of an interrupted write on API 29, for an empty one.
            if (file.getBaseFile().exists() || new File(file.getBaseFile() + ".bak").exists()) throw absent;
            return null;
        }
        if (data.length < 28 || data.length > MAX) throw new IllegalStateException();
        return data;
    }

    private static String open(byte[] data) throws Exception {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, keys().getKey(ALIAS, null), new GCMParameterSpec(128, data, 0, 12));
        return new String(cipher.doFinal(data, 12, data.length - 12), StandardCharsets.US_ASCII);
    }

    private static void write(Context context, String name, String text) throws Exception {
        SecretKey key = (SecretKey) keys().getKey(ALIAS, null);
        if (key == null) {
            KeyGenerator generator = KeyGenerator.getInstance("AES", "AndroidKeyStore");
            generator.init(new KeyGenParameterSpec.Builder(ALIAS,
                    KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256).build());
            key = generator.generateKey();
        }
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key);
        byte[] sealed = cipher.doFinal(text.getBytes(StandardCharsets.US_ASCII));
        AtomicFile file = file(context, name);
        FileOutputStream stream = file.startWrite();
        try {
            stream.write(cipher.getIV());
            stream.write(sealed);
            stream.getFD().sync();
            file.finishWrite(stream);
        } catch (Exception failed) {
            file.failWrite(stream);
            throw failed;
        }
    }

    public synchronized static OpenStore load(Context context) throws Exception {
        File base = file(context, NODES).getBaseFile();
        long mtime = base.lastModified(), length = base.length();
        OpenStore hit = cached;
        if (hit != null && length > 0 && mtime == cachedMtime && length == cachedLength) return hit;
        byte[] data = sealed(context, NODES);
        if (data == null) {
            cached = null;
            cachedMtime = cachedLength = 0;
            return new OpenStore(OpenNodes.EMPTY, new byte[32]);
        }
        OpenStore loaded = new OpenStore(OpenNodes.restore(open(data)), MessageDigest.getInstance("SHA-256").digest(data));
        cached = loaded;
        cachedMtime = base.lastModified();
        cachedLength = base.length();
        return loaded;
    }

    /** Replace exactly the reviewed revision and read the result back. */
    public synchronized static OpenStore save(Context context, OpenStore reviewed, OpenNodes state) throws Exception {
        byte[] before = sealed(context, NODES);
        byte[] beforeRevision = before == null ? new byte[32] : MessageDigest.getInstance("SHA-256").digest(before);
        if (!MessageDigest.isEqual(reviewed.revision, beforeRevision)) throw new IllegalStateException();
        String payload = state.save();
        write(context, NODES, payload);
        byte[] written = sealed(context, NODES);
        if (written == null || !open(written).equals(payload)) throw new IllegalStateException();
        OpenStore saved = new OpenStore(state, MessageDigest.getInstance("SHA-256").digest(written));
        File base = file(context, NODES).getBaseFile();
        cached = saved;
        cachedMtime = base.lastModified();
        cachedLength = base.length();
        ReserveKeeper.added(context, reviewed.state, saved.state);
        return saved;
    }

    /** The reserve is only a help. Without a readable one it is empty. */
    public synchronized static Reserve reserve(Context context) {
        try {
            byte[] data = sealed(context, RESERVE);
            return data == null ? Reserve.EMPTY : Reserve.restore(open(data));
        } catch (Exception unreadable) {
            return Reserve.EMPTY;
        }
    }

    public synchronized static void save(Context context, Reserve reserve) throws Exception { write(context, RESERVE, reserve.save()); }

    /** The last public list, as Known keeps it. It is only a help as well. */
    public synchronized static OpenNodes list(Context context) {
        try {
            byte[] data = sealed(context, LIST);
            return data == null ? OpenNodes.EMPTY : OpenNodes.restore(open(data));
        } catch (Exception unreadable) {
            return OpenNodes.EMPTY;
        }
    }

    public synchronized static void list(Context context, OpenNodes list) throws Exception { write(context, LIST, list.save()); }

    /** The servers that have shown their country, as Known keeps them. */
    public synchronized static Finds found(Context context) {
        try {
            byte[] data = sealed(context, FOUND);
            return data == null ? Finds.EMPTY : Finds.restore(open(data));
        } catch (Exception unreadable) {
            return Finds.EMPTY;
        }
    }

    public synchronized static void save(Context context, Finds found) throws Exception { write(context, FOUND, found.save()); }

    // ---- The servers of all countries. The Keystore is slow, so it seals only the head, which has the key of the rest. ----

    /** The numbers of every country, without the servers. */
    public synchronized static Atlas atlas(Context context) {
        try {
            byte[] data = sealed(context, ATLAS);
            return data == null ? Atlas.EMPTY : Atlas.open(open(data));
        } catch (Exception unreadable) {
            return Atlas.EMPTY;
        }
    }

    /** The body is written first and has a new name every time, so an interrupted change leaves the old pair or no body at all. */
    public synchronized static void save(Context context, Atlas.Packed packed) throws Exception {
        long at = Atlas.open(packed.head).at;
        try (FileOutputStream stream = new FileOutputStream(body(context, at))) {
            stream.write(packed.body);
            stream.getFD().sync();
        }
        write(context, ATLAS, packed.head);
        bodies(context, at);
    }

    private static File body(Context context, long at) { return new File(context.getNoBackupFilesDir(), ATLAS + "." + at); }

    private static void bodies(Context context, long keep) {
        File[] old = context.getNoBackupFilesDir().listFiles((folder, name) -> name.startsWith(ATLAS + ".") && name.matches(".*\\.[0-9]+"));
        if (old != null) for (File file : old) if (!file.equals(body(context, keep))) file.delete();
    }

    public static Atlas.Body body(Context context, Atlas atlas) {
        return (offset, length) -> {
            try (java.io.RandomAccessFile file = new java.io.RandomAccessFile(body(context, atlas.at), "r")) {
                if (length < 28 || length > MAX || offset < 0 || offset + (long) length > file.length()) throw new java.io.IOException();
                byte[] block = new byte[length];
                file.seek(offset);
                file.readFully(block);
                return block;
            }
        };
    }

    /** A sealed text of a way that needs one: the registration of WARP, or the person's bridges of Tor. Null without it. */
    public synchronized static String secret(Context context, String name) {
        try {
            byte[] data = sealed(context, name);
            return data == null ? null : open(data);
        } catch (Exception unreadable) {
            return null;
        }
    }

    /** `text` is ASCII. Null deletes the file. */
    public synchronized static void secret(Context context, String name, String text) throws Exception {
        if (text != null) write(context, name, text);
        else file(context, name).delete();
    }

    public synchronized static void clear(Context context) throws Exception {
        cached = null;
        cachedMtime = cachedLength = 0;
        LastChange.forget();
        keys().deleteEntry(ALIAS);
        bodies(context, -1);
        ReserveKeeper.cleared(context);
        QuickStore.cleared(context);
        AutoNetWatch.cleared(context);
        PauseAlarm.cancel(context);
        Known.cleared(context);
        Tor.cleared(context);
        Warp.cleared(context);
        Where.cleared(context);
        org.proxyworkbench.vpn.PhoneOptions.cleared(context);
        Checkup.cleared(context);
        for (String name : new String[]{NODES, RESERVE, LIST, FOUND, ATLAS, "warp-v1", "tor-v1", FamilyAddress.FILE, Undo.FILE}) {
            file(context, name).delete();
            if (file(context, name).getBaseFile().exists()) throw new IllegalStateException();
        }
    }
}
