// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.channels.FileChannel;
import java.nio.channels.SeekableByteChannel;
import java.util.List;
import java.util.UUID;
import org.proxyworkbench.vpn.servers.Handoff;
import org.proxyworkbench.vpn.servers.KitFile;
import org.proxyworkbench.vpn.servers.LocalPage;
import org.proxyworkbench.vpn.update.ApkFiles;
import org.proxyworkbench.vpn.update.OtherDevice;
import org.proxyworkbench.vpn.update.Updates;

/**
 * Read-only files for the system window "Share" and for the installer. Another app sees one file only
 * after the person has chosen that app, because the provider is not exported.
 *
 * /app/(name) is the APK of the installed app or its fetched package for another device, /out/(random)/(name) a file that this app has written.
 */
public final class ShareFiles extends ContentProvider {
    public static final String PICTURE = "image/png";
    private static final long KEEP_MS = 60 * 60_000L;

    private static File folder(Context context) { return new File(context.getCacheDir(), "out"); }

    private static Uri.Builder address(Context context) {
        return new Uri.Builder().scheme("content").authority(context.getPackageName() + ".files");
    }

    /** The APK of this app, or its package for another device, under the name of a release. */
    public static Uri app(Context context, String version, OtherDevice.Kind kind) {
        return address(context).appendPath("app").appendPath(OtherDevice.name(version, kind)).build();
    }

    /** An empty file for something to share. Files older than an hour are removed first. */
    public static File create(Context context, String name) throws IOException {
        clean(context, KEEP_MS);
        File place = new File(folder(context), UUID.randomUUID().toString());
        if (!name.matches("[A-Za-z0-9._-]{1,100}") || !place.mkdirs()) throw new IOException();
        return new File(place, name);
    }

    public static Uri save(Context context, String name, byte[] content) throws IOException {
        File file = create(context, name);
        try (FileOutputStream stream = new FileOutputStream(file)) { stream.write(content); }
        return uri(context, file);
    }

    public static Uri uri(Context context, File file) {
        return address(context).appendPath("out").appendPath(file.getParentFile().getName()).appendPath(file.getName()).build();
    }

    /** A chosen document as a file with any position, for Handoff. A source that is only a stream is copied first. */
    static SeekableByteChannel open(Context context, Uri document) throws IOException {
        ParcelFileDescriptor file = context.getContentResolver().openFileDescriptor(document, "r");
        if (file == null) throw new IOException();
        FileInputStream source = new ParcelFileDescriptor.AutoCloseInputStream(file);
        FileChannel channel = source.getChannel();
        try {
            if (file.getStatSize() > 0 && channel.position(0).position() == 0) return channel;
        } catch (IOException stream) { /* A pipe has no position, so it is read as a stream below and never as a channel. */ }
        File copy = null;
        try {
            try (FileInputStream input = source) {
                copy = create(context, "received.bin");
                try (FileOutputStream target = new FileOutputStream(copy)) {
                    // A file of the project is larger than one of a friend. It may take half of what is free and no more.
                    Handoff.receive(input, target, Math.max(Handoff.MAX_BUNDLE, Math.min(KitFile.MAX_KIT, copy.getUsableSpace() / 2)));
                }
            }
            return new FileInputStream(copy).getChannel();
        } finally {
            // The open channel keeps the content until it is closed.
            if (copy != null && copy.delete()) copy.getParentFile().delete();
        }
    }

    static void clean(Context context, long olderMs) {
        File[] places = folder(context).listFiles();
        if (places != null) for (File place : places) {
            File[] files = place.listFiles();
            if (System.currentTimeMillis() - place.lastModified() < olderMs) continue;
            if (files != null) for (File file : files) file.delete();
            place.delete();
        }
    }

    /** The system window with one file. The chosen app may read it until this app is closed. */
    public static Intent share(Uri file, String type, String title) { return share(file, type, title, null); }

    /** With words beside the file, or null. Many apps put them below a picture. */
    public static Intent share(Uri file, String type, String title, String text) {
        Intent send = new Intent(Intent.ACTION_SEND).setType(type).putExtra(Intent.EXTRA_STREAM, file)
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        send.setClipData(android.content.ClipData.newRawUri(null, file));
        if (text != null) send.putExtra(Intent.EXTRA_TEXT, text);
        return Intent.createChooser(send, title);
    }

    private File find(Uri uri) throws FileNotFoundException {
        List<String> path = uri.getPathSegments();
        Context context = getContext();
        if (path.size() == 2 && path.get(0).equals("app")) {
            OtherDevice.Kind kind = OtherDevice.of(path.get(1));
            File apk = kind == null ? null : new ApkFiles(context).file(kind);
            if (apk != null) return apk;
        }
        if (path.size() == 3 && path.get(0).equals("out") && path.get(1).matches("[0-9a-f-]{36}") && path.get(2).matches("[A-Za-z0-9_-][A-Za-z0-9._-]{0,99}")) {
            File file = new File(new File(folder(context), path.get(1)), path.get(2));
            if (file.isFile()) return file;
        }
        throw new FileNotFoundException();
    }

    /** Android makes a provider before everything else in the process, so the names of the packages are right from the start. */
    @Override public boolean onCreate() {
        Updates.installed(getContext().getApplicationInfo().nativeLibraryDir);
        return true;
    }

    @Override public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        if (!"r".equals(mode)) throw new FileNotFoundException();
        return ParcelFileDescriptor.open(find(uri), ParcelFileDescriptor.MODE_READ_ONLY);
    }

    @Override public String getType(Uri uri) {
        String name = uri.getLastPathSegment();
        return name != null && name.endsWith(".apk") ? LocalPage.APK : name != null && name.endsWith(".txt") ? "text/plain"
            : name != null && name.endsWith(".png") ? PICTURE : LocalPage.FILE;
    }

    @Override public Cursor query(Uri uri, String[] columns, String selection, String[] values, String order) {
        String[] names = columns == null ? new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE} : columns;
        MatrixCursor result = new MatrixCursor(names, 1);
        try {
            File file = find(uri);
            MatrixCursor.RowBuilder row = result.newRow();
            for (String name : names) row.add(name.equals(OpenableColumns.DISPLAY_NAME) ? uri.getLastPathSegment()
                : name.equals(OpenableColumns.SIZE) ? (Object) file.length() : null);
        } catch (FileNotFoundException missing) { /* An empty answer. */ }
        return result;
    }

    @Override public Uri insert(Uri uri, ContentValues values) { throw new UnsupportedOperationException(); }
    @Override public int delete(Uri uri, String selection, String[] values) { throw new UnsupportedOperationException(); }
    @Override public int update(Uri uri, ContentValues change, String selection, String[] values) { throw new UnsupportedOperationException(); }
}
