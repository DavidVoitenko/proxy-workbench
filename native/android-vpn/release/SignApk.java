// SPDX-License-Identifier: GPL-3.0-only
// Build-only program. Neither this class nor the keystore goes into the app.
import com.android.apksig.ApkSigner;
import com.android.apksig.ApkVerifier;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyStore;
import java.security.MessageDigest;
import java.security.PrivateKey;
import java.security.cert.X509Certificate;
import java.util.Arrays;
import java.util.HexFormat;
import java.util.List;

public final class SignApk {
    static String fingerprint(X509Certificate certificate) throws Exception {
        return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(certificate.getEncoded()));
    }

    public static void main(String[] args) throws Exception {
        if (args.length != 4) throw new IllegalArgumentException("Expected input, output, keystore and certificate pin");
        var store = KeyStore.getInstance("PKCS12");
        PrivateKey key;
        char[] password = new String(System.in.readAllBytes(), StandardCharsets.UTF_8).toCharArray();
        try (var source = Files.newInputStream(Path.of(args[2]))) {
            store.load(source, password);
            key = (PrivateKey) store.getKey("workbench", password);
        } finally {
            Arrays.fill(password, '\0');
        }
        var cert = (X509Certificate) store.getCertificate("workbench");
        cert.checkValidity();
        if (key == null || !fingerprint(cert).equals(args[3])) {
            throw new IllegalStateException("Unexpected release certificate");
        }
        var signer = new ApkSigner.SignerConfig.Builder("workbench", key, List.of(cert)).build();
        var output = new File(args[1]);
        new ApkSigner.Builder(List.of(signer)).setInputApk(new File(args[0])).setOutputApk(output)
            .setMinSdkVersion(29).setV1SigningEnabled(false).setV2SigningEnabled(true)
            .setV3SigningEnabled(true).setV4SigningEnabled(false).build().sign();
        var v2 = new ApkVerifier.Builder(output).setMinCheckedPlatformVersion(24)
            .setMaxCheckedPlatformVersion(27).build().verify();
        var v3 = new ApkVerifier.Builder(output).setMinCheckedPlatformVersion(29).build().verify();
        if (!v2.isVerified() || !v2.isVerifiedUsingV2Scheme() || !v3.isVerified()
            || !v3.isVerifiedUsingV3Scheme() || !v2.getSignerCertificates().equals(List.of(cert))
            || !v3.getSignerCertificates().equals(List.of(cert))) {
            throw new IllegalStateException("Release APK signature verification failed");
        }
        System.out.println("Verified APK v2 + v3, release certificate SHA-256 " + fingerprint(cert));
    }
}
