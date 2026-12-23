// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.List;

/** The page of the licences finds every part and its texts in the file that the build writes. */
public final class LicencesTest {
    private static void expect(boolean ok, String message) { if (!ok) throw new AssertionError(message); }

    public static void main(String[] args) {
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
