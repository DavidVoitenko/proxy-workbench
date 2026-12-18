// SPDX-License-Identifier: GPL-3.0-only
import com.android.apksig.ApkVerifier;
import java.io.File;

public final class Verify {
    public static void main(String[] args) throws Exception {
        File input = new File(args[0]);
        var v2 = new ApkVerifier.Builder(input).setMinCheckedPlatformVersion(24)
            .setMaxCheckedPlatformVersion(27).build().verify();
        var v3 = new ApkVerifier.Builder(input).setMinCheckedPlatformVersion(29).build().verify();
        if (!v2.isVerified() || !v2.isVerifiedUsingV2Scheme() ||
            !v3.isVerified() || !v3.isVerifiedUsingV3Scheme() ||
            v2.getSignerCertificates().size() != 1 ||
            !v2.getSignerCertificates().equals(v3.getSignerCertificates()))
            throw new IllegalStateException("Input must have matching valid v2 and v3 signatures");
    }
}
