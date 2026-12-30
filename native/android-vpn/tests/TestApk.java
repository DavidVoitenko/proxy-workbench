// SPDX-License-Identifier: GPL-3.0-only
// Build-only helper. The generated test identity is never part of the app.
import com.android.apksig.ApkSigner;
import com.android.apksig.ApkVerifier;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.security.KeyStore;
import java.security.PrivateKey;
import java.security.cert.X509Certificate;
import java.util.Arrays;
import java.util.List;

public final class TestApk {
    public static void main(String[] args) throws Exception {
        File input = new File(args[0]);
        File output = new File(args[1]);
        char[] password = new String(System.in.readAllBytes(), StandardCharsets.US_ASCII).toCharArray();
        KeyStore keys = KeyStore.getInstance("PKCS12");
        PrivateKey key;
        try (var source = Files.newInputStream(Paths.get(args[2]))) {
            keys.load(source, password);
            key = (PrivateKey) keys.getKey("test", password);
        } finally {
            Arrays.fill(password, '\0');
        }
        X509Certificate cert = (X509Certificate) keys.getCertificate("test");
        cert.checkValidity();
        var signer = new ApkSigner.SignerConfig.Builder("test", key, List.of(cert)).build();
        new ApkSigner.Builder(List.of(signer)).setInputApk(input).setOutputApk(output)
            .setMinSdkVersion(26).setV1SigningEnabled(false).setV2SigningEnabled(true)
            .setV3SigningEnabled(true).setV4SigningEnabled(false).build().sign();
        // From API 28 on the verifier selects v3. Independently validate the
        // v2 block using a v2-only range, without changing the app minSdk.
        var v2 = new ApkVerifier.Builder(output).setMinCheckedPlatformVersion(24)
            .setMaxCheckedPlatformVersion(27).build().verify();
        var v3 = new ApkVerifier.Builder(output).setMinCheckedPlatformVersion(28).build().verify();
        if (!v2.isVerified() || !v2.isVerifiedUsingV2Scheme() || !v3.isVerified() || !v3.isVerifiedUsingV3Scheme()
                || !v2.getSignerCertificates().equals(List.of(cert))
                || !v3.getSignerCertificates().equals(List.of(cert)))
            throw new IllegalStateException("Test APK verification failed " + v2.getErrors() + v3.getErrors());
        System.out.println("Verified temporary test signer, APK v2 and v3");
    }
}
