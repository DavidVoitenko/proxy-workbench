// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.update;

import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.os.Build;
import java.io.File;
import java.io.IOException;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.util.Enumeration;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import org.proxyworkbench.vpn.servers.OpenNodes;

/** What Android says about an APK. It verifies the whole signature before it names a certificate. */
public final class ApkFiles implements Updates.Inspector {
    private final Context context;

    public ApkFiles(Context context) { this.context = context.getApplicationContext(); }

    /** The installed app itself, whose certificate every new version must have. */
    @SuppressWarnings("deprecation")
    public Updates.Apk own() {
        try {
            int flags = Build.VERSION.SDK_INT >= 28 ? PackageManager.GET_SIGNING_CERTIFICATES : PackageManager.GET_SIGNATURES;
            return read(context.getPackageManager().getPackageInfo(context.getPackageName(), flags), file());
        } catch (PackageManager.NameNotFoundException | IOException impossible) {
            throw new IllegalStateException();
        }
    }

    /** The file of the installed app, the one to give to another phone of the same kind. */
    public File file() { return new File(context.getApplicationInfo().sourceDir); }

    /** Fetched packages for other devices. Android never clears this folder, and no other app can read it. */
    private File others() { return new File(context.getNoBackupFilesDir(), "others"); }

    private String version() {
        try {
            String version = context.getPackageManager().getPackageInfo(context.getPackageName(), 0).versionName;
            return version == null ? "" : version.trim();
        } catch (PackageManager.NameNotFoundException impossible) {
            return "";
        }
    }

    /** The package of this version for such a device, or null while nobody has fetched it. */
    public File file(OtherDevice.Kind kind) {
        if (kind == null || kind == OtherDevice.here()) return file();
        File found = OtherDevice.file(others(), version(), kind);
        return found.isFile() ? found : null;
    }

    /** Looks at a fetched package once more before it leaves this phone. Not on the main thread. */
    public File checked(OtherDevice.Kind kind) {
        File found = file(kind);
        if (found == null) throw new OpenNodes.Failure("update_gone");
        if (!found.equals(file()) && !OtherDevice.genuine(found, kind, own(), this)) throw new OpenNodes.Failure("unverified");
        return found;
    }

    /** Fetches the package for another device, after a tap. The network decides whose address the other side sees. */
    public File fetch(OtherDevice.Kind kind, Updates.Source network) throws IOException {
        OtherDevice.clean(others(), version());
        return OtherDevice.take(others(), version(), kind, own(),
            AutoUpdate.mirrors(AutoUpdate.mirror(context), AutoUpdate.fallbackOn(context)), network, this,
            AutoUpdate.savedWithdrawn(context), AutoUpdate.savedSpareMade(context),
            (newlyWithdrawn, floor) -> AutoUpdate.rememberSpare(context, newlyWithdrawn, floor));
    }

    /** After an update of this app the fetched packages are old. */
    public void clean() { OtherDevice.clean(others(), version()); }

    /** The free space for a second download beside an unfinished one. */
    public boolean roomFor(long bytes) { return context.getNoBackupFilesDir().getUsableSpace() > bytes + (20L << 20); }

    /**
     * What an installation takes on the other device: the downloaded file, the copy that Android keeps, and the programs that it
     * unpacks from it. Boxes of televisions often have little left.
     */
    public static long space(File apk) throws IOException {
        long bytes = 2 * apk.length();
        try (ZipFile zip = new ZipFile(apk)) {
            for (Enumeration<? extends ZipEntry> all = zip.entries(); all.hasMoreElements(); ) {
                ZipEntry entry = all.nextElement();
                if (entry.getName().startsWith("lib/") || entry.getName().endsWith(".dex")) bytes += Math.max(0, entry.getSize());
            }
        }
        return bytes;
    }

    @SuppressWarnings("deprecation")
    @Override public Updates.Apk inspect(File file) {
        try {
            // Android 10 collects the certificates of a file only with the older flag.
            int flags = Build.VERSION.SDK_INT >= 28
                ? PackageManager.GET_SIGNING_CERTIFICATES | PackageManager.GET_SIGNATURES
                : PackageManager.GET_SIGNATURES;
            PackageInfo found = context.getPackageManager().getPackageArchiveInfo(file.getPath(), flags);
            return found == null ? null : read(found, file);
        } catch (IOException | RuntimeException broken) {
            return null;
        }
    }

    @SuppressWarnings("deprecation")
    private static Updates.Apk read(PackageInfo info, File file) throws IOException {
        Signature[] signers = Build.VERSION.SDK_INT >= 28 && info.signingInfo != null
            ? info.signingInfo.getApkContentsSigners() : info.signatures;
        Set<String> digests = new HashSet<>();
        try {
            if (signers != null) for (Signature signer : signers) {
                StringBuilder text = new StringBuilder();
                for (byte b : MessageDigest.getInstance("SHA-256").digest(signer.toByteArray())) text.append(String.format(Locale.ROOT, "%02x", b));
                digests.add(text.toString());
            }
        } catch (GeneralSecurityException impossible) {
            throw new AssertionError(impossible);
        }
        boolean test = info.applicationInfo != null && (info.applicationInfo.flags & ApplicationInfo.FLAG_TEST_ONLY) != 0;
        long code = Build.VERSION.SDK_INT >= 28 ? info.getLongVersionCode() : info.versionCode;
        return new Updates.Apk(info.packageName, code, info.versionName == null ? "" : info.versionName, digests, test, processors(file));
    }

    /** For which processors a package has a core. Android would also install one that this device only imitates. */
    private static Set<String> processors(File file) throws IOException {
        Set<String> found = new HashSet<>();
        try (ZipFile zip = new ZipFile(file)) {
            for (Enumeration<? extends ZipEntry> all = zip.entries(); all.hasMoreElements(); ) {
                String[] path = all.nextElement().getName().split("/");
                if (path.length == 3 && path[0].equals("lib")) found.add(path[1]);
            }
        }
        return found;
    }
}
