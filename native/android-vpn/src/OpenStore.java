// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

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

/** The encrypted files of the open mode. The private pool keeps its own file and key. */
final class OpenStore {
    private static final String ALIAS = "open-nodes-v2";
    private static final String NODES = "open-v2", RESERVE = "reserve-v1", LIST = "list-v1";
    private static final int MAX = 4 << 20;
    final OpenNodes state;
    private final byte[] revision;

    private OpenStore(OpenNodes state, byte[] revision) {
        this.state = state;
        this.revision = revision;
    }

    byte[] identity() { return revision.clone(); }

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

    synchronized static OpenStore load(Context context) throws Exception {
        byte[] data = sealed(context, NODES);
        return data == null ? new OpenStore(OpenNodes.EMPTY, new byte[32])
            : new OpenStore(OpenNodes.restore(open(data)), MessageDigest.getInstance("SHA-256").digest(data));
    }

    /** Replace exactly the reviewed revision and read the result back. */
    synchronized static OpenStore save(Context context, OpenStore reviewed, OpenNodes state) throws Exception {
        if (!MessageDigest.isEqual(reviewed.revision, load(context).revision)) throw new IllegalStateException();
        write(context, NODES, state.save());
        OpenStore saved = load(context);
        if (!saved.state.save().equals(state.save())) throw new IllegalStateException();
        ReserveKeeper.added(context, reviewed.state, saved.state);
        return saved;
    }

    /** The reserve is only a help. Without a readable one it is empty. */
    synchronized static Reserve reserve(Context context) {
        try {
            byte[] data = sealed(context, RESERVE);
            return data == null ? Reserve.EMPTY : Reserve.restore(open(data));
        } catch (Exception unreadable) {
            return Reserve.EMPTY;
        }
    }

    synchronized static void save(Context context, Reserve reserve) throws Exception { write(context, RESERVE, reserve.save()); }

    /** The last public list, as Known keeps it. It is only a help as well. */
    synchronized static OpenNodes list(Context context) {
        try {
            byte[] data = sealed(context, LIST);
            return data == null ? OpenNodes.EMPTY : OpenNodes.restore(open(data));
        } catch (Exception unreadable) {
            return OpenNodes.EMPTY;
        }
    }

    synchronized static void list(Context context, OpenNodes list) throws Exception { write(context, LIST, list.save()); }

    /** A sealed text of a way that needs one: the registration of WARP, or the person's bridges of Tor. Null without it. */
    synchronized static String secret(Context context, String name) {
        try {
            byte[] data = sealed(context, name);
            return data == null ? null : open(data);
        } catch (Exception unreadable) {
            return null;
        }
    }

    /** `text` is ASCII. Null deletes the file. */
    synchronized static void secret(Context context, String name, String text) throws Exception {
        if (text != null) write(context, name, text);
        else file(context, name).delete();
    }

    synchronized static void clear(Context context) throws Exception {
        keys().deleteEntry(ALIAS);
        ReserveKeeper.cleared(context);
        Known.cleared(context);
        Tor.cleared(context);
        Warp.cleared(context);
        Where.cleared(context);
        for (String name : new String[]{NODES, RESERVE, LIST, "warp-v1", "tor-v1"}) {
            file(context, name).delete();
            if (file(context, name).getBaseFile().exists()) throw new IllegalStateException();
        }
    }
}
