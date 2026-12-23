// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.List;

/** The page of the licences finds every part and its texts in the file that the build writes. */
public final class LicencesTest {
    private static void expect(boolean ok, String message) { if (!ok) throw new AssertionError(message); }

    /** With the file of a build: each of its parts has a text. */
    public static void main(String[] args) throws Exception {
        if (args.length > 0) {
            Licences real = new Licences(new String(Files.readAllBytes(Paths.get(args[0])), StandardCharsets.UTF_8));
            expect(real.parts.size() > 50, "Too few parts: " + real.parts.size());
            for (Licences.Part part : real.parts) expect(!real.texts(part).isEmpty(), "No text for " + part.name);
        }
        Licences all = new Licences("Title\n\nLead | with a bar\n\nName | Version | Licence | Source\n"
            + "github.com/a/b | v1.0 | MIT | https://github.com/a/b\nGo | 1.27 | BSD-3-Clause | https://github.com/golang/go\nLists | - | MIT | -\n"
            + "\nRemarks\n\nGo: The run-time.\n\n==== 1 ==== github.com/a/b v1.0, Lists\n\nFirst text\n==== not a head\n\n==== 2 ==== Go 1.27\n\nSecond text\n");
        expect(all.parts.size() == 3, "Expected three parts");
        expect(all.texts(all.parts.get(0)).equals(List.of("First text\n==== not a head")), "A part has its text");
        expect(all.texts(all.parts.get(1)).equals(List.of("The run-time.", "Second text")), "The remark comes first");
        expect(all.texts(all.parts.get(2)).size() == 1, "A part without a version has its text too");
        expect(all.parts.get(2).version.equals("-"), "No version");
        expect(Licences.flow("  Some words of\n  one sentence.\nCopyright (c) 2026 a\nCopyright (c) 2026 b\n * a point").equals(
            "Some words of one sentence.\nCopyright (c) 2026 a\nCopyright (c) 2026 b\n * a point"), "Lines flow, owners stay");
        System.out.println("Licences: OK");
    }
}
