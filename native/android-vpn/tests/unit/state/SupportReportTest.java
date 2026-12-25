// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.EnumMap;
import java.util.Map;
import org.proxyworkbench.vpn.search.AutoWay;
import org.proxyworkbench.vpn.search.NetState;

/** Tests for SupportReport sanitization, plain sentences, and contacts parity with contacts.json. */
public final class SupportReportTest {
    private static void expect(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    private static void contacts() throws Exception {
        String raw = new String(Files.readAllBytes(Paths.get("../../proxy_workbench/data/contacts.json")), StandardCharsets.UTF_8);
        Project.Contacts parsed = Project.parseContacts(raw);
        expect(parsed.telegram.equals(Project.TELEGRAM), "telegram mismatch: " + parsed.telegram);
        expect(parsed.telegramHandle.equals(Project.TELEGRAM_HANDLE), "handle mismatch: " + parsed.telegramHandle);
        expect(parsed.githubDiscussions.equals(Project.DISCUSSIONS), "discussions mismatch: " + parsed.githubDiscussions);
        Project.Contacts broken = Project.parseContacts("{\"telegram\":\"http://evil.test\",\"github_discussions\":\"bad\"}");
        expect(broken.telegram.equals(Project.TELEGRAM) && broken.githubDiscussions.equals(Project.DISCUSSIONS), "fallback failed");
    }

    private static void sanitizing() {
        SupportReport.Input in = new SupportReport.Input();
        in.appVersion = "https://secret.example.org/4.1.1";
        in.androidRelease = "14;203.0.113.7";
        in.sdkInt = 34;
        in.pressed = "connect";
        in.reason = Trouble.Reason.BLOCKED;
        in.netKind = NetState.Kind.APPROVED_ONLY;
        in.link = "secret-wifi-name";
        Map<AutoWay.Way, AutoWay.Mark> ways = new EnumMap<>(AutoWay.Way.class);
        ways.put(AutoWay.Way.OWN, AutoWay.Mark.FAILED);
        ways.put(AutoWay.Way.PUBLIC, AutoWay.Mark.TRYING);
        ways.put(AutoWay.Way.TOR, AutoWay.Mark.WAITING);
        in.ways = ways;
        in.crashText = "Workbench VPN 4.1.1\njava.lang.IllegalStateException: failed https://secret.example.org 203.0.113.9 2001:db8::1 vless://abc@node.example.org:443 sk-secretkey1234567890 alice@example.org";
        String report = SupportReport.build(in);
        expect(report.contains("Workbench VPN unknown"), report);
        expect(report.contains("Android unknown (API 34)"), report);
        expect(report.contains("Pressed: Connect"), report);
        expect(report.contains("Network: approved_only (other)"), report);
        expect(report.contains("Tried: own (failed), public (trying)"), report);
        expect(!report.contains("tor (waiting)"), report);
        for (String forbidden : new String[]{"203.0.113.7", "203.0.113.9", "2001:db8::1", "secret.example.org", "node.example.org", "vless://", "sk-secretkey", "alice@example.org", "secret-wifi-name"})
            expect(!report.contains(forbidden), "Leaked " + forbidden + " in " + report);
        expect(SupportReport.combine("  Cannot open site  ", report).startsWith("Cannot open site\n\nWorkbench VPN"), "combine");
        expect(SupportReport.combine("   ", report).equals(report), "empty note combine");
    }

    private static void sentences() throws Exception {
        for (String language : new String[]{"en", "ru"}) {
            Texts.use(language);
            for (Trouble.Reason reason : Trouble.Reason.values()) {
                String text = SupportReport.explainReason(reason);
                expect(text != null && !text.trim().isEmpty(), "Empty sentence for " + reason + " in " + language);
                expect(!text.contains("\u2014"), "Em dash in sentence for " + reason + " in " + language);
            }
            for (String code : new String[]{"nothing_recognized", "unsupported_field", "unsupported_format", "socks4_unsupported",
                    "telegram_proxy", "ipv6_brackets", "too_large", "subscription_unreachable", "wrong_password", "bundle_damaged",
                    "unsupported_version", "invalid_task", "no_network", "vpn_is_on", "too_large_for_qr", "nothing_to_share",
                    "nothing_to_report", "unverified", "update_gone", "mirrors_failed", "invalid_site", "not_saved", "no_code",
                    "no_bridges", "warp_unreachable", "no_internet", "unknown_code"}) {
                String text = SupportReport.explainCode(code);
                expect(text != null && !text.trim().isEmpty(), "Empty sentence for " + code + " in " + language);
                expect(!text.contains("\u2014"), "Em dash in sentence for " + code + " in " + language);
            }
            SupportReport.Input in = new SupportReport.Input();
            in.appVersion = "4.1.1";
            in.androidRelease = "14";
            in.reason = Trouble.Reason.BLOCKED;
            String report = SupportReport.build(in);
            String expected = SupportReport.cleanSentence(Trouble.Reason.BLOCKED.text());
            expect(report.contains("Code: blocked (" + expected + ")"), "Sentence mangled in " + language + ": " + report);
            if ("ru".equals(language)) {
                expect(!expected.contains("\u2026") && expected.matches(".*[А-Яа-яЁё].*"), "Russian text destroyed: " + expected);
            }
        }
        Lang.use(name -> null);
    }

    public static void main(String[] args) throws Exception {
        contacts();
        sanitizing();
        sentences();
        System.out.println("SupportReport OK");
    }
}
